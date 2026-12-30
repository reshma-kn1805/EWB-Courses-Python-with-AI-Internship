"""Safe SQLite FTS5 keyword search combined with deadline/due-date awareness."""

import logging
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models.record import Record

logger = logging.getLogger(__name__)

APP_TIMEZONE = ZoneInfo("Asia/Kolkata")
FINISHED_STATUSES: frozenset[str] = frozenset({"done", "archived"})

# Common natural-language question words and FTS5 operators removed before querying.
STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "about", "all", "am", "an", "and", "any", "are", "as", "at",
        "be", "been", "being", "but", "by", "can", "could", "did", "do",
        "does", "for", "from", "get", "give", "had", "has", "have", "he",
        "her", "here", "him", "his", "how", "i", "if", "in", "into", "is",
        "it", "its", "know", "list", "may", "me", "might", "must", "my",
        "brief", "briefly", "define", "explain", "near", "need", "no",
        "not", "of", "on", "one", "or", "our", "please", "sentence", "sentences",
        "said", "say", "shall", "she", "should", "show", "so", "some",
        "tell", "than", "that", "the", "their", "them", "then", "there",
        "these", "they", "this", "those", "to", "us", "want", "was", "we",
        "were", "what", "when", "where", "which", "who", "whom", "whose",
        "why", "will", "with", "would", "you", "your",
    }
)

# Meta-words describing schedules/timeframes rather than record topic keywords.
DEADLINE_NOISE_WORDS: frozenset[str] = frozenset(
    {
        "date", "dates", "day", "days", "deadline", "deadlines", "due",
        "next", "scheduled", "today", "tomorrow", "upcoming", "week",
    }
)

TODAY_RE = re.compile(r"\btoday\b")
TOMORROW_RE = re.compile(r"\btomorrow\b")
THIS_WEEK_RE = re.compile(r"\bthis\s+week\b")
NEXT_WEEK_RE = re.compile(r"\bnext\s+week\b")
GENERAL_DEADLINE_RE = re.compile(r"\b(deadlines?|due|due\s+dates?|upcoming)\b")

TOKEN_RE = re.compile(r"[a-zA-Z0-9]+")
MAX_KEYWORDS = 12

NO_MATCH_ANSWER = (
    "I couldn't find any matching notices, tasks, or notes in CR Desk for that question. "
    "I won't guess without a stored record — try rephrasing with keywords from a record "
    "or add the information to CR Desk first."
)


@dataclass(frozen=True)
class DeadlineIntent:
    """Detected deadline intent and optional inclusive due-date bounds."""

    is_deadline_query: bool
    date_start: date | None = None
    date_end: date | None = None
    label: str = "none"


def get_today_ist() -> date:
    """Return today's calendar date in Asia/Kolkata."""
    return datetime.now(APP_TIMEZONE).date()


def parse_record_due_date(due_date_value: str | None) -> date | None:
    """Parse an ISO date or datetime string into an Asia/Kolkata calendar date."""
    if not due_date_value:
        return None
    cleaned = due_date_value.strip()
    if not cleaned:
        return None
    try:
        if "T" in cleaned or " " in cleaned:
            dt = datetime.fromisoformat(cleaned)
            if dt.tzinfo is not None:
                return dt.astimezone(APP_TIMEZONE).date()
            return dt.date()
        return date.fromisoformat(cleaned)
    except ValueError:
        return None


def detect_deadline_intent(question: str, today: date) -> DeadlineIntent:
    """Detect whether a question asks about deadlines/dates and compute the range.

    Calendar weeks run Monday through Sunday. Past dates are excluded from
    upcoming, today, tomorrow, this-week, and next-week ranges.
    """
    q = question.lower()
    has_today = bool(TODAY_RE.search(q))
    has_tomorrow = bool(TOMORROW_RE.search(q))
    has_this_week = bool(THIS_WEEK_RE.search(q))
    has_next_week = bool(NEXT_WEEK_RE.search(q))
    has_general = bool(GENERAL_DEADLINE_RE.search(q))

    if has_today and has_tomorrow:
        return DeadlineIntent(
            is_deadline_query=True,
            date_start=today,
            date_end=today + timedelta(days=1),
            label="today_or_tomorrow",
        )
    if has_today:
        return DeadlineIntent(
            is_deadline_query=True,
            date_start=today,
            date_end=today,
            label="today",
        )
    if has_tomorrow:
        tomorrow = today + timedelta(days=1)
        return DeadlineIntent(
            is_deadline_query=True,
            date_start=tomorrow,
            date_end=tomorrow,
            label="tomorrow",
        )
    if has_this_week:
        # Remainder of current Mon-Sun week, excluding past dates.
        week_end = today + timedelta(days=6 - today.weekday())
        return DeadlineIntent(
            is_deadline_query=True,
            date_start=today,
            date_end=week_end,
            label="this_week",
        )
    if has_next_week:
        next_monday = today + timedelta(days=7 - today.weekday())
        next_sunday = next_monday + timedelta(days=6)
        return DeadlineIntent(
            is_deadline_query=True,
            date_start=next_monday,
            date_end=next_sunday,
            label="next_week",
        )
    if has_general:
        return DeadlineIntent(
            is_deadline_query=True,
            date_start=today,
            date_end=None,
            label="upcoming",
        )
    return DeadlineIntent(is_deadline_query=False)


def _date_in_range(
    value: date | None,
    date_start: date | None,
    date_end: date | None,
) -> bool:
    if value is None:
        return False
    if date_start is not None and value < date_start:
        return False
    if date_end is not None and value > date_end:
        return False
    return True


def extract_keywords(
    question: str,
    max_keywords: int = MAX_KEYWORDS,
    extra_stopwords: frozenset[str] = frozenset(),
) -> list[str]:
    """Turn a natural-language question (with any punctuation) into safe keywords."""
    raw_tokens = TOKEN_RE.findall(question.lower())
    blocked = STOPWORDS | extra_stopwords
    keywords: list[str] = []
    seen: set[str] = set()
    for token in raw_tokens:
        if token in blocked or token in seen:
            continue
        if len(token) < 2 and not token.isdigit():
            continue
        seen.add(token)
        keywords.append(token)
        if len(keywords) >= max_keywords:
            break
    return keywords


def build_fts_query(keywords: list[str]) -> str:
    """Build a safe FTS5 OR query by double-quoting every alphanumeric keyword."""
    escaped = [f'"{word.replace(chr(34), "")}"' for word in keywords if word]
    return " OR ".join(escaped)


def _run_fts_query(db: Session, keywords: list[str], limit: int) -> list[Record]:
    """Execute a safe parameterized SQLite FTS5 query preserving BM25 order."""
    if not keywords:
        return []
    fts_query = build_fts_query(keywords)
    if not fts_query:
        return []

    sql = text(
        """
        SELECT r.id
        FROM records_fts
        JOIN records AS r ON r.id = records_fts.rowid
        WHERE records_fts MATCH :fts_query
        ORDER BY bm25(records_fts), r.id DESC
        LIMIT :limit
        """
    )
    try:
        rows = db.execute(sql, {"fts_query": fts_query, "limit": limit}).fetchall()
    except OperationalError as exc:
        logger.warning("FTS5 search failed safely for query=%r: %s", fts_query, exc)
        return []

    record_ids = [int(row[0]) for row in rows]
    if not record_ids:
        return []

    records_by_id = {
        rec.id: rec
        for rec in db.scalars(select(Record).where(Record.id.in_(record_ids))).all()
    }
    return [records_by_id[rid] for rid in record_ids if rid in records_by_id]


def _select_due_records(db: Session, intent: DeadlineIntent) -> list[Record]:
    """Return unfinished records whose due_date falls inside intent bounds, nearest first."""
    candidates = list(
        db.scalars(
            select(Record).where(
                Record.due_date.is_not(None),
                Record.status.not_in(FINISHED_STATUSES),
            )
        ).all()
    )
    matched_with_dates: list[tuple[date, int, Record]] = []
    for rec in candidates:
        parsed = parse_record_due_date(rec.due_date)
        if _date_in_range(parsed, intent.date_start, intent.date_end):
            assert parsed is not None
            matched_with_dates.append((parsed, rec.id, rec))
    matched_with_dates.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in matched_with_dates]


def search_records_fts(
    db: Session,
    question: str,
    limit: int = 5,
    today: date | None = None,
) -> list[Record]:
    """Search records via FTS5, adding due-date selection for deadline/date questions."""
    current_date = today or get_today_ist()
    intent = detect_deadline_intent(question, current_date)

    if not intent.is_deadline_query:
        keywords = extract_keywords(question)
        if not keywords:
            logger.info("No searchable keywords extracted from question.")
            return []
        ordered = _run_fts_query(db, keywords, limit=limit)
        if not ordered:
            logger.info("FTS5 returned 0 matches for keywords=%s", keywords)
        else:
            logger.info("FTS5 matched record_ids=%s for keywords=%s", [r.id for r in ordered], keywords)
        return ordered

    due_matches = _select_due_records(db, intent)
    topic_keywords = extract_keywords(question, extra_stopwords=DEADLINE_NOISE_WORDS)
    keyword_matches = _run_fts_query(db, topic_keywords, limit=limit * 2)

    combined: list[Record] = []
    seen_ids: set[int] = set()

    for rec in due_matches:
        if rec.id not in seen_ids:
            combined.append(rec)
            seen_ids.add(rec.id)

    for rec in keyword_matches:
        if rec.id in seen_ids or rec.status in FINISHED_STATUSES:
            continue
        parsed_due = parse_record_due_date(rec.due_date)
        if intent.date_end is not None:
            # For explicit ranges (today, tomorrow, this week, next week),
            # only include keyword matches whose due_date falls inside that range.
            if not _date_in_range(parsed_due, intent.date_start, intent.date_end):
                continue
        else:
            # For general upcoming/deadline queries, allow undated matches
            # but never include records whose due_date is already in the past.
            if parsed_due is not None and intent.date_start is not None and parsed_due < intent.date_start:
                continue
        combined.append(rec)
        seen_ids.add(rec.id)

    result = combined[:limit]
    logger.info(
        "Deadline search label=%s today=%s range=(%s..%s) topic_keywords=%s matched_ids=%s",
        intent.label,
        current_date.isoformat(),
        intent.date_start.isoformat() if intent.date_start else None,
        intent.date_end.isoformat() if intent.date_end else None,
        topic_keywords,
        [r.id for r in result],
    )
    return result
