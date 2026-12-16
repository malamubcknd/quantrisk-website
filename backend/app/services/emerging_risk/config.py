"""Load and validate app/config/emerging_risks.json (re-read on every call, so edits apply without a restart)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "emerging_risks.json"

RATINGS = ("Low", "Medium", "High", "Critical")
VELOCITIES = ("Fast", "Moderate", "Slow")
TRENDS = ("upward", "no_change", "downward", "new")
IMPLICATION_TYPES = ("revenue", "operational", "regulatory", "reputational", "customer", "security")

DEFAULT_SETTINGS: dict[str, Any] = {
    "lookback_days": 7,
    "relevance_threshold": 60,
    "max_results_per_query": 25,
    "query_delay_seconds": 1.5,
    "max_ai_calls_per_scan": 80,
    "title_similarity_threshold": 0.9,
    "trend_upward_pct": 25,
    "trend_downward_pct": 25,
    "trend_min_change": 2,
    "trigger_weight": 2,
    "fast_velocity_min_articles": 3,
    "same_story_auto": 0.6,
    "same_story_check": 0.2,
    "same_story_window_days": 14,
    "max_same_story_ai_checks": 40,
    # GHANA FILTER - an article is only kept if its headline/snippet contains one of
    # ghana_keywords (whole words, case-insensitive) OR its publisher name contains one of
    # ghana_sources. Both lists empty = no filter. Edit the lists in emerging_risks.json.
    "ghana_keywords": ["ghana", "ghanaian", "ghanaians", "accra", "kumasi", "tamale", "takoradi", "tema", "cape coast", "bank of ghana", "bog", "nca", "national communications authority", "cedi", "cedis", "e-cedi", "gh¢", "gh₵", "ghs", "sam george", "mahama", "ghana revenue authority", "ecg", "mtn ghana", "telecel ghana"],
    "ghana_sources": ["ghana", "3news", "citinewsroom", "citi newsroom", "myjoyonline", "joynews", "graphic online", "daily graphic", "tech labari", "asaase", "starr fm", "adom online", "peace fm", "thebftonline", "b&ft", "business & financial times", "cedirates", "3music", "tv3", "norvan", "high street journal"],
}


class EmergingRiskConfigError(ValueError):
    pass


def load_config(path: Path | None = None) -> dict:
    path = path or CONFIG_PATH
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise EmergingRiskConfigError(f"Config file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise EmergingRiskConfigError(
            f"{path.name} is not valid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}"
        ) from exc

    settings = {**DEFAULT_SETTINGS, **(raw.get("settings") or {})}
    areas = raw.get("risk_areas") or []
    if not areas:
        raise EmergingRiskConfigError(f"{path.name}: 'risk_areas' is empty")

    seen_ids: set[str] = set()
    seen_triggers: set[str] = set()
    for i, area in enumerate(areas, 1):
        where = f"{path.name}: risk area #{i}"
        for key in ("id", "name", "baseline_rating", "baseline_velocity"):
            if not str(area.get(key) or "").strip():
                raise EmergingRiskConfigError(f"{where} is missing '{key}'")
        rid = area["id"].strip().upper()
        if rid in seen_ids:
            raise EmergingRiskConfigError(f"{where}: duplicate id {rid}")
        seen_ids.add(rid)
        area["id"] = rid
        area.setdefault("short_label", area["name"])
        area.setdefault("key_concerns", "")
        area.setdefault("ai_guidance", "")
        area["baseline_trend"] = (area.get("baseline_trend") or "no_change").lower()
        if area["baseline_trend"] not in TRENDS:
            raise EmergingRiskConfigError(f"{where} ({rid}): baseline_trend must be one of {TRENDS}")
        area["queries"] = [
            q if isinstance(q, dict) else {"q": str(q), "region": "GH"} for q in (area.get("queries") or [])
        ]
        for trig in area.setdefault("triggers", []):
            if not trig.get("id") or not trig.get("label"):
                raise EmergingRiskConfigError(f"{where} ({rid}): every trigger needs 'id' and 'label'")
            if trig["id"] in seen_triggers:
                raise EmergingRiskConfigError(f"{where} ({rid}): duplicate trigger id {trig['id']}")
            seen_triggers.add(trig["id"])
            trig["phrases"] = [p.lower() for p in trig.get("phrases") or []]
            trig["context"] = [c.lower() for c in trig.get("context") or []]

    return {
        "settings": settings,
        "velocity_legend": raw.get("velocity_legend") or {},
        "risk_areas": areas,
    }


def areas_by_id(cfg: dict) -> dict[str, dict]:
    return {a["id"]: a for a in cfg["risk_areas"]}


def badge(area: dict) -> str:
    """Risk label shown everywhere, e.g. 'ER7 · e-Cedi'."""
    return f"{area['id']} · {area.get('short_label') or area['name']}"
