from pathlib import Path

from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from config import settings
from database import get_db, init_db
from models import Customer, Driver, Shipment, ShipmentStatus, SmsLog
from routers import api
from seed import seed
from services.sms import get_sms_sender, validate_phone
from services.sms_engine import notify_shipment_created, notify_shipment_update
from utils import generate_tracking_number

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title=settings.app_name, debug=settings.debug)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

app.include_router(api.router)


@app.on_event("startup")
def on_startup():
    init_db()
    if settings.seed_data:
        seed()


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name}


def _stats(db: Session):
    return {
        "total_shipments": db.query(func.count(Shipment.id)).scalar() or 0,
        "in_transit": db.query(func.count(Shipment.id))
        .filter(Shipment.status == ShipmentStatus.IN_TRANSIT)
        .scalar()
        or 0,
        "delivered": db.query(func.count(Shipment.id))
        .filter(Shipment.status == ShipmentStatus.DELIVERED)
        .scalar()
        or 0,
        "customers": db.query(func.count(Customer.id)).scalar() or 0,
        "drivers": db.query(func.count(Driver.id)).scalar() or 0,
    }


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    recent = (
        db.query(Shipment)
        .options(joinedload(Shipment.customer), joinedload(Shipment.driver))
        .order_by(Shipment.updated_at.desc())
        .limit(8)
        .all()
    )
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "app_name": settings.app_name,
            "stats": _stats(db),
            "recent_shipments": recent,
            "statuses": ShipmentStatus,
        },
    )


@app.get("/shipments", response_class=HTMLResponse)
def shipments_page(request: Request, db: Session = Depends(get_db)):
    shipments = (
        db.query(Shipment)
        .options(joinedload(Shipment.customer), joinedload(Shipment.driver))
        .order_by(Shipment.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(
        "shipments.html",
        {
            "request": request,
            "app_name": settings.app_name,
            "shipments": shipments,
            "statuses": ShipmentStatus,
        },
    )


@app.get("/shipments/new", response_class=HTMLResponse)
def new_shipment_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(
        "shipment_form.html",
        {
            "request": request,
            "app_name": settings.app_name,
            "customers": db.query(Customer).order_by(Customer.name).all(),
            "drivers": db.query(Driver).filter(Driver.is_available == 1).all(),
        },
    )


@app.post("/shipments/new")
def create_shipment_web(
    customer_id: int = Form(...),
    driver_id: str = Form(""),
    sender_name: str = Form(...),
    sender_phone: str = Form(...),
    receiver_name: str = Form(...),
    receiver_phone: str = Form(...),
    origin: str = Form(...),
    destination: str = Form(...),
    description: str = Form(...),
    weight_kg: float = Form(...),
    db: Session = Depends(get_db),
):
    from models import StatusHistory

    shipment = Shipment(
        tracking_number=generate_tracking_number(),
        customer_id=customer_id,
        driver_id=int(driver_id) if driver_id else None,
        sender_name=sender_name,
        sender_phone=validate_phone(sender_phone),
        receiver_name=receiver_name,
        receiver_phone=validate_phone(receiver_phone),
        origin=origin,
        destination=destination,
        description=description,
        weight_kg=weight_kg,
        status=ShipmentStatus.PENDING,
    )
    db.add(shipment)
    db.flush()
    history = StatusHistory(
        shipment_id=shipment.id,
        status=ShipmentStatus.PENDING,
        notes="Shipment created via web",
    )
    db.add(history)
    db.flush()

    sms_result = notify_shipment_created(db, shipment)
    history.sms_sent = 1 if any(d["success"] for d in sms_result["deliveries"]) else 0
    db.commit()
    return RedirectResponse("/shipments", status_code=303)


@app.post("/shipments/{shipment_id}/status")
def update_status_web(
    shipment_id: int,
    status: ShipmentStatus = Form(...),
    notes: str = Form(""),
    notify_receiver: str = Form("on"),
    db: Session = Depends(get_db),
):
    from datetime import datetime
    from models import StatusHistory

    shipment = (
        db.query(Shipment)
        .options(joinedload(Shipment.customer))
        .filter(Shipment.id == shipment_id)
        .first()
    )
    if shipment:
        shipment.status = status
        shipment.updated_at = datetime.utcnow()
        history = StatusHistory(shipment_id=shipment.id, status=status, notes=notes)
        db.add(history)
        if notify_receiver == "on":
            sms_result = notify_shipment_update(db, shipment, status.value, notes)
            history.sms_sent = 1 if any(d["success"] for d in sms_result["deliveries"]) else 0
        db.commit()
    return RedirectResponse("/shipments", status_code=303)


@app.get("/customers", response_class=HTMLResponse)
def customers_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(
        "customers.html",
        {
            "request": request,
            "app_name": settings.app_name,
            "customers": db.query(Customer).order_by(Customer.name).all(),
        },
    )


@app.post("/customers/new")
def create_customer_web(
    name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    address: str = Form(...),
    db: Session = Depends(get_db),
):
    db.add(Customer(name=name, email=email, phone=phone, address=address))
    db.commit()
    return RedirectResponse("/customers", status_code=303)


@app.get("/drivers", response_class=HTMLResponse)
def drivers_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(
        "drivers.html",
        {
            "request": request,
            "app_name": settings.app_name,
            "drivers": db.query(Driver).order_by(Driver.name).all(),
        },
    )


@app.post("/drivers/new")
def create_driver_web(
    name: str = Form(...),
    phone: str = Form(...),
    license_number: str = Form(...),
    vehicle_plate: str = Form(...),
    db: Session = Depends(get_db),
):
    db.add(
        Driver(
            name=name,
            phone=phone,
            license_number=license_number,
            vehicle_plate=vehicle_plate,
        )
    )
    db.commit()
    return RedirectResponse("/drivers", status_code=303)


@app.get("/track", response_class=HTMLResponse)
def track_page(request: Request, q: str = ""):
    return templates.TemplateResponse(
        "track.html",
        {"request": request, "app_name": settings.app_name, "query": q},
    )


@app.get("/sms-logs", response_class=HTMLResponse)
def sms_logs_page(request: Request, db: Session = Depends(get_db)):
    logs = db.query(SmsLog).order_by(SmsLog.created_at.desc()).limit(50).all()
    return templates.TemplateResponse(
        "sms_logs.html",
        {
            "request": request,
            "app_name": settings.app_name,
            "logs": logs,
            "sms_sender": get_sms_sender(),
        },
    )
