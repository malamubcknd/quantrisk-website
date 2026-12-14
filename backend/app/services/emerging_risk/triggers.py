"""
STEP 2 - TRIGGER-EVENT MONITORING.

A trigger matches when ANY of its `phrases` appears in the article text and, if the trigger
has a `context` list, ANY context word also appears (e.g. 'outage' only counts as a cloud
trigger when 'aws' / 'azure' / ... is mentioned). Phrases match on word boundaries.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Optional


@lru_cache(maxsize=4096)
def _pattern(phrase: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])" + re.escape(phrase.lower()) + r"(?![a-z0-9])")


def _contains_any(text: str, words: list[str]) -> bool:
    return any(_pattern(w).search(text) for w in words if w)


def match_trigger(text: str, area: dict) -> Optional[dict]:
    """First trigger of `area` that the text matches, or None."""
    lowered = (text or "").lower()
    for trig in area.get("triggers") or []:
        if not _contains_any(lowered, trig.get("phrases") or []):
            continue
        context = trig.get("context") or []
        if context and not _contains_any(lowered, context):
            continue
        return trig
    return None


def find_trigger(text: str, area: dict, ai_trigger_id: Optional[str] = None) -> tuple[bool, Optional[str], Optional[str]]:
    """
    (is_trigger_event, trigger_id, trigger_label) for an article labelled with `area`.
    Only the configured phrase rules decide (predictable, and editable by the business in
    emerging_risks.json). ai_trigger_id is accepted for compatibility but ignored - in testing
    the AI flagged far too many ordinary articles as trigger events.
    """
    trig = match_trigger(text, area)
    if trig is None:
        return False, None, None
    return True, trig["id"], trig["label"]
