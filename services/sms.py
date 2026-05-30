import logging
import re

import africastalking
from sqlalchemy.orm import Session

from config import settings
from models import SmsLog

logger = logging.getLogger(__name__)
_initialized = False


def _init_africastalking():
    global _initialized
    if _initialized:
        return
    if not settings.at_api_key:
        logger.warning("Africastalking API key not set — SMS will be logged only.")
        return
    africastalking.initialize(settings.at_username, settings.at_api_key)
    _initialized = True


def normalize_phone(phone: str) -> str:
    phone = phone.strip().replace(" ", "").replace("-", "")
    if phone.startswith("+"):
        return phone
    if phone.startswith("0"):
        return "+254" + phone[1:]
    if not phone.startswith("+"):
        return "+" + phone
    return phone


def validate_phone(phone: str) -> str:
    normalized = normalize_phone(phone)
    if not re.match(r"^\+\d{9,15}$", normalized):
        raise ValueError(f"Invalid phone number: {phone}")
    return normalized


def get_sms_sender() -> str:
    """Africastalking sender ID or registered sender phone number."""
    if settings.at_sender_phone:
        return normalize_phone(settings.at_sender_phone)
    return settings.at_sender_id


def send_sms(db: Session, receiver_phone: str, message: str) -> dict:
    """Send SMS via Africastalking: sender from config, receiver phone required."""
    receiver = validate_phone(receiver_phone)
    sender = get_sms_sender()
    log = SmsLog(sender=sender, recipient=receiver, message=message, status="pending")
    db.add(log)
    db.flush()

    if not settings.at_api_key:
        log.status = "simulated"
        log.provider_response = (
            f"Simulated SMS from {sender} to {receiver} — no API key configured."
        )
        db.commit()
        return {
            "success": True,
            "simulated": True,
            "sender": sender,
            "receiver": receiver,
            "message": log.provider_response,
        }

    try:
        _init_africastalking()
        sms = africastalking.SMS
        sender_id = None if settings.at_username == "sandbox" else sender
        response = sms.send(message, [receiver], sender_id)
        data = response.get("SMSMessageData", {})
        recipients = data.get("Recipients", [])
        if recipients and recipients[0].get("status") == "Success":
            log.status = "sent"
            log.provider_response = str(response)
            db.commit()
            return {
                "success": True,
                "sender": sender,
                "receiver": receiver,
                "response": response,
            }
        log.status = "failed"
        log.provider_response = str(response)
        db.commit()
        return {"success": False, "sender": sender, "receiver": receiver, "response": response}
    except Exception as exc:
        logger.exception("SMS send failed")
        log.status = "error"
        log.provider_response = str(exc)
        db.commit()
        return {"success": False, "sender": sender, "receiver": receiver, "error": str(exc)}

