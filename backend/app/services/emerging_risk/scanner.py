"""
STEP 1 - NEWS SCANNING (Google News RSS only).

scan_google_news(cfg) -> (candidates, counts)
  - one Google News RSS search per configured query, limited to the last N days
  - GHANA FILTER: only results that mention Ghana (Ghana keyword, or a Ghanaian publisher) are kept
  - de-duplicated by URL and by near-identical title, within the batch AND against
    articles already stored / results already rejected
  - nothing is written here; the pipeline stores only articles the AI labels
"""
from __future__ import annotations

import hashlib
import html
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
from typing import Optional
from urllib.parse import quote_plus

logger = logging.getLogger("app.services.emerging_risk")

GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={q}+when:{days}d&{locale}"
LOCALES = {
    "GH": "hl=en-GH&gl=GH&ceid=GH:en",
    "GLOBAL": "hl=en-US&gl=US&ceid=US:en",
}


@dataclass
class Candidate:
    url: str
    title: str
    source: str
    published_at: Optional[datetime]
    snippet: str
    query: str
    query_risk_id: str
    title_key: str = field(default="")

    def __post_init__(self) -> None:
        self.title_key = title_key(self.title, self.source)


def url_hash(url: str) -> str:
    return hashlib.sha256((url or "").strip().encode("utf-8")).hexdigest()


def title_key(title: str, source: str = "") -> str:
    """Normalised title used for near-duplicate detection ('Title - Publisher' suffix removed)."""
    t = (title or "").strip()
    if source and t.lower().endswith(f" - {source}".lower()):
        t = t[: -(len(source) + 3)]
    t = re.sub(r"\s+-\s+[^-]{2,60}$", "", t)      # any remaining ' - Publisher' suffix
    t = re.sub(r"[^a-z0-9 ]+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()[:500]


def similar(a: str, b: str, threshold: float) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    if abs(len(a) - len(b)) > max(len(a), len(b)) * (1 - threshold) + 5:
        return False
    return SequenceMatcher(None, a, b).ratio() >= threshold


def is_about_ghana(title: str, snippet: str, source: str, settings: dict) -> bool:
    """
    GHANA FILTER. True if the headline/snippet contains a Ghana keyword (whole word, e.g.
    'Ghana', 'Accra', 'BoG', 'GH¢') or the publisher is a Ghanaian outlet (e.g. 'GhanaWeb',
    '3News'). Both lists empty = no filter (everything passes).
    """
    keywords = [str(k).strip().lower() for k in (settings.get("ghana_keywords") or []) if str(k).strip()]
    sources = [str(s).strip().lower() for s in (settings.get("ghana_sources") or []) if str(s).strip()]
    if not keywords and not sources:
        return True
    text = f"{title or ''} {snippet or ''}".lower()
    if any(re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", text) for k in keywords):
        return True
    src = (source or "").lower()
    return bool(src) and any(s in src for s in sources)


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _published(entry) -> Optional[datetime]:
    for key in ("published", "updated"):
        val = entry.get(key)
        if val:
            try:
                return parsedate_to_datetime(val).astimezone(timezone.utc)
            except Exception:  # noqa: BLE001
                pass
    for key in ("published_parsed", "updated_parsed"):
        val = entry.get(key)
        if val:
            try:
                return datetime(*val[:6], tzinfo=timezone.utc)
            except Exception:  # noqa: BLE001
                pass
    return None


def fetch_query(query: str, region: str, days: int, risk_id: str, limit: int) -> list[Candidate]:
    """One Google News RSS search -> candidates (raises on network errors)."""
    import feedparser
    import requests

    url = GOOGLE_NEWS_RSS.format(q=quote_plus(query), days=int(days), locale=LOCALES.get(region.upper(), LOCALES["GH"]))
    headers = {"User-Agent": "Mozilla/5.0 (MTN QuantRisk Emerging Risk scanner)"}
    resp = requests.get(url, timeout=20, headers=headers)
    if resp.status_code == 429:          # Google rate limit: wait once and retry
        time.sleep(8)
        resp = requests.get(url, timeout=20, headers=headers)
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    out: list[Candidate] = []
    for entry in feed.entries[:limit]:
        link = (entry.get("link") or "").strip()
        title = html.unescape((entry.get("title") or "").strip())
        if not link or not title:
            continue
        source = ""
        src = entry.get("source")
        if isinstance(src, dict):
            source = (src.get("title") or "").strip()
        snippet = _strip_html(entry.get("summary") or entry.get("description") or "")
        # Google's snippet often just repeats the title + publisher
        if title_key(snippet, source) == title_key(title, source):
            snippet = ""
        out.append(Candidate(link, title, source, _published(entry), snippet[:1500], query, risk_id))
    return out


def scan_google_news(
    cfg: dict,
    known_urls: set[str],
    known_title_keys: list[str],
    rejected_hashes: set[str],
    days: Optional[int] = None,
    only_area: Optional[str] = None,
) -> tuple[list[Candidate], dict]:
    settings = cfg["settings"]
    days = int(days or settings["lookback_days"])
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    limit = int(settings["max_results_per_query"])
    sim = float(settings["title_similarity_threshold"])
    delay = float(settings.get("query_delay_seconds", 1.5))

    counts = {"queries": 0, "query_errors": 0, "fetched": 0, "too_old": 0, "undated": 0,
              "duplicate_url": 0, "duplicate_title": 0, "previously_rejected": 0, "not_about_ghana": 0,
              "new_candidates": 0}
    errors: list[str] = []
    batch: list[Candidate] = []
    batch_urls: set[str] = set()
    batch_keys: list[str] = []

    for area in cfg["risk_areas"]:
        if only_area and area["id"] != only_area.upper():
            continue
        for q in area["queries"]:
            if counts["queries"]:
                time.sleep(delay)        # be polite to Google News (avoids HTTP 429)
            counts["queries"] += 1
            try:
                results = fetch_query(q["q"], q.get("region", "GH"), days, area["id"], limit)
            except Exception as exc:  # noqa: BLE001 - one failing query never stops the scan
                counts["query_errors"] += 1
                errors.append(f"{area['id']} '{q['q']}': {str(exc)[:120]}")
                logger.warning("Google News query failed (%s '%s'): %s", area["id"], q["q"], exc)
                continue
            for c in results:
                counts["fetched"] += 1
                if c.published_at is None:
                    counts["undated"] += 1
                    continue
                if c.published_at < cutoff:
                    counts["too_old"] += 1
                    continue
                if not is_about_ghana(c.title, c.snippet, c.source, settings):
                    counts["not_about_ghana"] += 1     # e.g. Nigerian / global news with no Ghana angle
                    continue
                if c.url in known_urls or c.url in batch_urls:
                    counts["duplicate_url"] += 1
                    continue
                if url_hash(c.url) in rejected_hashes:
                    counts["previously_rejected"] += 1
                    continue
                if any(similar(c.title_key, k, sim) for k in batch_keys) or \
                   any(similar(c.title_key, k, sim) for k in known_title_keys):
                    counts["duplicate_title"] += 1
                    continue
                batch.append(c)
                batch_urls.add(c.url)
                batch_keys.append(c.title_key)

    # newest first, so the AI budget goes to the freshest news
    batch.sort(key=lambda c: c.published_at or cutoff, reverse=True)
    counts["new_candidates"] = len(batch)
    counts["errors"] = errors[:20]
    return batch, counts
