import io
import json
import logging

import structlog

from app.logging_config import configure_logging


def test_sensitive_fields_are_redacted_in_json_output() -> None:
    configure_logging()

    stream = io.StringIO()
    handler = logging.StreamHandler(stream)

    logger = logging.getLogger("netpulse.redaction-test")
    previous_level = logger.level
    previous_propagate = logger.propagate
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(handler)

    try:
        structured_logger = structlog.get_logger("netpulse.redaction-test")
        structured_logger.info(
            "redaction_demo",
            token="DEMO-DO-NOT-USE",
            device_id="RTRTEST",
            safe_field="preserved",
        )
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)
        logger.propagate = previous_propagate

    event = json.loads(stream.getvalue().strip())
    assert event["token"] == "***"
    assert event["device_id"] == "RTRTEST"
    assert event["safe_field"] == "preserved"
    assert "DEMO-DO-NOT-USE" not in stream.getvalue()


def test_sensitive_field_matching_is_case_insensitive() -> None:
    configure_logging()

    from app.logging_config import redact_sensitive_fields

    event = {
        "Password": "fake-password",
        "API_KEY": "fake-api-key",
        "Authorization": "fake-auth",
        "Secret": "fake-secret",
        "device_id": "RTRTEST",
    }

    redacted = redact_sensitive_fields(None, None, event)

    assert redacted["Password"] == "***"
    assert redacted["API_KEY"] == "***"
    assert redacted["Authorization"] == "***"
    assert redacted["Secret"] == "***"
    assert redacted["device_id"] == "RTRTEST"
