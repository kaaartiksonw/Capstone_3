import logging


_configured = False


def configure_logging() -> None:
    global _configured
    if _configured:
        return

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    for logger_name in ("netpulse", "netpulse.devices"):
        logging.getLogger(logger_name).setLevel(logging.INFO)

    _configured = True
