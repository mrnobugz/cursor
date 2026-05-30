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


def _migrate_sqlite_columns():
    """Add sender/receiver columns for existing SQLite databases."""
    if not _is_sqlite:
        return

    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if "shipments" not in inspector.get_table_names():
        return

    shipment_cols = {c["name"] for c in inspector.get_columns("shipments")}
    shipment_additions = [
        ("sender_name", "VARCHAR(120) DEFAULT ''"),
        ("sender_phone", "VARCHAR(20) DEFAULT ''"),
        ("receiver_name", "VARCHAR(120) DEFAULT ''"),
        ("receiver_phone", "VARCHAR(20) DEFAULT ''"),
    ]
    sms_cols = (
        {c["name"] for c in inspector.get_columns("sms_logs")}
        if "sms_logs" in inspector.get_table_names()
        else set()
    )

    with engine.begin() as conn:
        for col, col_type in shipment_additions:
            if col not in shipment_cols:
                conn.execute(text(f"ALTER TABLE shipments ADD COLUMN {col} {col_type}"))
        if "sms_logs" in inspector.get_table_names() and "sender" not in sms_cols:
            conn.execute(text("ALTER TABLE sms_logs ADD COLUMN sender VARCHAR(50) DEFAULT ''"))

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
        conn.execute(
            text(
                """
                UPDATE shipments SET
                    sender_name = origin,
                    sender_phone = '+254700000000'
                WHERE sender_phone IS NULL OR sender_phone = ''
                """
            )
        )


def init_db():
    import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_columns()
