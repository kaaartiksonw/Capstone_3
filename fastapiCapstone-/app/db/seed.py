from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import DeviceRow


SEED_DEVICES = (
	("Cisco-Core-Router-01", "router", "192.168.60.11", "online"),
	("Branch-Router-02", "router", "192.168.60.12", "offline"),
	("Office-Router-03", "router", "192.168.60.13", "online"),
	("Edge-Router-04", "router", "192.168.60.14", "online"),
	("Lab-Router-05", "router", "192.168.60.15", "offline"),
	("Cisco-Edge-Switch-01", "switch", "10.20.60.21", "online"),
	("Floor-Switch-02", "switch", "10.20.60.22", "online"),
	("Branch-Switch-03", "switch", "10.20.60.23", "offline"),
	("Lab-Switch-04", "switch", "10.20.60.24", "online"),
	("Access-Switch-05", "switch", "10.20.60.25", "online"),
	("App-Server-01", "server", "172.16.60.31", "online"),
	("Database-Server-02", "server", "172.16.60.32", "online"),
	("Backup-Server-03", "server", "172.16.60.33", "offline"),
	("File-Server-04", "server", "172.16.60.34", "online"),
	("Monitoring-Server-05", "server", "172.16.60.35", "online"),
)


def seed_devices(session: Session) -> None:
	existing_ids = set(session.scalars(select(DeviceRow.device_id)).all())
	session.add_all(
		DeviceRow(
			device_id=name,
			name=name,
			device_type=device_type,
			ip_address=ip_address,
			status=status,
		)
		for name, device_type, ip_address, status in SEED_DEVICES
		if name not in existing_ids
	)
