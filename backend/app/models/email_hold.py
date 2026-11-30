"""
Articles a user has put ON HOLD from the email digest (News Feed -> "Hold from email").
While a row exists the article is never emailed; deleting the row (Release) lets it go out
again on the next digest run if it still passes every rule.
"""
from __future__ import annotations
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base


class EmailHold(Base):
    __tablename__ = "email_holds"

    article_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    held_by: Mapped[str] = mapped_column(String(255), nullable=True)
    held_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
