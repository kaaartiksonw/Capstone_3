# Device API

A small modular FastAPI service for registering and managing network devices. Routes handle HTTP requests, the service layer applies device rules, the repository persists data through SQLAlchemy, and the events module creates alerts when a device goes offline.

Device and alert data is persisted in `netpulse.db` in the project root. Restarting Uvicorn keeps registered devices and alerts.

On startup, the service adds the 15 sample devices from the seed dataset if their device IDs are not already present. Sample device IDs match their names; existing device records are left unchanged.

## Setup

From the project root, create and activate a virtual environment, then install the dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run

Start the development server from the project root:

```bash
python -m uvicorn app.main:app --reload
```

If `python` is not available on the shell PATH, run the same module with the active virtual-environment interpreter, for example:

```bash
.venv/bin/python -m uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for the interactive Swagger UI. The generated OpenAPI document is at [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json).

## ASGI and synchronous database work

Uvicorn is the ASGI server and FastAPI is the ASGI application. ASGI supports async endpoints, so the simulated probe can await its asynchronous timing behavior without blocking on an HTTP request. The older synchronous WSGI interface is the traditional model used by applications such as Flask or Django deployments that are configured for WSGI; it does not provide ASGI's native async endpoint path.

This small lab uses synchronous SQLAlchemy through SQLite. In an async route, synchronous database calls can briefly block the event loop. Prefer a `def` route when the handler performs a SQLAlchemy lookup; for an async route such as the simulated probe, this lab's trade-off is that the initial `service.get_device(...)` lookup is synchronous and kept small, while only the simulated probe delay uses `await`.

Run the standalone asynchronous probe timing demo from the project root (no database or API server required):

```bash
python -m examples.async_probe_demo
```

Run the standalone SQLite CRUD demo, which uses a temporary database and deletes only its sample device:

```bash
python -m examples.sqlite_crud_demo
```

## Endpoints

- `POST /devices` registers a device and returns `201`.
- `GET /devices` lists registered devices as a JSON array. Optional `search` matches device ID, name, or IP address (case-insensitive); `status` accepts `online` or `offline`; `device_type` accepts `router`, `switch`, or `server`. Filters can be combined, and optional `limit` (minimum 1) and `offset` (minimum 0) paginate the deterministically device-ID-sorted results. With no matches, the response is an empty array.
- `GET /devices/summary` returns device totals, status counts, and sorted unique device types.
- `GET /devices/{device_id}` retrieves a device.
- `PATCH /devices/{device_id}/status` updates a device to `online` or `offline`.
- `GET /alerts` lists offline alerts. An alert is created when an existing device changes from `online` to `offline`.
- `GET /health` returns `{"status":"ok"}`.

Device types are `router`, `switch`, or `server`; IP addresses must be IPv4. Status defaults to `online` when omitted during registration.

`POST /devices` requires `device_id`, a non-blank `name`, `device_type`, and `ip_address`. A duplicate `device_id` returns `409`; invalid or missing request fields return `422`.

Examples: `GET /devices?search=core`, `GET /devices?status=offline`, `GET /devices?device_type=router`, and `GET /devices?search=router&status=online&device_type=router&limit=10&offset=0`.

At startup, the service idempotently adds the 15 sample devices defined in `app/db/seed.py`. Each sample's device ID matches its device name; existing records with those IDs are preserved.

## Structured logging

Application events are rendered as JSON with stable fields such as `event`, `level`, `timestamp`, `request_id`, and `device_id`.

A typical request completion event resembles:

```json
{"event":"request_completed","level":"info","timestamp":"2026-12-01T07:10:52.165624Z","request_id":"lab-trace-401","method":"PATCH","path_template":"/devices/{device_id}/status","status_code":200,"duration_ms":3.842}
```

A device workflow event can use:

```json
{"event":"device_status_changed","level":"info","timestamp":"2026-12-01T07:10:52.165624Z","request_id":"lab-trace-401","device_id":"lab-router-401","status":"offline"}
```

`request_id` identifies one HTTP request across correlated events. `device_id` identifies a persisted NetPulse device and is separate from the request ID. Supply `X-Request-ID` for a trace you control; otherwise the middleware generates a safe 32-character ID and returns it in the response header.

Use INFO for successful workflow and request-completion events, WARNING for handled domain errors such as 404/409, and ERROR for unexpected exceptions. Exception logs include the exception type and stack location, but never raw credential-bearing strings or request payloads.

Structlog redacts exact top-level field names `password`, `token`, `api_key`, `authorization`, and `secret` case-insensitively, replacing their values with `***`. This is a last-resort safety net, not a substitute for safe logging: developers must not log request bodies, personal data, credentials, query strings, or nested sensitive structures.

## Tests

Run the service tests from the project root:

```bash
python -m pytest -q
```
