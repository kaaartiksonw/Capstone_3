import json
import logging

import pytest

from app.db.database import get_session
from app.logging_config import configure_logging
from app.models import DeviceCreate
from app.routes.devices import register_device
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def service_and_repository(sqlite_session):
    configure_logging()
    repository = SQLAlchemyDeviceRepository(sqlite_session)
    return DeviceService(repository), repository, sqlite_session


def make_device(device_id: str = "router-01", status: str = "online") -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name="Main router",
        device_type="router",
        ip_address="192.168.1.10",
        status=status,
    )


def test_registration(service_and_repository) -> None:
    service, _, session = service_and_repository

    device = service.register(make_device())
    session.commit()

    assert device.device_id == "router-01"
    assert device.status == "online"
    assert service.get("router-01") == device
    assert service.list() == [device]


def test_registration_logs_safe_device_events(service_and_repository, caplog) -> None:
    service, _, session = service_and_repository

    with caplog.at_level(logging.INFO, logger="netpulse.devices"):
        register_device(make_device(), service)

    session.commit()
    events = [json.loads(record.getMessage()) for record in caplog.records]
    names = [event["event"] for event in events]
    assert names.count("device_registration_requested") == 1
    assert names.count("device_registered") == 1
    for event in events:
        assert event["device_id"] == "router-01"
        assert event["level"] == "info"
        assert event["timestamp"]


def test_unknown_device_logs_warning(service_and_repository, caplog) -> None:
    service, _, _ = service_and_repository

    with caplog.at_level(logging.WARNING, logger="netpulse.devices"):
        with pytest.raises(DeviceNotFoundError):
            service.get("missing-device")

    event = json.loads(caplog.records[-1].getMessage())
    assert event["event"] == "device_not_found"
    assert event["level"] == "warning"
    assert event["device_id"] == "missing-device"
    assert event["timestamp"]


def test_empty_device_summary(service_and_repository) -> None:
    service, _, _ = service_and_repository

    summary = service.get_device_summary()

    assert summary.total_devices == 0
    assert summary.online_count == 0
    assert summary.offline_count == 0
    assert summary.device_types == []


def test_device_summary_counts_statuses_and_sorts_unique_device_types(service_and_repository) -> None:
    service, _, session = service_and_repository
    service.register(make_device("router-01", "online"))
    service.register(
        DeviceCreate(
            device_id="switch-01",
            name="Core switch",
            device_type="switch",
            ip_address="192.168.1.11",
            status="offline",
        )
    )
    service.register(
        DeviceCreate(
            device_id="router-02",
            name="Backup router",
            device_type="router",
            ip_address="192.168.1.12",
            status="offline",
        )
    )
    session.commit()

    summary = service.get_device_summary()

    assert summary.total_devices == 3
    assert summary.online_count == 1
    assert summary.offline_count == 2
    assert summary.device_types == ["router", "switch"]


def test_duplicate_registration_raises_device_already_exists(service_and_repository) -> None:
    service, _, session = service_and_repository
    service.register(make_device())
    session.commit()

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(make_device())


def test_get_missing_device_raises_device_not_found(service_and_repository) -> None:
    service, _, _ = service_and_repository

    with pytest.raises(DeviceNotFoundError):
        service.get("missing-device")


def test_updating_missing_device_raises_device_not_found(service_and_repository) -> None:
    service, _, _ = service_and_repository

    with pytest.raises(DeviceNotFoundError):
        service.update_status("missing-device", "offline")


def test_initial_offline_registration_does_not_create_alert(service_and_repository) -> None:
    service, repository, session = service_and_repository

    service.register(make_device(status="offline"))
    session.commit()

    assert repository.list_alerts() == []


def test_online_to_offline_creates_one_alert(service_and_repository, caplog) -> None:
    service, repository, session = service_and_repository
    service.register(make_device())
    session.commit()

    with caplog.at_level(logging.INFO, logger="netpulse.devices"):
        updated_device = service.update_status("router-01", "offline")
    session.commit()

    events = [json.loads(record.getMessage()) for record in caplog.records]
    names = [event["event"] for event in events]
    assert names.count("device_status_changed") == 1
    assert names.count("offline_alert_created") == 1

    alerts = repository.list_alerts()
    assert updated_device.status == "offline"
    assert len(alerts) == 1
    assert alerts[0].device_id == "router-01"
    assert "went offline" in alerts[0].message
    assert alerts[0].timestamp.utcoffset().total_seconds() == 0


def test_repeated_offline_update_does_not_create_another_alert(service_and_repository) -> None:
    service, repository, session = service_and_repository
    service.register(make_device())
    session.commit()
    service.update_status("router-01", "offline")
    session.commit()

    service.update_status("router-01", "offline")
    session.commit()

    assert len(repository.list_alerts()) == 1


def test_persistence_across_separate_sessions(sqlite_session_factory) -> None:
    first_session = sqlite_session_factory()
    first_service = DeviceService(SQLAlchemyDeviceRepository(first_session))
    first_service.register(make_device())
    first_session.commit()
    first_session.close()

    second_session = sqlite_session_factory()
    second_service = DeviceService(SQLAlchemyDeviceRepository(second_session))

    assert second_service.get("router-01").status == "online"
    second_session.close()


def test_get_session_rolls_back_on_exception(monkeypatch, sqlite_session_factory) -> None:
    monkeypatch.setattr("app.db.database.SessionLocal", sqlite_session_factory)

    dependency = get_session()
    session = next(dependency)
    repository = SQLAlchemyDeviceRepository(session)
    repository.add_device(make_device())

    with pytest.raises(RuntimeError, match="request failed"):
        dependency.throw(RuntimeError("request failed"))

    verification_session = sqlite_session_factory()
    assert SQLAlchemyDeviceRepository(verification_session).get_device("router-01") is None
    verification_session.close()


def test_status_and_alert_roll_back_atomically(sqlite_session_factory) -> None:
    setup_session = sqlite_session_factory()
    setup_service = DeviceService(SQLAlchemyDeviceRepository(setup_session))
    setup_service.register(make_device())
    setup_session.commit()

    request_session = sqlite_session_factory()
    request_service = DeviceService(SQLAlchemyDeviceRepository(request_session))
    request_service.update_status("router-01", "offline")
    request_session.rollback()

    verification_session = sqlite_session_factory()
    verification_service = DeviceService(SQLAlchemyDeviceRepository(verification_session))
    assert verification_service.get_device("router-01").status == "online"
    assert SQLAlchemyDeviceRepository(verification_session).list_alerts() == []

    setup_session.close()
    request_session.close()
    verification_session.close()
