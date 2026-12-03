from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import re
import time
from uuid import uuid4

import structlog

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.db import models as _models
from app.db.database import Base, SessionLocal, engine
from app.db.seed import seed_devices
from app.logging_config import configure_logging
from app.routes.alerts import router as alerts_router
from app.routes.devices import router as devices_router
from app.routes.health import router as health_router
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
	configure_logging()
	Base.metadata.create_all(bind=engine)
	with SessionLocal.begin() as session:
		seed_devices(session)
	yield


app = FastAPI(title="Device API", lifespan=lifespan)
app.add_middleware(
	CORSMiddleware,
	allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
	allow_methods=["GET", "POST", "PATCH"],
	allow_headers=["Content-Type", "X-Request-ID"],
	expose_headers=["X-Request-ID"],
)
logger = structlog.get_logger("netpulse.requests")
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def _get_request_id(request: Request) -> str:
	supplied = request.headers.get("X-Request-ID")
	if supplied and _VALID_REQUEST_ID.fullmatch(supplied):
		return supplied
	return uuid4().hex


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
	request_id = _get_request_id(request)
	structlog.contextvars.bind_contextvars(request_id=request_id)
	started = time.perf_counter()
	status_code = 500
	try:
		response = await call_next(request)
		status_code = response.status_code
		response.headers["X-Request-ID"] = request_id
		return response
	except Exception as exc:
		logger.exception(
			"unexpected_exception",
			exception_type=type(exc).__name__,
		)
		raise
	finally:
		route = request.scope.get("route")
		path_template = getattr(route, "path", None) or request.url.path
		duration_ms = round((time.perf_counter() - started) * 1000, 3)
		logger.info(
			"request_completed",
			method=request.method,
			path_template=path_template,
			status_code=status_code,
			duration_ms=duration_ms,
		)
		structlog.contextvars.clear_contextvars()


@app.exception_handler(DeviceAlreadyExistsError)
async def device_already_exists_handler(
	request: Request, error: DeviceAlreadyExistsError
) -> JSONResponse:
	logger.warning(
		"domain_error",
		error_type="DeviceAlreadyExistsError",
		device_id=error.device_id,
	)
	return JSONResponse(status_code=409, content={"detail": str(error)})


@app.exception_handler(DeviceNotFoundError)
async def device_not_found_handler(
	request: Request, error: DeviceNotFoundError
) -> JSONResponse:
	logger.warning(
		"domain_error",
		error_type="DeviceNotFoundError",
		device_id=error.device_id,
	)
	return JSONResponse(status_code=404, content={"detail": str(error)})


app.include_router(devices_router)
app.include_router(alerts_router)
app.include_router(health_router)
