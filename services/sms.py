"""
Africastalking SMS gateway — official Python SDK v1.2.7.

Bulk SMS: https://developers.africastalking.com/docs/sms/sending/bulk
Uses SMS.send() with bulkSMSMode=1 (set by the SDK).
"""

import logging
import re

import africastalking
from sqlalchemy.orm import Session

from config import settings
from models import SmsLog

logger = logging.getLogger(__name__)
_initialized = False
SUCCESS_CODES = {100, 101}


def _init_sdk():
    global _initialized
    if _initialized or not settings.at_api_key:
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
    if settings.at_sender_phone:
        return normalize_phone(settings.at_sender_phone)
    return settings.at_sender_id


def _sender_id_for_api():
    """Sandbox: no from ID. Production: use AT_SENDER_ID."""
    if settings.at_username.lower() == "sandbox":
        return None
    return settings.at_sender_id or None


def _recipient_ok(recipient: dict) -> bool:
    code = recipient.get("statusCode")
    if code is not None and int(code) in SUCCESS_CODES:
        return True
    return recipient.get("status", "").lower() == "success"


def _parse_sdk_response(body: dict) -> dict:
    data = body.get("SMSMessageData", {})
    recipients = data.get("Recipients", [])
    results = []
    for r in recipients:
        results.append(
            {
                "phone": r.get("number", ""),
                "status": r.get("status", ""),
                "statusCode": r.get("statusCode"),
                "success": _recipient_ok(r),
                "cost": r.get("cost", ""),
            }
        )
    all_ok = bool(results) and all(r["success"] for r in results)
    return {
        "success": all_ok,
        "message": data.get("Message", ""),
        "recipients": results,
        "raw": body,
    }


def send_bulk_sms(
    db: Session,
    phones: list[str],
    message: str,
    role: str = "",
) -> dict:
    """
    Send bulk SMS via africastalking 1.2.7 SDK.
    Same message to comma-separated recipients (bulkSMSMode=1).
    """
    validated = [validate_phone(p) for p in phones]
    gateway_sender = get_sms_sender()
    logs = []

    for phone in validated:
        log = SmsLog(
            sender=gateway_sender,
            recipient=phone,
            message=f"[{role}] {message}" if role else message,
            status="pending",
        )
        db.add(log)
        logs.append(log)
    db.flush()

    if not settings.at_api_key:
        for log in logs:
            log.status = "simulated"
            log.provider_response = (
                f"Simulated (africastalking 1.2.7) from {gateway_sender} to {log.recipient}"
            )
        db.commit()
        return {
            "success": True,
            "simulated": True,
            "sender": gateway_sender,
            "phones": validated,
            "recipients": [{"phone": p, "success": True} for p in validated],
        }

    try:
        _init_sdk()
        response = africastalking.SMS.send(
            message,
            validated,
            _sender_id_for_api(),
        )
        parsed = _parse_sdk_response(response)

        for log in logs:
            match = next(
                (r for r in parsed.get("recipients", []) if r["phone"] == log.recipient),
                None,
            )
            log.status = "sent" if match and match["success"] else "failed"
            log.provider_response = str(parsed.get("raw", parsed))

        db.commit()
        return {
            "success": parsed["success"],
            "sender": gateway_sender,
            "phones": validated,
            "recipients": parsed.get("recipients", []),
            "response": parsed,
        }
    except Exception as exc:
        logger.exception("Africastalking SDK SMS failed")
        for log in logs:
            log.status = "error"
            log.provider_response = str(exc)
        db.commit()
        return {
            "success": False,
            "sender": gateway_sender,
            "phones": validated,
            "error": str(exc),
        }


def send_sms(db: Session, receiver_phone: str, message: str, role: str = "") -> dict:
    phone = validate_phone(receiver_phone)
    result = send_bulk_sms(db, [phone], message, role=role)
    return {
        "success": bool(result.get("success")),
        "simulated": bool(result.get("simulated")),
        "sender": result.get("sender"),
        "receiver": phone,
        "role": role,
        "response": result.get("response"),
        "error": result.get("error"),
    }


def send_logistics_sms(
    db: Session,
    *,
    sender_phone: str,
    receiver_phone: str,
    sender_message: str,
    receiver_message: str,
) -> dict:
    """Notify logistics sender and receiver (separate messages via SDK bulk send)."""
    sender = validate_phone(sender_phone)
    receiver = validate_phone(receiver_phone)
    deliveries = []

    if sender == receiver:
        combined = f"{sender_message}\n\n---\n\n{receiver_message}"
        result = send_bulk_sms(db, [sender], combined, role="sender+receiver")
        deliveries.append(
            {
                "role": "sender+receiver",
                "phone": sender,
                "success": bool(result.get("success")),
                "simulated": bool(result.get("simulated")),
            }
        )
    else:
        for role, phone, msg in [
            ("sender", sender, sender_message),
            ("receiver", receiver, receiver_message),
        ]:
            result = send_sms(db, phone, msg, role=role)
            deliveries.append(
                {
                    "role": role,
                    "phone": phone,
                    "success": bool(result.get("success")),
                    "simulated": bool(result.get("simulated")),
                }
            )

    return {
        "gateway_sender": get_sms_sender(),
        "deliveries": deliveries,
        "all_success": all(d["success"] for d in deliveries),
    }
