"""
STEP 7 - TREND / VELOCITY per risk area.

Compares the signal in the current period with the previous period of the same length.
  signal score = articles + (trigger_weight - 1) x trigger events
  new        nothing in the previous period, something now
  upward     score up by >= trend_upward_pct %  AND  by >= trend_min_change
  downward   score down by >= trend_downward_pct %  AND  by >= trend_min_change
  no_change  anything else
Suggested velocity: Fast when there is a trigger event, or an upward/new signal with at least
fast_velocity_min_articles articles; otherwise Moderate; None when there were no signals.

The BASELINE rating / velocity from the config is only read, never changed.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

TREND_SYMBOL = {"upward": "↑", "no_change": "⇔", "downward": "↓", "new": "●"}
TREND_LABEL = {"upward": "Upward", "no_change": "No change", "downward": "Downward", "new": "New"}


def aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def article_date(article) -> datetime:
    return aware(article.published_at) or aware(article.scanned_at)


def signal_trend(current: float, previous: float, settings: dict) -> str:
    if current <= 0 and previous <= 0:
        return "no_change"
    if previous <= 0:
        return "new"
    change = current - previous
    pct = change / previous * 100.0
    min_change = float(settings["trend_min_change"])
    if change >= min_change and pct >= float(settings["trend_upward_pct"]):
        return "upward"
    if -change >= min_change and -pct >= float(settings["trend_downward_pct"]):
        return "downward"
    return "no_change"


def suggested_velocity(trend: str, articles: int, triggers: int, settings: dict) -> Optional[str]:
    if articles == 0:
        return None
    if triggers > 0:
        return "Fast"
    if trend in ("upward", "new") and articles >= int(settings["fast_velocity_min_articles"]):
        return "Fast"
    return "Moderate"


def compute_trends(articles: Iterable, cfg: dict, period_from: datetime, period_to: datetime) -> list[dict]:
    """One row per risk area (config order) for the period [period_from, period_to]."""
    settings = cfg["settings"]
    weight = float(settings["trigger_weight"])
    length = period_to - period_from
    if length <= timedelta(0):
        length = timedelta(days=int(settings["lookback_days"]))
    prev_from = period_from - length

    cur: dict[str, list[int]] = {a["id"]: [0, 0] for a in cfg["risk_areas"]}
    prev: dict[str, list[int]] = {a["id"]: [0, 0] for a in cfg["risk_areas"]}
    for art in articles:
        when = article_date(art)
        bucket = cur if period_from <= when <= period_to else prev if prev_from <= when < period_from else None
        if bucket is None or art.risk_id not in bucket:
            continue
        bucket[art.risk_id][0] += 1
        if art.is_trigger_event:
            bucket[art.risk_id][1] += 1

    rows = []
    for area in cfg["risk_areas"]:
        c_art, c_trig = cur[area["id"]]
        p_art, p_trig = prev[area["id"]]
        c_score = c_art + (weight - 1) * c_trig
        p_score = p_art + (weight - 1) * p_trig
        trend = signal_trend(c_score, p_score, settings)
        rows.append({
            "id": area["id"],
            "name": area["name"],
            "short_label": area.get("short_label") or area["name"],
            "key_concerns": area.get("key_concerns", ""),
            "baseline_rating": area["baseline_rating"],
            "baseline_velocity": area["baseline_velocity"],
            "baseline_trend": area.get("baseline_trend", "no_change"),
            "article_count": c_art,
            "trigger_count": c_trig,
            "previous_article_count": p_art,
            "previous_trigger_count": p_trig,
            "signal_trend": trend,
            "signal_symbol": TREND_SYMBOL[trend],
            "signal_label": TREND_LABEL[trend],
            "suggested_velocity": suggested_velocity(trend, c_art, c_trig, settings),
        })
    return rows
