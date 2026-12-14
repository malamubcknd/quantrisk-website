"""
SAME-STORY DE-DUPLICATION.

Google News often returns the same event from several outlets with different headlines
("MTN Ghana ordered to compensate 2.8M customers..." / "NCA directs MTN Ghana to compensate
2.8 million customers..."). URL and exact-title checks cannot catch that, so after the AI has
labelled an article we compare it with the stories already stored in the SAME risk area:

  1. word overlap of title + summary with every stored report of a story in the same area
     (stop-words removed, numbers and plurals normalised)
       >= same_story_auto   -> same story (no AI needed)
       >= same_story_check  -> borderline: the AI is asked "same underlying event?" (yes/no)
       otherwise            -> a different story
  2. a duplicate is kept in the database with duplicate_of = the main article, and is shown
     only as "also reported by" under it - never as a separate article, never in a
     second newsletter. Articles already published in a newsletter are never re-labelled.

consolidate_stories(db, cfg) checks every article not checked yet (each article only once).
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

logger = logging.getLogger("app.services.emerging_risk")

STOP_WORDS = set("""
a about above after again against all also am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has have
having he her here hers how i if in into is it its itself just me more most my new news no nor not now
of off on once only or other our out over own report reports said same says she should so some such
than that the their them then there these they this those through to too under until up very was we
were what when where which while who whom why will with would you your amid after over says say week
today latest update updates live watch video read full story""".split())


def _norm_token(tok: str) -> str:
    if re.fullmatch(r"\d+(\.\d+)?(m|bn|b|k|million|billion|thousand)?", tok):
        return re.sub(r"(m|bn|b|k|million|billion|thousand)$", "", tok)   # '2.8m' == '2.8 million' == '2.8'
    for suffix in ("ing", "ed", "es", "s"):
        if len(tok) > 4 and tok.endswith(suffix):
            return tok[: -len(suffix)]
    return tok


def tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?[a-z]*", (text or "").lower())
    return {_norm_token(w) for w in words if w not in STOP_WORDS and len(w) > 1} - {"million", "billion"}


def _overlap(a: set[str], b: set[str]) -> float:
    """Share of the smaller set found in the other (robust when one headline is longer)."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def story_similarity(title_a: str, summary_a: str, title_b: str, summary_b: str) -> float:
    title_score = _overlap(tokens(title_a), tokens(title_b))
    body_score = _overlap(tokens(f"{title_a} {summary_a}"), tokens(f"{title_b} {summary_b}"))
    return max(title_score, 0.5 * title_score + 0.5 * body_score)


def ai_same_story(a, b) -> Optional[bool]:
    """Ask the AI whether two articles report the same underlying event. None = AI unavailable."""
    from app.services import llm_client
    from .analysis import parse_json_object

    def describe(x) -> str:
        when = x.published_at.date().isoformat() if x.published_at else "unknown date"
        return f"Title: {x.title}\nSource: {x.source or 'unknown'}\nDate: {when}\nSummary: {x.summary}"

    system = ("You decide if two news articles report the SAME underlying event or development "
              "(same incident, same announcement, same decision). Different events on a similar topic "
              "(e.g. two separate outages, two different regulations) are NOT the same. "
              "Answer with JSON only.")
    user = f"ARTICLE A\n{describe(a)}\n\nARTICLE B\n{describe(b)}\n\nReturn exactly: {{\"same\": true}} or {{\"same\": false}}"
    try:
        text, _ = llm_client.complete(system, user, max_tokens=50, temperature=0.0, timeout=60)
    except Exception as exc:  # noqa: BLE001
        logger.warning("AI same-story check failed: %s", exc)
        return None
    data = parse_json_object(text or "")
    if not data or "same" not in data:
        return None
    return bool(data["same"])


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def consolidate_stories(db, cfg: dict, max_ai_checks: Optional[int] = None) -> dict:
    """Mark later reports of an already-stored story as duplicates of its main article."""
    from app.models.emerging_risk import EmergingRiskArticle

    settings = cfg["settings"]
    auto = float(settings.get("same_story_auto", 0.6))
    check = float(settings.get("same_story_check", 0.2))
    window = timedelta(days=int(settings.get("same_story_window_days", 14)))
    budget = int(max_ai_checks if max_ai_checks is not None else settings.get("max_same_story_ai_checks", 40))

    articles = db.query(EmergingRiskArticle).all()
    by_id = {a.id: a for a in articles}

    def when(a) -> datetime:
        return _aware(a.published_at) or _aware(a.scanned_at) or datetime.now(timezone.utc)

    # oldest first: the first report of a story becomes its main article
    articles.sort(key=lambda a: (when(a), _aware(a.scanned_at) or when(a)))
    counts = {"checked": 0, "duplicates": 0, "ai_checks": 0, "ai_unavailable": 0}
    # every report already checked (main articles AND their duplicates) can be matched against
    members: list = [a for a in articles if a.story_checked_at is not None]
    now = datetime.now(timezone.utc)

    for art in articles:
        if art.story_checked_at is not None:
            continue
        counts["checked"] += 1
        art.story_checked_at = now
        if art.newsletter_id:            # already published: never re-label, but it can be a main article
            members.append(art)
            continue
        best, best_score = None, 0.0
        for p in members:
            if p.risk_id != art.risk_id or p.id == art.id or abs(when(p) - when(art)) > window:
                continue
            score = story_similarity(p.title, p.summary, art.title, art.summary)
            if score > best_score:
                best, best_score = p, score
        same = False
        if best is not None and best_score >= auto:
            same = True
        elif best is not None and best_score >= check:
            if counts["ai_checks"] < budget:
                counts["ai_checks"] += 1
                verdict = ai_same_story(best, art)
                if verdict is None:
                    counts["ai_unavailable"] += 1
                    art.story_checked_at = None      # re-check on the next run
                    continue
                same = verdict
            else:
                art.story_checked_at = None          # budget used up: re-check next run
                continue
        if same:
            main = by_id.get(best.duplicate_of) if best.duplicate_of else best
            art.duplicate_of = main.id
            counts["duplicates"] += 1   # trigger flags are re-applied per story by refresh_triggers()
            logger.info("SAME STORY (%.2f) %s  ->  %s", best_score, art.title[:70], main.title[:70])
        members.append(art)
    db.commit()
    return counts
