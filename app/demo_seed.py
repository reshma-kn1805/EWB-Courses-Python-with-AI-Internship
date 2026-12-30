"""Idempotent fictional dataset seeder for the isolated read-only demo database."""

import logging
import os
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import create_db_engine, init_db
from app.models.record import Record, utc_now
from app.services.search import get_today_ist

logger = logging.getLogger(__name__)


def _build_fictional_records() -> list[dict[str, str | None]]:
    """Return clearly fictional sample campus records anchored near today (IST)."""
    today = get_today_ist()
    return [
        {
            "type": "notice",
            "title": "DBMS Mid-Sem Exam (Sample)",
            "content": (
                "Fictional demo notice: The DBMS mid-semester exam is scheduled in "
                "Seminar Hall 204 at 10:00 AM. Carry college ID cards and calculators."
            ),
            "due_date": (today + timedelta(days=16)).isoformat(),
            "status": "active",
        },
        {
            "type": "task",
            "title": "Confirm Auditorium Sound Check (Sample)",
            "content": (
                "Fictional demo task: Meet the AV coordinator at 3:00 PM to test "
                "microphones and projector HDMI cables before the seminar."
            ),
            "due_date": (today + timedelta(days=1)).isoformat(),
            "status": "pending",
        },
        {
            "type": "task",
            "title": "Submit Tech Fest Stage Budget (Sample)",
            "content": (
                "Fictional demo task: Send the final lighting, mic, and banner cost "
                "sheet to the faculty advisor before 4:00 PM."
            ),
            "due_date": (today + timedelta(days=10)).isoformat(),
            "status": "pending",
        },
        {
            "type": "note",
            "title": "Freshers Welcome Venue Notes (Sample)",
            "content": (
                "Fictional demo note: Auditorium seats 250 students. Registration "
                "desk opens near Gate B at 9:30 AM. Drinking water station is beside Room 105."
            ),
            "due_date": None,
            "status": "active",
        },
        {
            "type": "task",
            "title": "Share Volunteer Duty Roster (Sample)",
            "content": (
                "Fictional demo task (completed): Final list of 18 event volunteers "
                "has already been shared with the organising committee."
            ),
            "due_date": today.isoformat(),
            "status": "done",
        },
    ]


def _guard_against_real_db(database_url: str) -> None:
    """Refuse to run the demo seeder against the private crdesk.db database."""
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return
    raw_path = database_url[len(prefix) :]
    if raw_path == ":memory:":
        return
    filename = Path(raw_path).name.lower()
    if filename == "crdesk.db":
        raise RuntimeError(
            "Refusing to seed crdesk.db in demo mode! Use a separate database file "
            "(for example: sqlite:///./demo_crdesk.db)."
        )


def seed_demo_database(database_url: str | None = None) -> int:
    """Create schema and insert fictional sample records only if the table is empty."""
    target_url = database_url or os.environ.get("DATABASE_URL") or get_settings().database_url
    _guard_against_real_db(target_url)

    demo_engine = create_db_engine(target_url)
    try:
        init_db(demo_engine)
        with Session(demo_engine) as session:
            existing_count = session.scalar(select(func.count(Record.id))) or 0
            if existing_count > 0:
                logger.info("Demo DB already contains %d records; skipping seed.", existing_count)
                return 0
            now = utc_now()
            for item in _build_fictional_records():
                session.add(
                    Record(
                        type=item["type"] or "note",
                        title=item["title"] or "",
                        content=item["content"] or "",
                        due_date=item["due_date"],
                        status=item["status"] or "active",
                        created_at=now,
                        updated_at=now,
                    )
                )
            session.commit()
            seeded = len(_build_fictional_records())
            logger.info("Seeded %d fictional demo records into %s", seeded, target_url)
            return seeded
    finally:
        demo_engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    count = seed_demo_database()
    print(f"demo_seed_inserted={count}")
