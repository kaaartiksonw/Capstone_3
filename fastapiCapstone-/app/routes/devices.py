import structlog
from fastapi import APIRouter, Depends, Query, status

from app.dependencies import get_device_service
from app.models import (
	DeviceCreate,
	DeviceResponse,
	DeviceStatus,
	DeviceSummary,
	DeviceType,
	StatusUpdate,
)
from app.services.device_service import DeviceService
from app.services.probe import simulate_device_probe


router = APIRouter(prefix="/devices", tags=["devices"])
logger = structlog.get_logger("netpulse.devices")


@router.post(
	"",
	response_model=DeviceResponse,
	status_code=status.HTTP_201_CREATED,
	responses={409: {"description": "A device with this ID already exists"}},
)
def register_device(
	device: DeviceCreate,
	service: DeviceService = Depends(get_device_service, scope="function"),
) -> DeviceResponse:
	logger.info("device_registration_requested", device_id=device.device_id)
	return service.register(device)


@router.get("", response_model=list[DeviceResponse])
def list_devices(
	search: str | None = Query(default=None, description="Match device ID, name, or IP address"),
	status: DeviceStatus | None = Query(default=None),
	device_type: DeviceType | None = Query(default=None),
	limit: int | None = Query(default=None, ge=1),
	offset: int = Query(default=0, ge=0),
	service: DeviceService = Depends(get_device_service, scope="function"),
) -> list[DeviceResponse]:
	return service.list(
		search=search,
		status=status,
		device_type=device_type,
		limit=limit,
		offset=offset,
	)


@router.get("/summary", response_model=DeviceSummary)
def get_device_summary(
	service: DeviceService = Depends(get_device_service, scope="function"),
) -> DeviceSummary:
	return service.get_device_summary()


@router.get(
	"/{device_id}",
	response_model=DeviceResponse,
	responses={404: {"description": "Device not found"}},
)
def get_device(
	device_id: str,
	service: DeviceService = Depends(get_device_service, scope="function"),
) -> DeviceResponse:
	return service.get_device(device_id)


@router.get(
	"/{device_id}/probe",
	responses={404: {"description": "Device not found"}},
)
async def probe_device(
	device_id: str,
	service: DeviceService = Depends(get_device_service, scope="function"),
) -> dict[str, str | bool]:
	service.get_device(device_id)
	return await simulate_device_probe(device_id)


@router.patch(
	"/{device_id}/status",
	response_model=DeviceResponse,
	responses={404: {"description": "Device not found"}},
)
def update_device_status(
	device_id: str,
	status_update: StatusUpdate,
	service: DeviceService = Depends(get_device_service, scope="function"),
) -> DeviceResponse:
	return service.update_status(device_id, status_update)
