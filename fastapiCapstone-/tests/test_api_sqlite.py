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
    with TestClient(app) as client:
        try:
            yield client
        finally:
            app.dependency_overrides.clear()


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
    assert duplicate.json() == {"detail": "Device 'router-01' already exists"}
    with caplog.at_level(logging.INFO):
        missing = api_client.get("/devices/missing")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Device 'missing' was not found"}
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


def test_registration_schema_defaults_and_validation(api_client: TestClient) -> None:
    payload = {
        "device_id": "server-01",
        "name": "  Build server  ",
        "device_type": "server",
        "ip_address": "192.168.1.20",
    }

    created = api_client.post("/devices", json=payload)

    assert created.status_code == 201
    assert created.json() == {
        **payload,
        "name": "Build server",
        "status": "online",
    }
    assert api_client.get("/devices/server-01").json() == created.json()

    invalid_payloads = [
        {**payload, "device_id": "blank-name", "name": "   "},
        {**payload, "device_id": "invalid-type", "device_type": "firewall"},
        {**payload, "device_id": "invalid-ip", "ip_address": "not-an-ip"},
        {**payload, "device_id": "ipv6", "ip_address": "2001:db8::1"},
    ]
    for invalid_payload in invalid_payloads:
        response = api_client.post("/devices", json=invalid_payload)
        assert response.status_code == 422
        assert response.json()["detail"]


def test_list_devices_search_filters_combination_order_and_pagination(
    api_client: TestClient,
) -> None:
    devices = [
        {
            "device_id": "switch-m",
            "name": "Core switch",
            "device_type": "switch",
            "ip_address": "10.0.0.1",
            "status": "online",
        },
        {
            "device_id": "server-a",
            "name": "Build server",
            "device_type": "server",
            "ip_address": "192.168.10.2",
            "status": "offline",
        },
        {
            "device_id": "router-z",
            "name": "West router",
            "device_type": "router",
            "ip_address": "192.168.10.1",
            "status": "online",
        },
    ]
    for device in devices:
        assert api_client.post("/devices", json=device).status_code == 201

    all_devices = api_client.get("/devices")
    assert all_devices.status_code == 200
    assert [device["device_id"] for device in all_devices.json()] == [
        "router-z",
        "server-a",
        "switch-m",
    ]
    assert api_client.get("/devices?search=BUILD").json()[0]["device_id"] == "server-a"
    assert api_client.get("/devices?search=ROUTER-Z").json()[0]["device_id"] == "router-z"
    assert api_client.get("/devices?search=10.0.0.1").json()[0]["device_id"] == "switch-m"
    assert [
        device["device_id"]
        for device in api_client.get("/devices?status=online").json()
    ] == ["router-z", "switch-m"]
    assert [
        device["device_id"]
        for device in api_client.get("/devices?status=offline").json()
    ] == ["server-a"]
    assert [
        device["device_id"]
        for device in api_client.get("/devices?device_type=router").json()
    ] == ["router-z"]

    combined = api_client.get(
        "/devices",
        params={"search": "router", "status": "online", "device_type": "router"},
        headers={"X-Request-ID": "filtered-devices-123"},
    )
    assert combined.status_code == 200
    assert combined.headers["X-Request-ID"] == "filtered-devices-123"
    assert [device["device_id"] for device in combined.json()] == ["router-z"]
    assert api_client.get("/devices?search=does-not-exist").json() == []
    assert api_client.get("/devices?status=unknown").status_code == 422
    assert api_client.get("/devices?device_type=firewall").status_code == 422

    page = api_client.get("/devices", params={"limit": 1, "offset": 1})
    assert page.status_code == 200
    assert [device["device_id"] for device in page.json()] == ["server-a"]
    assert api_client.get("/devices", params={"limit": 1, "offset": 99}).json() == []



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


def test_vite_cors_preflight_and_request_id_access(api_client: TestClient) -> None:
    origin = "http://localhost:5173"
    preflight = api_client.options(
        "/devices",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-request-id",
        },
    )

    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin
    assert "POST" in preflight.headers["access-control-allow-methods"]
    assert "x-request-id" in preflight.headers[
        "access-control-allow-headers"
    ].lower()

    response = api_client.get(
        "/health",
        headers={"Origin": origin, "X-Request-ID": "frontend-trace-123"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert response.headers["access-control-expose-headers"] == "X-Request-ID"
    assert response.headers["X-Request-ID"] == "frontend-trace-123"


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
