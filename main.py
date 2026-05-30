from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload

from config import settings
from database import get_db, init_db
from models import Customer, Driver, Shipment, ShipmentPriority, ShipmentStatus, SmsLog
from routers import api
from seed import seed
from services.analytics import get_dashboard_data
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


def _ctx(request: Request, **extra):
    return {"request": request, "app_name": settings.app_name, **extra}


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    recent = (
        db.query(Shipment)
        .options(joinedload(Shipment.customer), joinedload(Shipment.driver))
        .order_by(Shipment.updated_at.desc())
        .limit(6)
        .all()
    )
    stats = get_dashboard_data(db)
    return templates.TemplateResponse(
        "dashboard.html",
        _ctx(request, stats=stats, recent_shipments=recent, statuses=ShipmentStatus),
    )


@app.get("/analytics", response_class=HTMLResponse)
def analytics_page(request: Request, db: Session = Depends(get_db)):
    stats = get_dashboard_data(db)
    top_routes = (
        db.query(Shipment.origin, Shipment.destination, Shipment.id)
        .limit(100)
        .all()
    )
    route_counts: dict[str, int] = {}
    for origin, dest, _ in top_routes:
        key = f"{origin} → {dest}"
        route_counts[key] = route_counts.get(key, 0) + 1
    popular_routes = sorted(route_counts.items(), key=lambda x: x[1], reverse=True)[:5]
    recent_sms = db.query(SmsLog).order_by(SmsLog.created_at.desc()).limit(8).all()
    return templates.TemplateResponse(
        "analytics.html",
        _ctx(request, stats=stats, popular_routes=popular_routes, recent_sms=recent_sms),
    )


@app.get("/shipments", response_class=HTMLResponse)
def shipments_page(
    request: Request,
    db: Session = Depends(get_db),
    q: str = "",
    status: Optional[ShipmentStatus] = None,
    priority: Optional[ShipmentPriority] = None,
):
    query = db.query(Shipment).options(
        joinedload(Shipment.customer), joinedload(Shipment.driver)
    )
    if status:
        query = query.filter(Shipment.status == status)
    if priority:
        query = query.filter(Shipment.priority == priority)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            (Shipment.tracking_number.ilike(like))
            | (Shipment.sender_name.ilike(like))
            | (Shipment.receiver_name.ilike(like))
            | (Shipment.origin.ilike(like))
            | (Shipment.destination.ilike(like))
        )
    shipments = query.order_by(Shipment.created_at.desc()).all()
    return templates.TemplateResponse(
        "shipments.html",
        _ctx(
            request,
            shipments=shipments,
            statuses=ShipmentStatus,
            priorities=ShipmentPriority,
            filters={"q": q, "status": status, "priority": priority},
        ),
    )


@app.get("/shipments/new", response_class=HTMLResponse)
def new_shipment_page(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(
        "shipment_form.html",
        _ctx(
            request,
            customers=db.query(Customer).order_by(Customer.name).all(),
            drivers=db.query(Driver).filter(Driver.is_available == 1).all(),
            priorities=ShipmentPriority,
        ),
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
    priority: ShipmentPriority = Form(ShipmentPriority.STANDARD),
    shipping_cost: str = Form(""),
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
        priority=priority,
        shipping_cost=float(shipping_cost) if shipping_cost else None,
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
    history.sms_sent = 1 if sms_result.get("all_success") or any(
        d["success"] for d in sms_result.get("deliveries", [])
    ) else 0
    db.commit()
    return RedirectResponse(f"/shipments/{shipment.id}/receipt?print=1", status_code=303)


@app.get("/shipments/{shipment_id}/receipt", response_class=HTMLResponse)
def shipment_receipt(
    shipment_id: int,
    request: Request,
    db: Session = Depends(get_db),
    print: int = Query(0, alias="print"),
):
    shipment = (
        db.query(Shipment)
        .options(joinedload(Shipment.customer), joinedload(Shipment.driver))
        .filter(Shipment.id == shipment_id)
        .first()
    )
    if not shipment:
        return RedirectResponse("/shipments", status_code=303)
    return templates.TemplateResponse(
        "receipt.html",
        _ctx(request, shipment=shipment, auto_print=print == 1),
    )


@app.get("/shipments/{shipment_id}", response_class=HTMLResponse)
def shipment_detail(shipment_id: int, request: Request, db: Session = Depends(get_db)):
    shipment = (
        db.query(Shipment)
        .options(
            joinedload(Shipment.customer),
            joinedload(Shipment.driver),
            joinedload(Shipment.status_history),
        )
        .filter(Shipment.id == shipment_id)
        .first()
    )
    if not shipment:
        return RedirectResponse("/shipments", status_code=303)
    drivers = db.query(Driver).filter(Driver.is_available == 1).all()
    return templates.TemplateResponse(
        "shipment_detail.html",
        _ctx(
            request,
            shipment=shipment,
            drivers=drivers,
            statuses=ShipmentStatus,
            priorities=ShipmentPriority,
        ),
    )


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
        if status == ShipmentStatus.DELIVERED and shipment.driver:
            shipment.driver.is_available = 1
        history = StatusHistory(shipment_id=shipment.id, status=status, notes=notes)
        db.add(history)
        if notify_receiver == "on":
            sms_result = notify_shipment_update(db, shipment, status.value, notes)
            history.sms_sent = 1 if sms_result.get("all_success") or any(
                d["success"] for d in sms_result.get("deliveries", [])
            ) else 0
        db.commit()
    return RedirectResponse(f"/shipments/{shipment_id}", status_code=303)


@app.post("/shipments/{shipment_id}/assign-driver")
def assign_driver_web(
    shipment_id: int,
    driver_id: int = Form(...),
    db: Session = Depends(get_db),
):
    shipment = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    driver = db.query(Driver).filter(Driver.id == driver_id).first()
    if shipment and driver:
        if shipment.driver_id and shipment.driver_id != driver_id:
            old = db.query(Driver).filter(Driver.id == shipment.driver_id).first()
            if old:
                old.is_available = 1
        shipment.driver_id = driver_id
        driver.is_available = 0
        db.commit()
    return RedirectResponse(f"/shipments/{shipment_id}", status_code=303)


@app.get("/customers", response_class=HTMLResponse)
def customers_page(request: Request, db: Session = Depends(get_db)):
    customers = (
        db.query(Customer)
        .options(joinedload(Customer.shipments))
        .order_by(Customer.name)
        .all()
    )
    for c in customers:
        c.shipment_count = len(c.shipments) if c.shipments else 0
    return templates.TemplateResponse(
        "customers.html", _ctx(request, customers=customers)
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
    drivers = db.query(Driver).order_by(Driver.name).all()
    active_shipments = (
        db.query(Shipment)
        .filter(Shipment.status.notin_([ShipmentStatus.DELIVERED, ShipmentStatus.CANCELLED]))
        .all()
    )
    driver_load = {d.id: 0 for d in drivers}
    for s in active_shipments:
        if s.driver_id in driver_load:
            driver_load[s.driver_id] += 1
    return templates.TemplateResponse(
        "drivers.html",
        _ctx(request, drivers=drivers, driver_load=driver_load),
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


@app.post("/drivers/{driver_id}/toggle")
def toggle_driver_availability(driver_id: int, db: Session = Depends(get_db)):
    driver = db.query(Driver).filter(Driver.id == driver_id).first()
    if driver:
        driver.is_available = 0 if driver.is_available else 1
        db.commit()
    return RedirectResponse("/drivers", status_code=303)


@app.get("/track", response_class=HTMLResponse)
def track_page(request: Request, q: str = ""):
    return templates.TemplateResponse(
        "track.html", _ctx(request, query=q, statuses=ShipmentStatus)
    )


@app.get("/sms-logs", response_class=HTMLResponse)
def sms_logs_page(request: Request, db: Session = Depends(get_db)):
    logs = db.query(SmsLog).order_by(SmsLog.created_at.desc()).limit(50).all()
    stats = get_dashboard_data(db)
    return templates.TemplateResponse(
        "sms_logs.html",
        _ctx(request, logs=logs, sms_sender=get_sms_sender(), stats=stats),
    )
