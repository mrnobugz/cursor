"""Analytics helpers for dashboard and reports."""
from sqlalchemy import func
from sqlalchemy.orm import Session

from models import Customer, Driver, Shipment, ShipmentStatus, SmsLog


def get_dashboard_data(db: Session) -> dict:
    total = db.query(func.count(Shipment.id)).scalar() or 0
    delivered = (
        db.query(func.count(Shipment.id))
        .filter(Shipment.status == ShipmentStatus.DELIVERED)
        .scalar()
        or 0
    )
    in_transit = (
        db.query(func.count(Shipment.id))
        .filter(Shipment.status == ShipmentStatus.IN_TRANSIT)
        .scalar()
        or 0
    )
    pending = (
        db.query(func.count(Shipment.id))
        .filter(Shipment.status == ShipmentStatus.PENDING)
        .scalar()
        or 0
    )
    out_for_delivery = (
        db.query(func.count(Shipment.id))
        .filter(Shipment.status == ShipmentStatus.OUT_FOR_DELIVERY)
        .scalar()
        or 0
    )
    cancelled = (
        db.query(func.count(Shipment.id))
        .filter(Shipment.status == ShipmentStatus.CANCELLED)
        .scalar()
        or 0
    )
    total_weight = db.query(func.coalesce(func.sum(Shipment.weight_kg), 0)).scalar() or 0
    total_revenue = (
        db.query(func.coalesce(func.sum(Shipment.shipping_cost), 0)).scalar() or 0
    )
    sms_sent = db.query(func.count(SmsLog.id)).filter(SmsLog.status == "sent").scalar() or 0
    sms_total = db.query(func.count(SmsLog.id)).scalar() or 0
    available_drivers = (
        db.query(func.count(Driver.id)).filter(Driver.is_available == 1).scalar() or 0
    )

    status_breakdown = []
    for status in ShipmentStatus:
        count = (
            db.query(func.count(Shipment.id))
            .filter(Shipment.status == status)
            .scalar()
            or 0
        )
        status_breakdown.append({"status": status.value, "label": status.value.replace("_", " "), "count": count})

    delivery_rate = round((delivered / total * 100) if total else 0, 1)
    sms_success_rate = round((sms_sent / sms_total * 100) if sms_total else 0, 1)

    return {
        "total_shipments": total,
        "delivered": delivered,
        "in_transit": in_transit,
        "pending": pending,
        "out_for_delivery": out_for_delivery,
        "cancelled": cancelled,
        "customers": db.query(func.count(Customer.id)).scalar() or 0,
        "drivers": db.query(func.count(Driver.id)).scalar() or 0,
        "available_drivers": available_drivers,
        "total_weight": round(float(total_weight), 1),
        "total_revenue": round(float(total_revenue), 2),
        "delivery_rate": delivery_rate,
        "sms_success_rate": sms_success_rate,
        "status_breakdown": status_breakdown,
    }
