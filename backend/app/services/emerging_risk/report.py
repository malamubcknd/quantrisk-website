"""
STEP 8 - SUMMARY REPORT data, shared by the Emerging Risk page and the PDF newsletter.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from .config import areas_by_id, badge
from .trends import TREND_LABEL, article_date, aware, compute_trends

logger = logging.getLogger("app.services.emerging_risk")

# Plain-English definitions for first-time readers (used by the page, the PDF and the Excel file)
KEY_TERMS: list[tuple[str, str]] = [
    ("Emerging risk", "A new or fast-changing risk that is not yet fully understood or managed, taken from MTN Ghana's "
                      "risk register. We track 8 of them."),
    ("ER1 … ER8", "The ID of each emerging risk area, e.g. ER5 = User experience in digital services, ER7 = Introduction "
                  "of the e-Cedi. Every article carries one of these labels (e.g. \"ER7 · e-Cedi\")."),
    ("Risk area", "One of the 8 emerging risks in the register, with its key concerns."),
    ("Baseline rating", "The official rating of the risk in the risk register (Low / Medium / High / Critical). "
                        "Only the risk team changes it - the news never changes it automatically."),
    ("Velocity", "How quickly a risk could materialise (hit the business). Fast = within 9 months; "
                 "Moderate = within 9 to 24 months."),
    ("Baseline velocity", "The official velocity recorded in the risk register for that risk."),
    ("Suggested velocity", "What this period's news suggests the velocity is. Fast when there is a trigger event or a "
                           "rising signal with several articles; otherwise Moderate. Shown for the risk team to compare "
                           "with the baseline - it does not change the register."),
    ("News signal / signal trend", "How much relevant news there was in this period compared with the previous period "
                                   "of the same length: ↑ Upward (more), ⇔ No change, ↓ Downward (less), "
                                   "● New (none in the previous period). A trigger event counts double."),
    ("Articles (prev N)", "Number of separate stories found for the risk area in this period; N is the number in the "
                          "previous period. The same story from several outlets counts once."),
    ("Trigger event", "A specific development showing the risk may be starting to happen (e.g. \"major Azure / AWS "
                      "outage\" for cloud concentration). Each risk area has its own list of trigger events."),
    ("Relevance", "Score from 0 to 100 given by the AI for how clearly the article signals the risk for MTN Ghana. "
                  "Articles below the threshold (60 by default) are discarded and never shown."),
    ("Risk scenario", "A short description of how the news could plausibly affect MTN Ghana."),
    ("Implications", "The expected impact on MTN Ghana, tagged by type: revenue, operational, regulatory, "
                     "reputational, customer or security."),
    ("Recommended actions", "1 to 3 practical steps MTN Ghana could take in response."),
    ("Also reported by", "Other outlets that reported the same story. They are grouped under one article so the "
                         "story is not repeated."),
    ("Period", "The date range covered: by default the last 7 days."),
    ("Issue", "A numbered edition of the newsletter. Each issue only contains articles that were not in an earlier issue."),
]


def _also_reported(dupes: list) -> list[dict]:
    return [{"source": d.source, "title": d.title, "url": d.url,
             "publishedAt": aware(d.published_at).isoformat() if d.published_at else None}
            for d in sorted(dupes, key=lambda d: article_date(d))]


def article_to_dict(art, area: Optional[dict], dupes: Optional[list] = None) -> dict:
    return {
        "id": art.id,
        "url": art.url,
        "title": art.title,
        "source": art.source,
        "publishedAt": aware(art.published_at).isoformat() if art.published_at else None,
        "scannedAt": aware(art.scanned_at).isoformat() if art.scanned_at else None,
        "riskId": art.risk_id,
        "riskLabel": badge(area) if area else art.risk_id,
        "riskName": area["name"] if area else art.risk_id,
        "relevance": round(art.relevance or 0),
        "summary": art.summary,
        "scenario": art.scenario,
        "implications": art.implications or [],
        "actions": art.actions or [],
        "isTriggerEvent": bool(art.is_trigger_event),
        "triggerId": art.matched_trigger_id,
        "trigger": art.matched_trigger,
        "newsletterId": art.newsletter_id,
        "duplicateOf": art.duplicate_of,
        "alsoReportedBy": _also_reported(dupes or []),
    }


def default_period(cfg: dict, now: Optional[datetime] = None) -> tuple[datetime, datetime]:
    now = now or datetime.now(timezone.utc)
    return now - timedelta(days=int(cfg["settings"]["lookback_days"])), now


def rule_based_summary(dashboard: list[dict], article_count: int, trigger_count: int, period_text: str) -> str:
    """Deterministic 3-5 sentence summary (used on the page, and when the AI is unavailable)."""
    if article_count == 0:
        return (f"No significant emerging-risk signals were detected for MTN Ghana in {period_text}. "
                "All eight risk areas remain at their baseline ratings; monitoring continues.")
    active = [r for r in dashboard if r["article_count"]]
    active.sort(key=lambda r: (r["trigger_count"], r["article_count"]), reverse=True)
    sentences = [
        f"In {period_text}, {article_count} relevant news signal{'s' if article_count != 1 else ''} were "
        f"recorded across {len(active)} of {len(dashboard)} emerging-risk areas"
        + (f", including {trigger_count} trigger event{'s' if trigger_count != 1 else ''}." if trigger_count else ".")
    ]
    top = active[:2]
    if top:
        parts = [f"{r['id']} {r['short_label']} ({r['article_count']} article{'s' if r['article_count'] != 1 else ''}"
                 + (f", {r['trigger_count']} trigger{'s' if r['trigger_count'] != 1 else ''}" if r['trigger_count'] else "")
                 + ")" for r in top]
        sentences.append("The most active areas were " + " and ".join(parts) + ".")
    rising = [f"{r['id']} {r['short_label']}" for r in dashboard if r["signal_trend"] in ("upward", "new")]
    if rising:
        sentences.append("Signals are rising or newly emerging for " + ", ".join(rising[:4]) + ".")
    falling = [f"{r['id']} {r['short_label']}" for r in dashboard if r["signal_trend"] == "downward"]
    if falling:
        sentences.append("Signals eased for " + ", ".join(falling[:3]) + ".")
    faster = [r["id"] for r in dashboard
              if r["suggested_velocity"] == "Fast" and r["baseline_velocity"] != "Fast"]
    if faster:
        sentences.append("The risk team may wish to review the velocity of " + ", ".join(faster)
                         + ", where news suggests a faster pace than the baseline.")
    return " ".join(sentences[:5])


def build_report(
    db,
    cfg: dict,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    risk_id: Optional[str] = None,
    triggers_only: bool = False,
    only_unpublished: bool = False,
) -> dict:
    """
    Dashboard (all 8 areas, baseline next to the news signal) + articles grouped by area.
    only_unpublished=True -> only articles not yet included in a newsletter (used by the PDF).
    """
    from app.models.emerging_risk import EmergingRiskArticle

    if date_from is None or date_to is None:
        d_from, d_to = default_period(cfg)
        date_from, date_to = date_from or d_from, date_to or d_to
    date_from, date_to = aware(date_from), aware(date_to)

    areas = areas_by_id(cfg)
    everything = db.query(EmergingRiskArticle).all()
    # duplicates (same story, other outlet) are shown under their main article, never on their own
    dupes_of: dict[str, list] = {}
    for art in everything:
        if art.duplicate_of:
            dupes_of.setdefault(art.duplicate_of, []).append(art)
    all_articles = [a for a in everything if not a.duplicate_of]
    dashboard = compute_trends(all_articles, cfg, date_from, date_to)

    selected = []
    for art in all_articles:
        when = article_date(art)
        if not (date_from <= when <= date_to):
            continue
        if art.risk_id not in areas:
            continue   # area removed from the config: never show an unlabelled article
        if risk_id and art.risk_id != risk_id.upper():
            continue
        if triggers_only and not art.is_trigger_event:
            continue
        if only_unpublished and art.newsletter_id:
            continue
        selected.append(art)
    selected.sort(key=lambda a: (not a.is_trigger_event, -(a.relevance or 0), -article_date(a).timestamp()))

    groups = []
    for area in cfg["risk_areas"]:
        items = [article_to_dict(a, area, dupes_of.get(a.id)) for a in selected if a.risk_id == area["id"]]
        if items:
            row = next(r for r in dashboard if r["id"] == area["id"])
            groups.append({"area": row, "badge": badge(area), "articles": items})

    trigger_events = [article_to_dict(a, areas.get(a.risk_id), dupes_of.get(a.id)) for a in selected if a.is_trigger_event]
    period_text = f"{date_from.strftime('%d %b %Y')} – {date_to.strftime('%d %b %Y')}"
    article_count = len(selected)
    trigger_count = len(trigger_events)
    return {
        "period": {"from": date_from.isoformat(), "to": date_to.isoformat(), "label": period_text},
        "settings": {k: cfg["settings"][k] for k in ("lookback_days", "relevance_threshold")},
        "velocityLegend": cfg.get("velocity_legend") or {},
        "trendLegend": {k: {"symbol": s, "label": TREND_LABEL[k]} for k, s in
                        {"upward": "↑", "no_change": "⇔", "downward": "↓", "new": "●"}.items()},
        "dashboard": dashboard,
        "groups": groups,
        "triggerEvents": trigger_events,
        "articleCount": article_count,
        "triggerCount": trigger_count,
        "executiveSummary": rule_based_summary(dashboard, article_count, trigger_count, period_text),
        "keyTerms": [{"term": t, "definition": d} for t, d in KEY_TERMS],
    }


def ai_executive_summary(report: dict) -> Optional[str]:
    """3-5 sentence AI summary of what moved this period (None when the AI is unavailable)."""
    from app.services import llm_client

    if not report["articleCount"]:
        return None
    lines = [f"{r['id']} {r['name']}: baseline {r['baseline_rating']}/{r['baseline_velocity']}, "
             f"{r['article_count']} articles (previous period {r['previous_article_count']}), "
             f"{r['trigger_count']} trigger events, signal {r['signal_label']}" for r in report["dashboard"]]
    heads = [f"[{a['riskId']}{' TRIGGER' if a['isTriggerEvent'] else ''}] {a['title']} - {a['summary']}"
             for g in report["groups"] for a in g["articles"]][:25]
    system = ("You write the executive summary of MTN Ghana's Emerging Risk newsletter for senior risk managers. "
              "Plain, factual business English. No headings, no bullet points, no invented facts.")
    user = (f"Period: {report['period']['label']}\n\nRisk dashboard:\n" + "\n".join(lines)
            + "\n\nThis period's articles:\n" + "\n".join(heads)
            + "\n\nWrite 3-5 sentences on what moved this period: which areas are most active, any trigger events, "
              "and where the news-based signal differs from the baseline rating. Return only the paragraph.")
    try:
        text, _ = llm_client.complete(system, user, max_tokens=400, temperature=0.2, timeout=90)
    except Exception as exc:  # noqa: BLE001
        logger.warning("AI executive summary failed: %s", exc)
        return None
    text = " ".join((text or "").split())
    return text if len(text) > 40 else None
