# from __future__ import annotations
# """
# Alert CRUD — list, acknowledge, and summary helpers.
# Includes articleUrl so the frontend can deep-link to the source article.
# """

# from datetime import datetime, timezone
# from sqlalchemy.orm import Session

# from ..models.alert import Alert
# from ..models.article import Article


# def list_alerts(
#     db: Session,
#     tier: str | None = None,
#     acknowledged: bool | None = None,
#     limit: int = 50,
#     offset: int = 0,
# ) -> list[dict]:
#     query = (
#         db.query(Alert, Article)
#         .join(Article, Alert.article_id == Article.id)
#     )

#     if tier:
#         query = query.filter(Alert.tier == tier)
#     if acknowledged is not None:
#         query = query.filter(Alert.acknowledged == acknowledged)

#     rows = (
#         query
#         .order_by(Alert.created_at.desc())
#         .offset(offset)
#         .limit(limit)
#         .all()
#     )
#     return [_alert_to_dict(alert, article) for alert, article in rows]


# def acknowledge_alert(db: Session, alert_id: str) -> dict | None:
#     alert = db.get(Alert, alert_id)
#     if not alert:
#         return None
#     alert.acknowledged = True
#     alert.acknowledged_at = datetime.now(timezone.utc)
#     db.commit()
#     db.refresh(alert)

#     # Fetch linked article for URL in response
#     article = db.get(Article, alert.article_id)
#     return _alert_to_dict(alert, article)


# def get_alert_summary(db: Session) -> dict:
#     """Returns counts per tier for dashboard display."""
#     all_active = db.query(Alert).filter(Alert.acknowledged == False).all()  # noqa: E712
#     return {
#         "total_active": len(all_active),
#         "critical": sum(1 for a in all_active if a.tier == "Critical"),
#         "warning":  sum(1 for a in all_active if a.tier == "Warning"),
#         "watch":    sum(1 for a in all_active if a.tier == "Watch"),
#     }


# def _alert_to_dict(alert: Alert, article: Article | None = None) -> dict:
#     return {
#         "id":             alert.id,
#         "articleId":      alert.article_id,
#         "articleUrl":     article.url if article else None,   # ← NEW: source article link
#         "tier":           alert.tier,
#         "category":       alert.category,
#         "subcategory":    alert.subcategory,
#         "headline":       alert.headline,
#         "sourceName":     alert.source_name,
#         "severity":       alert.severity,
#         "impactGhsMid":   alert.impact_ghs_mid,
#         "mtnRelevance":   alert.mtn_relevance,
#         "acknowledged":   alert.acknowledged,
#         "acknowledgedAt": alert.acknowledged_at.isoformat() if alert.acknowledged_at else None,
#         "createdAt":      alert.created_at.isoformat() if alert.created_at else None,
#     }




# from .aisummarizer_service import generate_ai_summary

# def _alert_to_dict(alert: Alert, article: Article | None = None) -> dict:
#     body = article.body if article else ""
#     summary = generate_ai_summary(
#         title=alert.headline, 
#         body=body, 
#         category=alert.category, 
#         mtn_relevance=alert.mtn_relevance
#     )

#     return {
#         "id":             alert.id,
#         "articleId":      alert.article_id,
#         "articleUrl":     article.url if article else None,
#         "summary":        summary,  # ← NEW: AI Summary attached
#         "tier":           alert.tier,
#         "category":       alert.category,
#         "subcategory":    alert.subcategory,
#         "headline":       alert.headline,
#         "sourceName":     alert.source_name,
#         "severity":       alert.severity,
#         "impactGhsMid":   alert.impact_ghs_mid,
#         "mtnRelevance":   alert.mtn_relevance,
#         "acknowledged":   alert.acknowledged,
#         "acknowledgedAt": alert.acknowledged_at.isoformat() if alert.acknowledged_at else None,
#         "createdAt":      alert.created_at.isoformat() if alert.created_at else None,
#     }



from __future__ import annotations
"""
Alert CRUD — list, acknowledge, and summary helpers.
Includes articleUrl so the frontend can deep-link to the source article, plus the stored
AI summary and the "so what?" analysis (both generated once, at processing time).
"""

from datetime import datetime, timezone
from sqlalchemy.orm import Session

from ..models.alert import Alert
from ..models.article import Article
from .so_what_service import parse_analysis


def list_alerts(
    db: Session,
    tier: str | None = None,
    acknowledged: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    query = (
        db.query(Alert, Article)
        .join(Article, Alert.article_id == Article.id)
    )

    if tier:
        query = query.filter(Alert.tier == tier)
    if acknowledged is not None:
        query = query.filter(Alert.acknowledged == acknowledged)

    rows = (
        query
        .order_by(Alert.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_alert_to_dict(alert, article) for alert, article in rows]


def acknowledge_alert(db: Session, alert_id: str) -> dict | None:
    alert = db.get(Alert, alert_id)
    if not alert:
        return None
    alert.acknowledged = True
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)

    # Fetch linked article for URL, summary and analysis in the response
    article = db.get(Article, alert.article_id)
    return _alert_to_dict(alert, article)


def get_alert_summary(db: Session) -> dict:
    """Returns counts per tier for dashboard display."""
    all_active = db.query(Alert).filter(Alert.acknowledged == False).all()  # noqa: E712
    return {
        "total_active": len(all_active),
        "critical": sum(1 for a in all_active if a.tier == "Critical"),
        "warning":  sum(1 for a in all_active if a.tier == "Warning"),
        "watch":    sum(1 for a in all_active if a.tier == "Watch"),
    }


from .nlp_service import is_global_article  # noqa: E402  ("Global" label)


def _alert_to_dict(alert: Alert, article: Article | None = None) -> dict:
    # NOTE: the summary is read from the database (generated once when the article was
    # processed). It is NOT regenerated per request, which used to trigger an AI call
    # for every alert on every list request.
    summary = (article.summary if article else None) or "Summary not available"
    analysis = parse_analysis(article.analysis) if article is not None else None

    return {
        "id":             alert.id,
        "articleId":      alert.article_id,
        "articleUrl":     article.url if article else None,
        "summary":        summary,
        "analysis":       analysis,   # "So what?" analyst view (dict or None)
        "tier":           alert.tier,
        "category":       alert.category,
        "subcategory":    alert.subcategory,
        "headline":       alert.headline,
        "sourceName":     alert.source_name,
        "isGlobal":       bool(article is not None and is_global_article(article.title, article.body, article.source_name)),
        "severity":       alert.severity,
        "impactGhsMid":   alert.impact_ghs_mid,
        "mtnRelevance":   alert.mtn_relevance,
        "acknowledged":   alert.acknowledged,
        "acknowledgedAt": alert.acknowledged_at.isoformat() if alert.acknowledged_at else None,
        "createdAt":      alert.created_at.isoformat() if alert.created_at else None,
    }
