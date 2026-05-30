"""SMS engine — sends notifications via Africastalking gateway."""

import logging
from typing import TypedDict

from sqlalchemy.orm import Session

from config import settings
from models import Shipment
from services.sms import get_sms_sender, send_sms

logger = logging.getLogger(__name__)


class SmsDeliveryResult(TypedDict):
    role: str
    phone: str
    success: bool
    simulated: bool


class ShipmentSmsResult(TypedDict):
    tracking_number: str
    gateway_sender: str
    deliveries: list[SmsDeliveryResult]


def _sender_created_message(shipment: Shipment) -> str:
    return (
        f"[{settings.app_name}] Shipment registered.\n"
        f"Tracking: {shipment.tracking_number}\n"
        f"Route: {shipment.origin} → {shipment.destination}\n"
        f"Receiver: {shipment.receiver_name} ({shipment.receiver_phone})\n"
        f"Weight: {shipment.weight_kg} kg\n"
        f"Status: PENDING"
    )


def _receiver_created_message(shipment: Shipment) -> str:
    return (
        f"[{settings.app_name}] Incoming shipment.\n"
        f"Tracking: {shipment.tracking_number}\n"
        f"From: {shipment.sender_name} ({shipment.sender_phone})\n"
        f"Route: {shipment.origin} → {shipment.destination}\n"
        f"Weight: {shipment.weight_kg} kg\n"
        f"You will receive SMS updates on delivery progress."
    )


def notify_shipment_created(db: Session, shipment: Shipment) -> ShipmentSmsResult:
    """
    Send SMS to sender and receiver through Africastalking after shipment creation.
    Skips duplicate numbers (same phone gets one combined-style send per role attempt).
    """
    gateway_sender = get_sms_sender()
    deliveries: list[SmsDeliveryResult] = []
    seen_phones: set[str] = set()

    targets = [
        ("sender", shipment.sender_phone, _sender_created_message(shipment)),
        ("receiver", shipment.receiver_phone, _receiver_created_message(shipment)),
    ]

    for role, phone, message in targets:
        if phone in seen_phones:
            logger.info("Skipping duplicate SMS to %s for role %s", phone, role)
            continue
        seen_phones.add(phone)

        try:
            result = send_sms(db, phone, message)
            deliveries.append(
                {
                    "role": role,
                    "phone": phone,
                    "success": bool(result.get("success")),
                    "simulated": bool(result.get("simulated")),
                }
            )
        except ValueError as exc:
            logger.warning("Invalid phone for %s: %s", role, exc)
            deliveries.append(
                {"role": role, "phone": phone, "success": False, "simulated": False}
            )

    return {
        "tracking_number": shipment.tracking_number,
        "gateway_sender": gateway_sender,
        "deliveries": deliveries,
    }


def notify_shipment_update(
    db: Session,
    shipment: Shipment,
    status: str,
    notes: str = "",
) -> ShipmentSmsResult:
    """Notify sender and receiver when shipment status changes."""
    gateway_sender = get_sms_sender()
    status_label = status.replace("_", " ").upper()
    note_line = f"\nNote: {notes}" if notes.strip() else ""

    deliveries: list[SmsDeliveryResult] = []
    seen_phones: set[str] = set()

    targets = [
        (
            "sender",
            shipment.sender_phone,
            (
                f"[{settings.app_name}] Update for {shipment.tracking_number}\n"
                f"Status: {status_label}\n"
                f"Route: {shipment.origin} → {shipment.destination}"
                f"{note_line}"
            ),
        ),
        (
            "receiver",
            shipment.receiver_phone,
            (
                f"[{settings.app_name}] Shipment {shipment.tracking_number}\n"
                f"Status: {status_label}\n"
                f"Destination: {shipment.destination}"
                f"{note_line}"
            ),
        ),
    ]

    for role, phone, message in targets:
        if phone in seen_phones:
            continue
        seen_phones.add(phone)
        result = send_sms(db, phone, message)
        deliveries.append(
            {
                "role": role,
                "phone": phone,
                "success": bool(result.get("success")),
                "simulated": bool(result.get("simulated")),
            }
        )

    return {
        "tracking_number": shipment.tracking_number,
        "gateway_sender": gateway_sender,
        "deliveries": deliveries,
    }
