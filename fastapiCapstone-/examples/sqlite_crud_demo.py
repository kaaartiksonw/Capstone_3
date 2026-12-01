from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.database import Base
from app.db.models import DeviceRow


def main() -> None:
    with TemporaryDirectory() as directory:
        database_path = Path(directory) / "crud_demo.db"
        engine = create_engine(
            f"sqlite:///{database_path}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(bind=engine)

        with Session(engine) as session:
            sample = DeviceRow(
                device_id="demo-device",
                name="Demo device",
                device_type="router",
                ip_address="192.0.2.10",
                status="online",
            )

            session.add(sample)
            session.commit()
            print("CREATE: added demo-device")

            found = session.scalar(
                select(DeviceRow).where(DeviceRow.device_id == "demo-device")
            )
            print(f"READ: found {found.device_id if found else 'nothing'}")

            found.status = "offline"
            session.commit()
            updated = session.scalar(
                select(DeviceRow).where(DeviceRow.device_id == "demo-device")
            )
            print(f"UPDATE: demo-device status is {updated.status}")

            session.delete(updated)
            session.commit()
            print("DELETE: removed demo-device with session.delete()")

            remaining = session.scalar(
                select(DeviceRow).where(DeviceRow.device_id == "demo-device")
            )
            print("CRUD complete: " + ("device remains" if remaining else "device not found"))

        engine.dispose()


if __name__ == "__main__":
    main()
