# Logistics Management System

A full-stack logistics platform built with **FastAPI**, **SQLAlchemy (SQLite)**, **HTML/CSS**, and **Africastalking SMS** for shipment notifications.

## Features

- **Dashboard** — shipment stats and recent activity
- **Shipments** — create, track, and update status (pending → delivered)
- **Customers & Drivers** — CRUD for contacts and fleet
- **Public tracking** — lookup by tracking number
- **SMS notifications** — Africastalking sends alerts when shipment status changes
- **REST API** — JSON endpoints under `/api`

## Quick Start

### 1. Install dependencies

```bash
cd "c:\Users\JUVE\Desktop\logistic managments sytem"
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure Africastalking (optional)

Copy `.env.example` to `.env` and add your credentials from [Africastalking](https://africastalking.com):

```
AT_USERNAME=sandbox
AT_API_KEY=your_sandbox_or_live_api_key
AT_SENDER_ID=LOGISTICS
```

Without an API key, SMS is **simulated** and logged locally (useful for development).

**Sender:** Set `AT_SENDER_ID` (brand/shortcode) or `AT_SENDER_PHONE` (registered Africastalking number) in `.env`.

**Receiver:** Each shipment stores `sender_phone` and `receiver_phone`. Status-update SMS is sent **to the receiver phone**.

### SMS engine

On **shipment creation**, `services/sms_engine.py` automatically sends two SMS via Africastalking:
- **Sender** — confirmation with tracking number and route
- **Receiver** — incoming shipment alert

On **status updates**, both parties are notified again (optional checkbox in UI).

All messages are logged under **SMS Logs**.

**Sandbox:** Register at Africastalking, use sandbox username/API key, and add test phone numbers in the dashboard.

### 3. Run the server

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Open **http://127.0.0.1:8000** in your browser.

Sample data (customers, drivers, one shipment) is seeded on first startup.

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/customers` | List customers |
| POST | `/api/customers` | Create customer |
| GET | `/api/drivers` | List drivers |
| POST | `/api/drivers` | Create driver |
| GET | `/api/shipments` | List shipments |
| POST | `/api/shipments` | Create shipment |
| PATCH | `/api/shipments/{id}/status` | Update status + optional SMS |
| GET | `/api/track/{tracking_number}` | Public tracking JSON |

Interactive docs: **http://127.0.0.1:8000/docs**

## Project Structure

```
├── main.py              # FastAPI app + web routes
├── config.py            # Settings from .env
├── database.py          # SQLAlchemy engine & session
├── models.py            # SQL tables
├── schemas.py           # Pydantic models
├── routers/api.py       # REST API
├── services/sms.py      # Africastalking integration
├── templates/           # HTML (Jinja2)
├── static/css/          # Stylesheets
└── seed.py              # Sample data
```

## Database

SQLite file `logistics.db` is created automatically. To reset, delete the file and restart the app.

For PostgreSQL/MySQL, set `DATABASE_URL` in `.env` (e.g. `postgresql://user:pass@localhost/logistics`).

## Deploy on Render

This project includes a [Render Blueprint](https://render.com/docs/infrastructure-as-code) (`render.yaml`) with a **Web Service** and **PostgreSQL** database.

### Option A — Blueprint (recommended)

1. Push the project to GitHub (do **not** commit `.env` or `*.db`).
2. In [Render Dashboard](https://dashboard.render.com/) → **New** → **Blueprint**.
3. Connect your repo — Render reads `render.yaml` and creates the web service + database.
4. Set these **secret** environment variables on the web service:
   - `AT_USERNAME`
   - `AT_API_KEY`
   - `AT_SENDER_ID`
   - `AT_SENDER_PHONE` (optional)
5. Deploy. Health check: `https://your-app.onrender.com/health`

### Option B — Manual web service

### If build fails on pydantic / Python 3.14

Render must use **Python 3.12**, not 3.14. Commit these files at the **repo root**:

- `runtime.txt` → `python-3.12.7`
- `.python-version` → `3.12.7`

In Render **Settings → Environment**, set `PYTHON_VERSION` = `3.12.7`. Clear any custom **Build Command** (leave blank so Render auto-runs `pip install -r requirements.txt`).

| Setting | Value |
|---------|--------|
| **Runtime** | Python 3 |
| **Build Command** | *(leave empty — auto)* |
| **Start Command** | `gunicorn main:app -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT --workers 2 --timeout 120` |
| **Root Directory** | *(leave empty unless app is in a subfolder)* |
| **Health Check Path** | `/health` |

Create a PostgreSQL instance on Render and link `DATABASE_URL` to the web service.

### Production environment variables

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | Auto-set by Render PostgreSQL |
| `DEBUG` | `false` in production |
| `SEED_DATA` | `true` for demo data on first deploy, then set `false` |
| `AT_USERNAME` | Africastalking username |
| `AT_API_KEY` | Africastalking API key |
| `AT_SENDER_ID` | SMS sender ID |
| `AT_SENDER_PHONE` | Optional registered sender phone |

### Local production test

```bash
gunicorn main:app -k uvicorn.workers.UvicornWorker --bind 127.0.0.1:8000
```
