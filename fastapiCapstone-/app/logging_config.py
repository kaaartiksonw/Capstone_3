import logging
import sys
import traceback

import structlog


_configured = False
_SENSITIVE_FIELDS = {"password", "token", "api_key", "authorization", "secret"}


def redact_sensitive_fields(logger, method_name, event_dict):
    for key in list(event_dict):
        if isinstance(key, str) and key.lower() in _SENSITIVE_FIELDS:
            event_dict[key] = "***"
    return event_dict


def configure_logging() -> None:
    global _configured
    if _configured:
        return

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    for logger_name in ("netpulse", "netpulse.devices"):
        logging.getLogger(logger_name).setLevel(logging.INFO)

    def safe_exception_processor(logger, method_name, event_dict):
        exc_info = event_dict.pop("exc_info", None)
        if exc_info:
            if exc_info is True:
                exc_info = sys.exc_info()
            if exc_info and exc_info[2] is not None:
                frames = traceback.extract_tb(exc_info[2])
                event_dict["stack_trace"] = "\n".join(
                    f"{frame.filename}:{frame.lineno}:{frame.name}" for frame in frames
                )
        return event_dict

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            safe_exception_processor,
            redact_sensitive_fields,
            structlog.processors.JSONRenderer(),
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    _configured = True
