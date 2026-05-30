"""Seed sample data for first run."""
from config import settings
from database import SessionLocal, init_db
from models import Customer, Driver, Shipment, ShipmentPriority, ShipmentStatus, StatusHistory
from utils import generate_tracking_number


def seed():
    if not settings.seed_data:
        return
    init_db()
    db = SessionLocal()
    if db.query(Customer).count() > 0:
        db.close()
        return

    customers = [
        Customer(
            name="Jane Wanjiku",
            email="jane@example.com",
            phone="+254712345678",
            address="Westlands, Nairobi",
        ),
        Customer(
            name="John Otieno",
            email="john@example.com",
            phone="+254798765432",
            address="Kisumu Central",
        ),
    ]
    drivers = [
        Driver(
            name="Peter Kamau",
            phone="+254711223344",
            license_number="DL-2024-001",
            vehicle_plate="KCA 123A",
        ),
        Driver(
            name="Mary Akinyi",
            phone="+254722334455",
            license_number="DL-2024-002",
            vehicle_plate="KCB 456B",
        ),
    ]
    db.add_all(customers + drivers)
    db.flush()

    shipment = Shipment(
        tracking_number=generate_tracking_number(),
        customer_id=customers[0].id,
        driver_id=drivers[0].id,
        sender_name="Nairobi Warehouse",
        sender_phone="+254700111222",
        receiver_name=customers[0].name,
        receiver_phone=customers[0].phone,
        origin="Nairobi Warehouse",
        destination="Mombasa Port",
        description="Electronics — 2 pallets",
        weight_kg=450.5,
        priority=ShipmentPriority.STANDARD,
        shipping_cost=12500.0,
        status=ShipmentStatus.IN_TRANSIT,
    )
    db.add(shipment)
    db.flush()
    db.add(
        StatusHistory(
            shipment_id=shipment.id,
            status=ShipmentStatus.PENDING,
            notes="Order received",
        )
    )
    db.add(
        StatusHistory(
            shipment_id=shipment.id,
            status=ShipmentStatus.IN_TRANSIT,
            notes="Left Nairobi hub",
        )
    )
    db.commit()
    db.close()
    print("Sample data seeded.")
