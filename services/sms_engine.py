"""SMS engine — notifies logistics sender & receiver via Africastalking bulk API."""

import logging
from typing import TypedDict

from sqlalchemy.orm import Session

from config import settings
from models import Shipment
from services.sms import get_sms_sender, send_logistics_sms, validate_phone

logger = logging.getLogger(__name__)


class SmsDeliveryResult(TypedDict):
    role: str
    phone: str
    success: bool
    simulated: bool


class ShipmentSmsResult(TypedDict):
    tracking_number: str
    gateway_sender: str
    sender_phone: str
    receiver_phone: str
    deliveries: list[SmsDeliveryResult]
    all_success: bool


def _sender_created_message(shipment: Shipment) -> str:
    return (
        f"{settings.app_name}: Shipment registered. "
        f"Tracking {shipment.tracking_number}. "
        f"Route {shipment.origin} to {shipment.destination}. "
        f"Receiver {shipment.receiver_name} ({shipment.receiver_phone}). "
        f"Weight {shipment.weight_kg}kg. Status PENDING."
    )


def _receiver_created_message(shipment: Shipment) -> str:
    return (
        f"{settings.app_name}: Incoming shipment. "
        f"Tracking {shipment.tracking_number}. "
        f"From {shipment.sender_name} ({shipment.sender_phone}). "
        f"Route {shipment.origin} to {shipment.destination}. "
        f"Weight {shipment.weight_kg}kg. You will get delivery updates by SMS."
    )


def _sender_update_message(shipment: Shipment, status: str, notes: str) -> str:
    status_label = status.replace("_", " ").upper()
    msg = (
        f"{settings.app_name}: Update for {shipment.tracking_number}. "
        f"Status {status_label}. Route {shipment.origin} to {shipment.destination}."
    )
    if notes.strip():
        msg += f" Note: {notes.strip()}."
    return msg


def _receiver_update_message(shipment: Shipment, status: str, notes: str) -> str:
    status_label = status.replace("_", " ").upper()
    msg = (
        f"{settings.app_name}: Shipment {shipment.tracking_number}. "
        f"Status {status_label}. Destination {shipment.destination}."
    )
    if notes.strip():
        msg += f" Note: {notes.strip()}."
    return msg


def _dispatch(db: Session, shipment: Shipment, sender_msg: str, receiver_msg: str) -> ShipmentSmsResult:
    try:
        sender_phone = validate_phone(shipment.sender_phone)
        receiver_phone = validate_phone(shipment.receiver_phone)
    except ValueError as exc:
        logger.error("Invalid logistics phone on shipment %s: %s", shipment.tracking_number, exc)
        return {
            "tracking_number": shipment.tracking_number,
            "gateway_sender": get_sms_sender(),
            "sender_phone": shipment.sender_phone,
            "receiver_phone": shipment.receiver_phone,
            "deliveries": [],
            "all_success": False,
        }

    result = send_logistics_sms(
        db,
        sender_phone=sender_phone,
        receiver_phone=receiver_phone,
        sender_message=sender_msg,
        receiver_message=receiver_msg,
    )

    return {
        "tracking_number": shipment.tracking_number,
        "gateway_sender": result["gateway_sender"],
        "sender_phone": sender_phone,
        "receiver_phone": receiver_phone,
        "deliveries": result["deliveries"],
        "all_success": result["all_success"],
    }


def notify_shipment_created(db: Session, shipment: Shipment) -> ShipmentSmsResult:
    """Send Africastalking SMS to logistics sender AND receiver after shipment creation."""
    return _dispatch(
        db,
        shipment,
        _sender_created_message(shipment),
        _receiver_created_message(shipment),
    )


def notify_shipment_update(
    db: Session,
    shipment: Shipment,
    status: str,
    notes: str = "",
) -> ShipmentSmsResult:
    """Send Africastalking SMS to logistics sender AND receiver on status change."""
    return _dispatch(
        db,
        shipment,
        _sender_update_message(shipment, status, notes),
        _receiver_update_message(shipment, status, notes),
    )
