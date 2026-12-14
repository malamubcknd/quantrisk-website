"""
Emerging Risk tables (separate from the news feed tables).

  emerging_risk_articles      labelled, kept articles only (every row has a risk_id)
  emerging_risk_seen          fingerprints of REJECTED search results (no title/content),
                              so the same result is not sent to the AI on every scan
  emerging_risk_runs          one row per scan / newsletter run (counts, status, error)
  emerging_risk_newsletters   one row per PDF newsletter; articles point to the issue
                              they appeared in, so later issues never repeat them

The tables are created by ensure_tables() - the shared database.py is not modified.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class EmergingRiskNewsletter(Base):
    __tablename__ = "emerging_risk_newsletters"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    issue_number: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    period_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_to: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    article_count: Mapped[int] = mapped_column(Integer, default=0)
    trigger_count: Mapped[int] = mapped_column(Integer, default=0)
    executive_summary: Mapped[str] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(255), nullable=True)


class EmergingRiskArticle(Base):
    __tablename__ = "emerging_risk_articles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    url: Mapped[str] = mapped_column(String(1000), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    title_key: Mapped[str] = mapped_column(String(500), index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(200), nullable=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    snippet: Mapped[str] = mapped_column(Text, nullable=True)
    query: Mapped[str] = mapped_column(String(300), nullable=True)
    query_risk_id: Mapped[str] = mapped_column(String(10), nullable=True)

    # Labelling (always set - unlabelled articles are never stored)
    risk_id: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    relevance: Mapped[float] = mapped_column(Float, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    scenario: Mapped[str] = mapped_column(Text, nullable=True)
    implications: Mapped[list] = mapped_column(JSON, nullable=True)   # [{"type": "revenue", "text": "..."}]
    actions: Mapped[list] = mapped_column(JSON, nullable=True)        # ["...", "..."]
    ai_model: Mapped[str] = mapped_column(String(200), nullable=True)

    # Trigger-event monitoring
    is_trigger_event: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    matched_trigger_id: Mapped[str] = mapped_column(String(20), nullable=True)
    matched_trigger: Mapped[str] = mapped_column(Text, nullable=True)

    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    # Same-story de-duplication: a later report of a story already stored points to the
    # main article (duplicate_of) and is shown only as "also reported by" - never twice.
    duplicate_of: Mapped[str] = mapped_column(String(36), nullable=True, index=True)
    story_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)

    newsletter_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("emerging_risk_newsletters.id", ondelete="SET NULL"), nullable=True, index=True
    )


class EmergingRiskSeen(Base):
    __tablename__ = "emerging_risk_seen"

    url_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    decision: Mapped[str] = mapped_column(String(30), nullable=False)   # "below_threshold" | "unrelated"
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class EmergingRiskRun(Base):
    __tablename__ = "emerging_risk_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)        # "scan" | "newsletter"
    source: Mapped[str] = mapped_column(String(50), nullable=True)       # scheduler | manual script | api
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="running")   # running | ok | partial | failed
    counts: Mapped[dict] = mapped_column(JSON, nullable=True)
    error: Mapped[str] = mapped_column(Text, nullable=True)


EMERGING_RISK_TABLES = [
    EmergingRiskNewsletter.__table__,
    EmergingRiskArticle.__table__,
    EmergingRiskSeen.__table__,
    EmergingRiskRun.__table__,
]

_tables_ready = False


def ensure_tables() -> None:
    """
    Create ONLY the Emerging Risk tables if they do not exist yet, and add any column
    introduced after the tables were first created (SQLite create_all never adds columns).
    """
    global _tables_ready
    if _tables_ready:
        return
    from sqlalchemy import inspect, text
    from .database import engine

    Base.metadata.create_all(bind=engine, tables=EMERGING_RISK_TABLES)
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table in EMERGING_RISK_TABLES:
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name not in existing:
                    col_type = column.type.compile(dialect=engine.dialect)
                    conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN "{column.name}" {col_type}'))
    _tables_ready = True
