import enum
from datetime import datetime

from sqlalchemy import Column, DateTime, Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from database import Base


class ShipmentStatus(str, enum.Enum):
    PENDING = "pending"
    PICKED_UP = "picked_up"
    IN_TRANSIT = "in_transit"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class ShipmentPriority(str, enum.Enum):
    STANDARD = "standard"
    EXPRESS = "express"
    URGENT = "urgent"


def _enum_values(enum_class):
    return [member.value for member in enum_class]


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(120), unique=True, index=True)
    phone = Column(String(20), nullable=False)
    address = Column(Text, nullable=False)
    
    created_at = Column(DateTime, default=datetime.utcnow)

    shipments = relationship("Shipment", back_populates="customer")


class Driver(Base):
    __tablename__ = "drivers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    phone = Column(String(20), nullable=False, unique=True)
    license_number = Column(String(50), nullable=False, unique=True)
    vehicle_plate = Column(String(20), nullable=False)
    is_available = Column(Integer, default=1)
    created_at = Column(DateTime, default=datetime.utcnow)

    shipments = relationship("Shipment", back_populates="driver")


class Shipment(Base):
    __tablename__ = "shipments"

    id = Column(Integer, primary_key=True, index=True)
    tracking_number = Column(String(30), unique=True, index=True, nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    driver_id = Column(Integer, ForeignKey("drivers.id"), nullable=True)
    sender_name = Column(String(120), nullable=False)
    sender_phone = Column(String(20), nullable=False)
    receiver_name = Column(String(120), nullable=False)
    receiver_phone = Column(String(20), nullable=False)
    origin = Column(String(200), nullable=False)
    destination = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    weight_kg = Column(Float, nullable=False)
    priority = Column(
        Enum(ShipmentPriority, values_callable=_enum_values),
        default=ShipmentPriority.STANDARD,
    )
    shipping_cost = Column(Float, nullable=True)
    status = Column(
        Enum(ShipmentStatus, values_callable=_enum_values),
        default=ShipmentStatus.PENDING,
    )
    estimated_delivery = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    customer = relationship("Customer", back_populates="shipments")
    driver = relationship("Driver", back_populates="shipments")
    status_history = relationship(
        "StatusHistory", back_populates="shipment", order_by="StatusHistory.created_at"
    )


class StatusHistory(Base):
    __tablename__ = "status_history"

    id = Column(Integer, primary_key=True, index=True)
    shipment_id = Column(Integer, ForeignKey("shipments.id"), nullable=False)
    status = Column(Enum(ShipmentStatus, values_callable=_enum_values), nullable=False)
    notes = Column(Text, default="")
    sms_sent = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    shipment = relationship("Shipment", back_populates="status_history")


class SmsLog(Base):
    __tablename__ = "sms_logs"

    id = Column(Integer, primary_key=True, index=True)
    sender = Column(String(50), nullable=False)
    recipient = Column(String(20), nullable=False)
    message = Column(Text, nullable=False)
    status = Column(String(50), default="pending")
    provider_response = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
