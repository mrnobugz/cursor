from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from database import get_db
from models import Customer, Driver, Shipment, ShipmentStatus, StatusHistory
from schemas import (
    CustomerCreate,
    CustomerResponse,
    DriverCreate,
    DriverResponse,
    ShipmentCreate,
    ShipmentResponse,
    ShipmentStatusUpdate,
)
from services.sms import validate_phone
from services.sms_engine import notify_shipment_created, notify_shipment_update
from utils import generate_tracking_number

router = APIRouter(prefix="/api", tags=["api"])


@router.get("/customers", response_model=List[CustomerResponse])
def list_customers(db: Session = Depends(get_db)):
    return db.query(Customer).order_by(Customer.created_at.desc()).all()


@router.post("/customers", response_model=CustomerResponse)
def create_customer(data: CustomerCreate, db: Session = Depends(get_db)):
    existing = db.query(Customer).filter(Customer.email == data.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    customer = Customer(**data.model_dump())
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return customer


@router.get("/drivers", response_model=List[DriverResponse])
def list_drivers(db: Session = Depends(get_db)):
    return db.query(Driver).order_by(Driver.name).all()


@router.post("/drivers", response_model=DriverResponse)
def create_driver(data: DriverCreate, db: Session = Depends(get_db)):
    driver = Driver(**data.model_dump())
    db.add(driver)
    db.commit()
    db.refresh(driver)
    return driver


@router.get("/shipments", response_model=List[ShipmentResponse])
def list_shipments(
    status: Optional[ShipmentStatus] = None,
    db: Session = Depends(get_db),
):
    q = db.query(Shipment)
    if status:
        q = q.filter(Shipment.status == status)
    return q.order_by(Shipment.created_at.desc()).all()


@router.get("/shipments/{shipment_id}", response_model=ShipmentResponse)
def get_shipment(shipment_id: int, db: Session = Depends(get_db)):
    shipment = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")
    return shipment


@router.get("/track/{tracking_number}")
def track_shipment(tracking_number: str, db: Session = Depends(get_db)):
    shipment = (
        db.query(Shipment)
        .options(
            joinedload(Shipment.customer),
            joinedload(Shipment.driver),
            joinedload(Shipment.status_history),
        )
        .filter(Shipment.tracking_number == tracking_number.upper())
        .first()
    )
    if not shipment:
        raise HTTPException(status_code=404, detail="Tracking number not found")
    return {
        "tracking_number": shipment.tracking_number,
        "status": shipment.status.value,
        "sender_name": shipment.sender_name,
        "sender_phone": shipment.sender_phone,
        "receiver_name": shipment.receiver_name,
        "receiver_phone": shipment.receiver_phone,
        "origin": shipment.origin,
        "destination": shipment.destination,
        "description": shipment.description,
        "weight_kg": shipment.weight_kg,
        "customer_name": shipment.customer.name,
        "driver_name": shipment.driver.name if shipment.driver else None,
        "estimated_delivery": shipment.estimated_delivery,
        "history": [
            {
                "status": h.status.value,
                "notes": h.notes,
                "sms_sent": bool(h.sms_sent),
                "created_at": h.created_at.isoformat(),
            }
            for h in shipment.status_history
        ],
    }


@router.post("/shipments", response_model=ShipmentResponse)
def create_shipment(data: ShipmentCreate, db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.id == data.customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    if data.driver_id:
        driver = db.query(Driver).filter(Driver.id == data.driver_id).first()
        if not driver:
            raise HTTPException(status_code=404, detail="Driver not found")

    shipment = Shipment(
        tracking_number=generate_tracking_number(),
        customer_id=data.customer_id,
        driver_id=data.driver_id,
        sender_name=data.sender_name,
        sender_phone=validate_phone(data.sender_phone),
        receiver_name=data.receiver_name,
        receiver_phone=validate_phone(data.receiver_phone),
        origin=data.origin,
        destination=data.destination,
        description=data.description,
        weight_kg=data.weight_kg,
        estimated_delivery=data.estimated_delivery,
        status=ShipmentStatus.PENDING,
    )
    db.add(shipment)
    db.flush()

    history = StatusHistory(
        shipment_id=shipment.id,
        status=ShipmentStatus.PENDING,
        notes="Shipment created",
    )
    db.add(history)
    db.flush()

    sms_result = notify_shipment_created(db, shipment)
    history.sms_sent = 1 if any(d["success"] for d in sms_result.get("deliveries", [])) else 0
    db.commit()
    db.refresh(shipment)
    return shipment


@router.patch("/shipments/{shipment_id}/status", response_model=ShipmentResponse)
def update_shipment_status(
    shipment_id: int,
    data: ShipmentStatusUpdate,
    db: Session = Depends(get_db),
):
    shipment = (
        db.query(Shipment)
        .options(joinedload(Shipment.customer))
        .filter(Shipment.id == shipment_id)
        .first()
    )
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")

    shipment.status = data.status
    shipment.updated_at = datetime.utcnow()

    history = StatusHistory(
        shipment_id=shipment.id,
        status=data.status,
        notes=data.notes,
    )
    db.add(history)

    sms_sent = 0
    if data.notify_receiver:
        sms_result = notify_shipment_update(db, shipment, data.status.value, data.notes)
        sms_sent = 1 if any(d["success"] for d in sms_result["deliveries"]) else 0
    history.sms_sent = sms_sent

    db.commit()
    db.refresh(shipment)
    return shipment


@router.delete("/shipments/{shipment_id}")
def delete_shipment(shipment_id: int, db: Session = Depends(get_db)):
    shipment = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")
    db.delete(shipment)
    db.commit()
    return {"ok": True}
