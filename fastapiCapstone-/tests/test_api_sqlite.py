from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.db.database import get_session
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


def test_create_read_update_summary_duplicate_missing_and_alert(api_client: TestClient) -> None:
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

    assert api_client.post(
        "/devices",
        json={
            "device_id": "router-01",
            "name": "Duplicate",
            "device_type": "router",
            "ip_address": "192.168.1.11",
            "status": "online",
        },
    ).status_code == 409
    assert api_client.get("/devices/missing").status_code == 404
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
