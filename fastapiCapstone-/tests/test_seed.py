from app.db.seed import SEED_DEVICES, seed_devices
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository


def test_seed_devices_inserts_exact_dataset_and_is_idempotent(
	sqlite_session_factory,
) -> None:
	with sqlite_session_factory.begin() as session:
		seed_devices(session)

	with sqlite_session_factory.begin() as session:
		seed_devices(session)
		devices = SQLAlchemyDeviceRepository(session).list_devices()

	assert len(devices) == 15
	assert {
		(device.name, device.device_type, str(device.ip_address), device.status)
		for device in devices
	} == set(SEED_DEVICES)
	assert {device.device_id for device in devices} == {
		name for name, _, _, _ in SEED_DEVICES
	}
