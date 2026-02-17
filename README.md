# Invoice OCR AP MVP

## App Summary (Repo Evidence)

### What it is

A single-user AP invoice intake demo for uploading invoices, extracting structured fields, validating results, and exporting posting-ready payloads. It combines review actions with trace, audit, and export history.
IMPORTANT : Exporting is ready for a webhook but is currently wired to nothing.

### Who it's for

- Primary user: one operator handling AP invoice intake and pre-posting review.

### What it does

- Uploads invoice files (`PDF/PNG/JPG`), validates size/page limits, and de-duplicates by checksum.
- Runs async pipeline stages: `ingest -> preprocess -> extract -> normalize -> validate`.
- Supports extractor providers: `mock` and `Google Document AI`.
- Provides review UI with document preview, bounding boxes, and editable header/line fields.
- Revalidates documents, supports force `READY` with reason, and auto-fixes totals from line items.
- Imports purchase orders from CSV for PO reference/matching.
- Exports idempotent posting payloads and can send optional ERP webhooks.

### How it works (architecture)

Components/services:
- Frontend: React + Vite app with Inbox, Review, Trace, and Settings pages.
- API: FastAPI routers for documents, purchase-orders, settings, and health.
- Worker: RQ worker runs `process_document_task` in background.
- Data/services: Postgres, Redis queue, MinIO/local object storage, optional Google DocAI provider, and ERP webhook stub.

Data flow:
1. User uploads file in frontend -> API `POST /documents`.
2. API stores original file, creates document record, and enqueues Redis/RQ job.
3. Worker runs pipeline stages and persists extraction, validation, trace, revision, and audit data.
4. Reviewer edits/revalidates in UI; status moves `PROCESSING -> REVIEW -> READY -> EXPORTED`.
5. Export builds posting payload, saves export version, and optionally calls webhook endpoint.

### How to run (minimal getting started)

1. Copy env file: `cp .env.example .env`
2. Start stack: `docker compose up --build`
3. Open:
   - Frontend: `http://localhost:5174`
   - API docs: `http://localhost:8000/docs`

Single-user AP invoice intake demo:
- upload invoice files (`PDF/PNG/JPG`)
- extract structured data (`header + lines`) via provider abstraction (`mock` or `Google DocAI`)
- validate totals, confidence, and PO matching
- edit and revalidate
- export posting-ready JSON + optional ERP webhook
- inspect trace and audit history

## Architecture

- `backend/`: FastAPI API + RQ worker
- `frontend/`: React (Vite) app with `Inbox`, `Review`, `Trace`, `Settings`
- `erp_stub/`: fake ERP webhook endpoint
- `docker-compose.yml`: local full stack (`Postgres`, `Redis`, `MinIO`, `API`, `Worker`, `Frontend`, `ERP Stub`)

## Core Workflow

1. `POST /documents` uploads file and enqueues processing.
2. Worker pipeline stages: `ingest -> preprocess -> extract -> normalize -> validate`.
3. Document moves through statuses: `PROCESSING -> REVIEW/READY -> EXPORTED`.
4. User edits (`PATCH /documents/{id}`), revalidates (`POST /validate`), optionally auto-fixes totals.
5. Export (`POST /export`) produces posting payload and optional webhook call.

## Quick Start (Docker)

```bash
cp .env.example .env
# optional: set EXTRACTOR_PROVIDER=google_docai and Google vars in .env

docker compose up --build
```

Open:
- Frontend: `http://localhost:5174`
- API docs: `http://localhost:8000/docs`
- ERP stub: `http://localhost:8010/webhook/posts`
- MinIO console: `http://localhost:9001` (`minioadmin` / `minioadmin`)

## Local Dev (without Docker)

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Worker:

```bash
cd backend
source .venv/bin/activate
python worker.py
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

## Settings and Traceability

Runtime settings (`GET/PATCH /settings`):
- `trace_enabled`
- `trace_level`
- `raw_artifacts_enabled`
- `low_conf_threshold`
- `fuzzy_match_threshold`

Trace events are stored per stage with duration, status, metadata, and optional artifact key.

## PO Seed and Import

- Seed CSV loaded at startup: `data/seed_po/purchase_orders_seed.csv`
- Runtime import endpoint: `POST /purchase-orders/import` (CSV)

## Persistent Demo Example

- Startup also seeds one fixed demo document snapshot from `data/seed_demo/`.
- This includes extraction result, validation findings, traces, audits, and export history.
- If DB is empty (or that document is missing), it is recreated automatically on API startup.
- Source file is stored under `data/seed_demo/what-is-OCR-for-AP.png`.

CSV columns:
`po_number,supplier_name,supplier_vat_id,currency,total_amount,line_no,item_code,description,quantity,uom,unit_price,line_amount`

## Tests

Backend tests:

```bash
cd backend
pytest
```

Quality gates (golden set comparison):

```bash
python backend/scripts/run_quality_gate.py
```

Playwright skeleton:

```bash
cd tests_e2e
npm install
npx playwright install
npm test
```

## Google DocAI Mode

Set:
- `EXTRACTOR_PROVIDER=google_docai`
- `GOOGLE_PROJECT_ID`
- `GOOGLE_LOCATION` (default `eu`)
- `GOOGLE_PROCESSOR_ID`

### Credentials options

1. Service account key file (if allowed by org policy):
   - place key at `secrets/gcp-sa.json`
   - set `GOOGLE_APPLICATION_CREDENTIALS=/run/secrets/gcp-sa.json`

2. No key (recommended when SA keys are blocked):
   - install gcloud CLI on host
   - run:
     ```bash
     gcloud auth application-default login
     ```
   - keep `GOOGLE_APPLICATION_CREDENTIALS` empty
   - Docker mounts `${HOME}/.config/gcloud` into API/worker so ADC is discovered automatically.
