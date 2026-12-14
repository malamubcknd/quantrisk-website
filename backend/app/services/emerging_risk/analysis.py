"""
STEPS 3-6 - ANALYSIS & LABELLING, RISK SCENARIO, IMPLICATIONS, ACTIONS (one AI call per article).

Uses the same AI integration as the news feed (app.services.llm_client), imported, not changed.

analyse_article(candidate, cfg) -> AnalysisResult
  status "kept"         -> exactly ONE risk label (ER1-ER8), relevance >= threshold, all fields filled
  status "discarded"    -> unrelated / below threshold / unusable answer: never stored or shown
  status "ai_failed"    -> AI unavailable: NOT stored (no unlabelled articles), retried next scan
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from .config import IMPLICATION_TYPES, areas_by_id

logger = logging.getLogger("app.services.emerging_risk")

KEPT = "kept"
DISCARDED = "discarded"
AI_FAILED = "ai_failed"


@dataclass
class AnalysisResult:
    status: str
    reason: str = ""
    risk_id: Optional[str] = None
    relevance: float = 0.0
    summary: str = ""
    scenario: str = ""
    implications: list[dict] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)
    ai_trigger_id: Optional[str] = None
    model: Optional[str] = None


def _register_text(cfg: dict) -> str:
    lines = []
    for a in cfg["risk_areas"]:
        lines.append(f"{a['id']} - {a['name']}: {a.get('key_concerns', '')}")
        if a.get("ai_guidance"):
            lines.append(f"    scope: {a['ai_guidance']}")
    return "\n".join(lines)


def build_prompts(candidate, cfg: dict) -> tuple[str, str]:
    threshold = cfg["settings"]["relevance_threshold"]
    system = (
        "You are a senior enterprise-risk analyst for MTN Ghana (telecoms + MoMo mobile money). "
        "You label news against MTN Ghana's EMERGING RISK register and explain what it means for MTN Ghana. "
        "Be factual: only use what the headline/snippet says; do not invent numbers, names or events. "
        "Answer with ONE JSON object and nothing else."
    )
    user = f"""EMERGING RISK REGISTER (choose exactly one primary area):
{_register_text(cfg)}

ARTICLE
Title: {candidate.title}
Source: {candidate.source or 'unknown'}
Published: {candidate.published_at.date().isoformat() if candidate.published_at else 'unknown'}
Snippet: {candidate.snippet or '(none - judge from the title)'}

TASK
1. risk_id: the ONE register area this article most clearly relates to, or null if it does not clearly relate to any.
2. relevance: 0-100, how clearly and materially this article signals that emerging risk for MTN Ghana
   (below {threshold} = not relevant enough; generic news, other countries' politics with no Ghana/telecom link,
   or a keyword coincidence should score low).
3. summary: 1-2 sentences on what happened.
4. scenario: 1-2 sentences on the plausible risk scenario for MTN Ghana.
5. implications: 1-4 items, each {{"type": one of {list(IMPLICATION_TYPES)}, "text": one sentence on the impact on MTN Ghana}}.
6. actions: 1-3 short, practical recommended actions for MTN Ghana.
Respect each area's scope: an article outside the scope is not relevant to that area.

Return exactly:
{{"risk_id": "ER?" or null, "relevance": 0, "summary": "", "scenario": "", "implications": [{{"type": "", "text": ""}}], "actions": [""]}}"""
    return system, user


def parse_json_object(text: str) -> Optional[dict]:
    if not text:
        return None
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _clean_sentence(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def validate(data: Optional[dict], cfg: dict) -> AnalysisResult:
    """Turn the AI's JSON into a kept / discarded result (strict: no unlabelled articles)."""
    if data is None:
        return AnalysisResult(DISCARDED, "AI answer was not valid JSON")
    areas = areas_by_id(cfg)
    rid = str(data.get("risk_id") or "").strip().upper()
    if rid not in areas:
        return AnalysisResult(DISCARDED, "not related to any emerging risk area")
    try:
        relevance = float(data.get("relevance") or 0)
    except (TypeError, ValueError):
        relevance = 0.0
    relevance = max(0.0, min(100.0, relevance))
    threshold = float(cfg["settings"]["relevance_threshold"])
    if relevance < threshold:
        return AnalysisResult(DISCARDED, f"relevance {relevance:.0f} below threshold {threshold:.0f}",
                              risk_id=rid, relevance=relevance)

    summary = _clean_sentence(data.get("summary"))
    scenario = _clean_sentence(data.get("scenario"))
    implications = []
    for item in data.get("implications") or []:
        if isinstance(item, dict):
            typ = str(item.get("type") or "").strip().lower()
            txt = _clean_sentence(item.get("text"))
            if typ in IMPLICATION_TYPES and txt:
                implications.append({"type": typ, "text": txt})
    actions = [_clean_sentence(a) for a in (data.get("actions") or []) if _clean_sentence(a)][:3]
    if not summary or not scenario or not implications or not actions:
        return AnalysisResult(DISCARDED, "AI answer incomplete (missing summary/scenario/implications/actions)",
                              risk_id=rid, relevance=relevance)

    trig = data.get("trigger_id")
    trig = str(trig).strip() if trig else None
    if trig and not any(t["id"] == trig for t in areas[rid].get("triggers") or []):
        trig = None   # only triggers configured for the chosen area count
    return AnalysisResult(KEPT, "", rid, relevance, summary, scenario, implications[:4], actions, trig)


def analyse_article(candidate, cfg: dict) -> AnalysisResult:
    from app.services import llm_client

    system, user = build_prompts(candidate, cfg)
    try:
        text, model = llm_client.complete(system, user, max_tokens=900, temperature=0.1, timeout=90)
    except Exception as exc:  # noqa: BLE001
        logger.warning("AI call failed for '%s': %s", candidate.title[:80], exc)
        return AnalysisResult(AI_FAILED, f"AI error: {str(exc)[:150]}")
    if not text:
        return AnalysisResult(AI_FAILED, "no AI provider answered (down, paused or not configured)")
    result = validate(parse_json_object(text), cfg)
    result.model = model
    return result
