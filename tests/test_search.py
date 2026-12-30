"""Unit and integration tests for safe FTS5 search and deadline/date-range queries."""

from datetime import date

from sqlalchemy.orm import Session

from app.models.record import Record
from app.services.search import (
    build_fts_query,
    detect_deadline_intent,
    extract_keywords,
    parse_record_due_date,
    search_records_fts,
)

FIXED_TODAY = date(2026, 12, 29)  # Tuesday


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
    # "one" stems to "on" under Porter, so it must be excluded as a stopword.
    assert extract_keywords("What is FastAPI in one sentence?") == ["fastapi"]


def test_detect_deadline_intent_ranges_with_fixed_date() -> None:
    i_today = detect_deadline_intent("What is due today?", FIXED_TODAY)
    assert i_today.is_deadline_query is True
    assert (i_today.date_start, i_today.date_end) == (date(2026, 12, 29), date(2026, 12, 29))

    i_tomorrow = detect_deadline_intent("Anything due tomorrow?", FIXED_TODAY)
    assert (i_tomorrow.date_start, i_tomorrow.date_end) == (date(2026, 12, 30), date(2026, 12, 30))

    i_both = detect_deadline_intent("What is due today or tomorrow?", FIXED_TODAY)
    assert (i_both.date_start, i_both.date_end) == (date(2026, 12, 29), date(2026, 12, 30))

    # Tuesday 2026-12-29 -> Sunday 2027-01-03
    i_week = detect_deadline_intent("What is due this week?", FIXED_TODAY)
    assert (i_week.date_start, i_week.date_end) == (date(2026, 12, 29), date(2027, 1, 3))

    # Next Mon-Sun week -> 2027-01-04..2027-01-10
    i_next_week = detect_deadline_intent("Any deadlines next week?", FIXED_TODAY)
    assert (i_next_week.date_start, i_next_week.date_end) == (date(2027, 1, 4), date(2027, 1, 10))

    i_upcoming = detect_deadline_intent("Any upcoming deadlines or exams?", FIXED_TODAY)
    assert i_upcoming.is_deadline_query is True
    assert (i_upcoming.date_start, i_upcoming.date_end) == (FIXED_TODAY, None)

    i_plain = detect_deadline_intent("Where is the projector HDMI cable?", FIXED_TODAY)
    assert i_plain.is_deadline_query is False


def test_parse_record_due_date_handles_date_and_tz_datetime() -> None:
    assert parse_record_due_date("2026-12-30") == date(2026, 12, 30)
    assert parse_record_due_date("2026-12-30T15:00") == date(2026, 12, 30)
    # 2026-12-29 20:00 UTC is 2026-12-30 01:30 IST
    assert parse_record_due_date("2026-12-29T20:00:00+00:00") == date(2026, 12, 30)
    assert parse_record_due_date("bad-date") is None
    assert parse_record_due_date(None) is None


def test_fts5_search_stemming_ranking_and_sync(db_session: Session) -> None:
    r1 = Record(
        type="notice",
        title="DBMS Mid-Sem Exam",
        content="Room 302 on Friday at 10 AM.",
        due_date="2027-01-16",
        status="active",
    )
    r2 = Record(
        type="task",
        title="Book Auditorium",
        content="Confirm mic and projector for Tech Fest.",
        due_date="2027-01-20",
        status="pending",
    )
    db_session.add_all([r1, r2])
    db_session.commit()

    # Natural question with punctuation & plural stemming
    hits = search_records_fts(db_session, "Which room are the DBMS exams in?", today=FIXED_TODAY)
    assert [r.id for r in hits] == [r1.id]

    # Status/type query works through FTS5
    task_hits = search_records_fts(db_session, "What tasks are pending?", today=FIXED_TODAY)
    assert [r.id for r in task_hits] == [r2.id]

    # Adversarial punctuation and FTS5 operators never crash
    weird = search_records_fts(db_session, '"""(((DBMS)))*: AND OR NOT; --', today=FIXED_TODAY)
    assert [r.id for r in weird] == [r1.id]

    # Update syncs FTS5 index
    r1.title = "Networks Viva Schedule"
    r1.content = "Lab 4 at 2 PM."
    db_session.commit()
    assert search_records_fts(db_session, "DBMS", today=FIXED_TODAY) == []
    assert [r.id for r in search_records_fts(db_session, "Networks viva", today=FIXED_TODAY)] == [
        r1.id
    ]

    # Delete syncs FTS5 index
    db_session.delete(r1)
    db_session.commit()
    assert search_records_fts(db_session, "Networks viva", today=FIXED_TODAY) == []


def test_deadline_search_filters_ranges_status_and_orders_nearest_first(
    db_session: Session,
) -> None:
    past_pending = Record(
        type="task",
        title="Old past submission",
        content="Should never show as upcoming.",
        due_date="2026-12-20",
        status="pending",
    )
    due_today = Record(
        type="task",
        title="Confirm guest speaker",
        content="Call before 5 PM today.",
        due_date="2026-12-29",
        status="pending",
    )
    due_tomorrow = Record(
        type="task",
        title="Print attendance sheets",
        content="Need 60 copies for the week.",
        due_date="2026-12-30",
        status="in_progress",
    )
    due_tomorrow_done = Record(
        type="task",
        title="Already finished task",
        content="Completed early.",
        due_date="2026-12-30",
        status="done",
    )
    due_sunday = Record(
        type="notice",
        title="Lab manual check",
        content="Bring signed manuals.",
        due_date="2027-01-03",
        status="active",
    )
    due_next_week = Record(
        type="task",
        title="Submit Tech Fest budget",
        content="Send spreadsheet to Prof. Sharma.",
        due_date="2027-01-10",
        status="pending",
    )
    due_later_exam = Record(
        type="notice",
        title="DBMS Mid-Sem Exam",
        content="Seminar Hall 204 at 10 AM.",
        due_date="2027-01-15",
        status="active",
    )
    archived_item = Record(
        type="notice",
        title="Cancelled quiz",
        content="Exam archived.",
        due_date="2027-01-02",
        status="archived",
    )
    undated_exam_note = Record(
        type="note",
        title="Exam seating guideline",
        content="Carry college ID card.",
        due_date=None,
        status="active",
    )
    undated_weekly_note = Record(
        type="note",
        title="Weekly note",
        content="Generic recurring week note without due date.",
        due_date=None,
        status="active",
    )
    db_session.add_all(
        [
            past_pending,
            due_today,
            due_tomorrow,
            due_tomorrow_done,
            due_sunday,
            due_next_week,
            due_later_exam,
            archived_item,
            undated_exam_note,
            undated_weekly_note,
        ]
    )
    db_session.commit()

    # Upcoming combines due-dated unfinished (nearest first) + undated keyword matches,
    # excluding past, done, and archived records.
    upcoming = search_records_fts(
        db_session,
        "Any upcoming deadlines or exams?",
        limit=10,
        today=FIXED_TODAY,
    )
    assert [r.id for r in upcoming] == [
        due_today.id,
        due_tomorrow.id,
        due_sunday.id,
        due_next_week.id,
        due_later_exam.id,
        undated_exam_note.id,
    ]

    # Today excludes past, tomorrow, and finished items.
    today_hits = search_records_fts(db_session, "What is due today?", limit=10, today=FIXED_TODAY)
    assert [r.id for r in today_hits] == [due_today.id]

    # Tomorrow excludes today, done, and future items.
    tomorrow_hits = search_records_fts(
        db_session, "What is due tomorrow?", limit=10, today=FIXED_TODAY
    )
    assert [r.id for r in tomorrow_hits] == [due_tomorrow.id]

    # This week (Tue 2026-12-29 .. Sun 2027-01-03) excludes past, done, archived,
    # undated weekly notes, and next-week tasks.
    week_hits = search_records_fts(
        db_session, "What is due this week?", limit=10, today=FIXED_TODAY
    )
    assert [r.id for r in week_hits] == [due_today.id, due_tomorrow.id, due_sunday.id]

    # Next week (Mon 2027-01-04 .. Sun 2027-01-10)
    next_week_hits = search_records_fts(
        db_session, "Any deadlines next week?", limit=10, today=FIXED_TODAY
    )
    assert [r.id for r in next_week_hits] == [due_next_week.id]

    # Explicitly checking that nothing matches a date range returns empty list
    db_session.delete(due_today)
    db_session.delete(due_tomorrow)
    db_session.delete(due_sunday)
    db_session.commit()
    assert search_records_fts(db_session, "What is due this week?", today=FIXED_TODAY) == []
    assert search_records_fts(db_session, "What is due today?", today=FIXED_TODAY) == []
    assert search_records_fts(db_session, "What is due tomorrow?", today=FIXED_TODAY) == []
