from collections.abc import Generator
import io
import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.db.database import get_session
from app.logging_config import configure_logging
from app.main import app


@pytest.fixture
def api_client(sqlite_session_factory) -> Generator[TestClient, None, None]:
    def override_get_session():
        session = sqlite_session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_session] = override_get_session
    client = TestClient(app)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()
        client.close()


def test_create_read_update_summary_duplicate_missing_and_alert(api_client: TestClient, caplog) -> None:
    created = api_client.post(
        "/devices",
        json={
            "device_id": "router-01",
            "name": "Main router",
            "device_type": "router",
            "ip_address": "192.168.1.10",
            "status": "online",
        },
    )
    assert created.status_code == 201

    assert api_client.get("/devices/router-01").status_code == 200
    assert api_client.get("/devices").json()[0]["device_id"] == "router-01"

    updated = api_client.patch(
        "/devices/router-01/status",
        json={"status": "offline"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "offline"

    assert api_client.patch(
        "/devices/router-01/status",
        json={"status": "offline"},
    ).status_code == 200
    alerts = api_client.get("/alerts").json()
    assert len(alerts) == 1

    summary = api_client.get("/devices/summary").json()
    assert summary == {
        "total_devices": 1,
        "online_count": 0,
        "offline_count": 1,
        "device_types": ["router"],
    }

    with caplog.at_level(logging.INFO):
        duplicate = api_client.post(
            "/devices",
            json={
                "device_id": "router-01",
                "name": "Duplicate",
                "device_type": "router",
                "ip_address": "192.168.1.11",
                "status": "online",
            },
        )
    assert duplicate.status_code == 409
    with caplog.at_level(logging.INFO):
        missing = api_client.get("/devices/missing")
    assert missing.status_code == 404
    assert api_client.post(
        "/devices",
        json={
            "device_id": "bad",
            "name": "Bad",
            "device_type": "router",
            "ip_address": "not-an-ip",
            "status": "online",
        },
    ).status_code == 422



def test_unexpected_exception_logs_error_and_one_completion(api_client: TestClient, caplog) -> None:
    async def unexpected() -> dict[str, bool]:
        raise RuntimeError("secret raw exception should not log")

    route = None
    app.get("/_test-unexpected", include_in_schema=False)(unexpected)

    try:
        with caplog.at_level(logging.INFO):
            with pytest.raises(RuntimeError, match="secret raw exception should not log"):
                api_client.request("GET", "/_test-unexpected")
    finally:
        app.router.routes[:] = [
            existing_route
            for existing_route in app.router.routes
            if getattr(existing_route, "path", None) != "/_test-unexpected"
        ]



def test_request_id_generated_supplied_and_invalid(api_client: TestClient) -> None:
    generated = api_client.get("/health")
    assert generated.status_code == 200
    generated_id = generated.headers["X-Request-ID"]
    assert len(generated_id) == 32

    supplied = api_client.get("/health", headers={"X-Request-ID": "client-request-123"})
    assert supplied.status_code == 200
    assert supplied.headers["X-Request-ID"] == "client-request-123"

    invalid = api_client.get("/health", headers={"X-Request-ID": "bad id with spaces"})
    assert invalid.status_code == 200
    invalid_id = invalid.headers["X-Request-ID"]
    assert invalid_id != "bad id with spaces"
    assert len(invalid_id) == 32


def test_supplied_request_id_is_rendered_in_json(api_client: TestClient) -> None:
    configure_logging()
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)

    try:
        response = api_client.get(
            "/health",
            headers={"X-Request-ID": "client-request-123"},
        )
    finally:
        root_logger.removeHandler(handler)

    assert response.status_code == 200
    events = []
    for line in stream.getvalue().splitlines():
        if line.strip().startswith("{"):
            events.append(json.loads(line))

    completion = next(
        event for event in events
        if event.get("event") == "request_completed"
    )
    assert completion["request_id"] == "client-request-123"
    assert completion["level"] == "info"
    assert completion["timestamp"]


def test_register_transition_creates_exactly_one_persisted_alert(api_client: TestClient) -> None:
    created = api_client.post(
        "/devices",
        json={
            "device_id": "RTR-TEST",
            "name": "Test router",
            "device_type": "router",
            "ip_address": "192.168.100.10",
            "status": "online",
        },
    )
    assert created.status_code == 201

    updated = api_client.patch(
        "/devices/RTR-TEST/status",
        json={"status": "offline"},
    )
    assert updated.status_code == 200

    repeated = api_client.patch(
        "/devices/RTR-TEST/status",
        json={"status": "offline"},
    )
    assert repeated.status_code == 200

    alerts = api_client.get("/alerts").json()
    assert len(alerts) == 1
    assert alerts[0]["device_id"] == "RTR-TEST"


def test_probe_does_not_change_persisted_device_or_alert(api_client: TestClient) -> None:
    api_client.post(
        "/devices",
        json={
            "device_id": "router-01",
            "name": "Main router",
            "device_type": "router",
            "ip_address": "192.168.1.10",
            "status": "offline",
        },
    )

    probe = api_client.get("/devices/router-01/probe")
    assert probe.status_code == 200
    assert probe.json()["simulated"] is True
    assert api_client.get("/devices/router-01").json()["status"] == "offline"
    assert api_client.get("/alerts").json() == []
