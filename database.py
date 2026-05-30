from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from config import settings

_db_url = settings.sqlalchemy_database_url
_is_sqlite = _db_url.startswith("sqlite")

_engine_kwargs = {"pool_pre_ping": True}
if _is_sqlite:
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    _engine_kwargs["pool_size"] = 5
    _engine_kwargs["max_overflow"] = 10

engine = create_engine(_db_url, **_engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _migrate_columns():
    """Add new columns for existing databases."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if "shipments" not in inspector.get_table_names():
        return

    shipment_cols = {c["name"] for c in inspector.get_columns("shipments")}
    additions = [
        ("sender_name", "VARCHAR(120) DEFAULT ''"),
        ("sender_phone", "VARCHAR(20) DEFAULT ''"),
        ("receiver_name", "VARCHAR(120) DEFAULT ''"),
        ("receiver_phone", "VARCHAR(20) DEFAULT ''"),
        ("priority", "VARCHAR(20) DEFAULT 'standard'"),
        ("shipping_cost", "FLOAT"),
    ]
    sms_cols = (
        {c["name"] for c in inspector.get_columns("sms_logs")}
        if "sms_logs" in inspector.get_table_names()
        else set()
    )

    with engine.begin() as conn:
        for col, col_type in additions:
            if col not in shipment_cols:
                conn.execute(text(f"ALTER TABLE shipments ADD COLUMN {col} {col_type}"))
        if "sms_logs" in inspector.get_table_names() and "sender" not in sms_cols:
            conn.execute(text("ALTER TABLE sms_logs ADD COLUMN sender VARCHAR(50) DEFAULT ''"))

        if _is_sqlite:
            conn.execute(
                text(
                    """
                    UPDATE shipments SET
                        receiver_name = (SELECT name FROM customers WHERE customers.id = shipments.customer_id),
                        receiver_phone = (SELECT phone FROM customers WHERE customers.id = shipments.customer_id)
                    WHERE (receiver_phone IS NULL OR receiver_phone = '')
                      AND customer_id IS NOT NULL
                    """
                )
            )

        _normalize_enum_values(conn)


def _normalize_enum_values(conn):
    """Convert legacy uppercase enum names to lowercase values in DB."""
    from sqlalchemy import text

    status_map = {
        "PENDING": "pending",
        "PICKED_UP": "picked_up",
        "IN_TRANSIT": "in_transit",
        "OUT_FOR_DELIVERY": "out_for_delivery",
        "DELIVERED": "delivered",
        "CANCELLED": "cancelled",
    }
    priority_map = {
        "STANDARD": "standard",
        "EXPRESS": "express",
        "URGENT": "urgent",
    }
    for old, new in status_map.items():
        conn.execute(text("UPDATE shipments SET status = :n WHERE status = :o"), {"n": new, "o": old})
        conn.execute(text("UPDATE status_history SET status = :n WHERE status = :o"), {"n": new, "o": old})
    for old, new in priority_map.items():
        conn.execute(text("UPDATE shipments SET priority = :n WHERE priority = :o"), {"n": new, "o": old})


def init_db():
    import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _migrate_columns()
