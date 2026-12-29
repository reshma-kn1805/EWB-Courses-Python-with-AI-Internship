"""Unit and integration tests for safe FTS5 keyword extraction and search."""

from sqlalchemy.orm import Session

from app.models.record import Record
from app.services.search import build_fts_query, extract_keywords, search_records_fts


def test_extract_keywords_handles_punctuation_and_operators() -> None:
    assert extract_keywords("When is the DBMS exam?!! (Room #302)") == [
        "dbms",
        "exam",
        "room",
        "302",
    ]
    assert extract_keywords("What... ???") == []
    assert extract_keywords("AND OR NOT NEAR") == []
    assert build_fts_query(["dbms", "exam"]) == '"dbms" OR "exam"'


def test_fts5_search_stemming_ranking_and_sync(db_session: Session) -> None:
    r1 = Record(
        type="notice",
        title="DBMS Mid-Sem Exam",
        content="Room 302 on Friday at 10 AM.",
        due_date="2026-01-16",
        status="active",
    )
    r2 = Record(
        type="task",
        title="Book Auditorium",
        content="Confirm mic and projector for Tech Fest.",
        due_date="2026-01-20",
        status="pending",
    )
    db_session.add_all([r1, r2])
    db_session.commit()

    # Natural question with punctuation & plural stemming
    hits = search_records_fts(db_session, "Which room are the DBMS exams in?")
    assert [r.id for r in hits] == [r1.id]

    # Status/type query works through FTS5
    task_hits = search_records_fts(db_session, "What tasks are pending?")
    assert [r.id for r in task_hits] == [r2.id]

    # Adversarial punctuation and FTS5 operators never crash
    weird = search_records_fts(db_session, '"""(((DBMS)))*: AND OR NOT; --')
    assert [r.id for r in weird] == [r1.id]

    # Update syncs FTS5 index
    r1.title = "Networks Viva Schedule"
    r1.content = "Lab 4 at 2 PM."
    db_session.commit()
    assert search_records_fts(db_session, "DBMS") == []
    assert [r.id for r in search_records_fts(db_session, "Networks viva")] == [r1.id]

    # Delete syncs FTS5 index
    db_session.delete(r1)
    db_session.commit()
    assert search_records_fts(db_session, "Networks viva") == []
