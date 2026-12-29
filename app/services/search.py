"""Safe SQLite FTS5 keyword extraction and grounded record search."""

import logging
import re

from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models.record import Record

logger = logging.getLogger(__name__)

# Common natural-language question words and FTS5 operators removed before querying.
STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "about", "all", "am", "an", "and", "any", "are", "as", "at",
        "be", "been", "being", "but", "by", "can", "could", "did", "do",
        "does", "for", "from", "get", "give", "had", "has", "have", "he",
        "her", "here", "him", "his", "how", "i", "if", "in", "into", "is",
        "it", "its", "know", "list", "may", "me", "might", "must", "my",
        "near", "need", "no", "not", "of", "on", "or", "our", "please",
        "said", "say", "shall", "she", "should", "show", "so", "some",
        "tell", "than", "that", "the", "their", "them", "then", "there",
        "these", "they", "this", "those", "to", "us", "want", "was", "we",
        "were", "what", "when", "where", "which", "who", "whom", "whose",
        "why", "will", "with", "would", "you", "your",
    }
)

TOKEN_RE = re.compile(r"[a-zA-Z0-9]+")
MAX_KEYWORDS = 12

NO_MATCH_ANSWER = (
    "I couldn't find any matching notices, tasks, or notes in CR Desk for that question. "
    "I won't guess without a stored record — try rephrasing with keywords from a record "
    "or add the information to CR Desk first."
)


def extract_keywords(question: str, max_keywords: int = MAX_KEYWORDS) -> list[str]:
    """Turn a natural-language question (with any punctuation) into safe keywords."""
    raw_tokens = TOKEN_RE.findall(question.lower())
    keywords: list[str] = []
    seen: set[str] = set()
    for token in raw_tokens:
        if token in STOPWORDS or token in seen:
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


def search_records_fts(db: Session, question: str, limit: int = 5) -> list[Record]:
    """Search records via SQLite FTS5 BM25 ranking and return matching ORM rows."""
    keywords = extract_keywords(question)
    if not keywords:
        logger.info("No searchable keywords extracted from question.")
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
        logger.info("FTS5 returned 0 matches for keywords=%s", keywords)
        return []

    records_by_id = {
        rec.id: rec
        for rec in db.scalars(select(Record).where(Record.id.in_(record_ids))).all()
    }
    ordered = [records_by_id[rid] for rid in record_ids if rid in records_by_id]
    logger.info("FTS5 matched record_ids=%s for keywords=%s", [r.id for r in ordered], keywords)
    return ordered
