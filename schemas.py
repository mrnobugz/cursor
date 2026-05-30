from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from models import ShipmentStatus


class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str
    phone: str = Field(..., min_length=8, max_length=20)
    address: str = Field(..., min_length=5)


class CustomerResponse(CustomerCreate):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class DriverCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=8, max_length=20)
    license_number: str
    vehicle_plate: str


class DriverResponse(DriverCreate):
    id: int
    is_available: int
    created_at: datetime

    class Config:
        from_attributes = True


class ShipmentCreate(BaseModel):
    customer_id: int
    driver_id: Optional[int] = None
    sender_name: str = Field(..., min_length=2, max_length=120)
    sender_phone: str = Field(..., min_length=8, max_length=20)
    receiver_name: str = Field(..., min_length=2, max_length=120)
    receiver_phone: str = Field(..., min_length=8, max_length=20)
    origin: str
    destination: str
    description: str
    weight_kg: float = Field(..., gt=0)
    estimated_delivery: Optional[datetime] = None


class ShipmentStatusUpdate(BaseModel):
    status: ShipmentStatus
    notes: str = ""
    notify_receiver: bool = True


class ShipmentResponse(BaseModel):
    id: int
    tracking_number: str
    customer_id: int
    driver_id: Optional[int]
    sender_name: str
    sender_phone: str
    receiver_name: str
    receiver_phone: str
    origin: str
    destination: str
    description: str
    weight_kg: float
    status: ShipmentStatus
    estimated_delivery: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
