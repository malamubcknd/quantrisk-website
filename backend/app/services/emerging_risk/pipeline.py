"""
Emerging Risk orchestration.

run_scan()        steps 1-6: Google News -> de-duplicate -> AI label/score/analyse -> triggers -> store
run_newsletter()  steps 7-8: trends + report -> MTN-themed PDF; included articles are stamped with
                  the newsletter id so the next issue never repeats them

Progress and problems are written to backend/app/logs/emerging_risk.log.
"""
from __future__ import annotations

import logging
import threading
import webbrowser
from datetime import datetime, timedelta, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from . import analysis
from .config import areas_by_id, load_config
from .report import ai_executive_summary, build_report
from .scanner import scan_google_news, title_key, url_hash
from .triggers import find_trigger

logger = logging.getLogger("app.services.emerging_risk")
BACKEND_ROOT = Path(__file__).resolve().parents[3]
LOG_FILE = BACKEND_ROOT / "app" / "logs" / "emerging_risk.log"

_scan_lock = threading.Lock()
_log_ready = False
REJECTED_MEMORY_DAYS = 30
STOP_AFTER_AI_FAILURES = 3
STALE_RUN_MINUTES = 90      # a "running" scan older than this was interrupted (server restart / reload)


def setup_logging() -> None:
    global _log_ready
    if _log_ready:
        return
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
        if logger.level == logging.NOTSET or logger.level > logging.INFO:
            logger.setLevel(logging.INFO)
    except Exception as exc:  # noqa: BLE001 - logging must never break the pipeline
        logging.getLogger(__name__).warning("Could not open %s: %s", LOG_FILE, exc)
    _log_ready = True


def _settings_module():
    from app.config import emerging_risk_config as er_cfg
    return er_cfg


def _start_run(db, kind: str, source: str):
    from app.models.emerging_risk import EmergingRiskRun
    run = EmergingRiskRun(kind=kind, source=source, status="running", counts={})
    db.add(run)
    db.commit()
    return run


def _claim_scan(db, run) -> bool:
    """
    Make sure only ONE scan runs, even across processes (e.g. uvicorn --reload keeps an old
    worker alive for a moment). Stale 'running' rows are closed as 'interrupted'.
    Returns False when another scan is genuinely in progress.
    """
    from app.models.emerging_risk import EmergingRiskRun

    now = datetime.now(timezone.utc)
    stale_before = now - timedelta(minutes=STALE_RUN_MINUTES)
    others = (db.query(EmergingRiskRun)
              .filter(EmergingRiskRun.kind == "scan", EmergingRiskRun.status == "running",
                      EmergingRiskRun.id != run.id).all())
    active = False
    for other in others:
        started = other.started_at.replace(tzinfo=timezone.utc) if other.started_at.tzinfo is None else other.started_at
        if started < stale_before:
            other.status, other.finished_at = "interrupted", now
            other.error = "Scan did not finish (server restarted or stopped) - superseded by a later scan"
        elif (started, other.id) < (run.started_at.replace(tzinfo=timezone.utc) if run.started_at.tzinfo is None
                                    else run.started_at, run.id):
            active = True          # an earlier scan is still running
    db.commit()
    return not active


def refresh_triggers(db, cfg: dict) -> int:
    """
    Re-apply the configured trigger phrases to stories not yet published (so config edits apply).
    A story is a trigger event when ANY of its reports (main article or a same-story duplicate)
    matches; the flag is kept on the main article.
    """
    from app.models.emerging_risk import EmergingRiskArticle

    areas = areas_by_id(cfg)
    articles = db.query(EmergingRiskArticle).all()
    reports: dict[str, list] = {}
    for art in articles:
        reports.setdefault(art.duplicate_of or art.id, []).append(art)
    changed = 0
    for art in articles:
        area = areas.get(art.risk_id)
        if area is None or art.newsletter_id:
            continue
        if art.duplicate_of:
            is_trig, trig_id, label = False, None, None      # shown under the main story only
        else:
            is_trig, trig_id, label = False, None, None
            for rep in sorted(reports.get(art.id, [art]), key=lambda r: r.id != art.id):
                is_trig, trig_id, label = find_trigger(f"{rep.title} {rep.snippet or ''}", area)
                if is_trig:
                    break
        if (bool(art.is_trigger_event), art.matched_trigger_id) != (is_trig, trig_id):
            art.is_trigger_event, art.matched_trigger_id, art.matched_trigger = is_trig, trig_id, label
            changed += 1
    db.commit()
    return changed


def refresh_excel(source: str) -> Optional[str]:
    """Rewrite the Excel copy of the Emerging Risk data (never fails the caller)."""
    try:
        from .excel_export import write_database_workbook
        path = write_database_workbook()
        logger.info("Excel copy updated (%s): %s", source, path)
        return str(path)
    except PermissionError:
        logger.warning("Excel copy NOT updated - the file is open in Excel. Close it; it is rewritten after the next run.")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Excel copy not updated: %s", exc)
    return None


def _finish_run(db, run, status: str, counts: dict, error: Optional[str] = None) -> None:
    run.status, run.counts, run.error = status, counts, error
    run.finished_at = datetime.now(timezone.utc)
    db.commit()


# ── Steps 1-6: scan ───────────────────────────────────────────────────────────

def run_scan(source: str = "manual script", days: Optional[int] = None,
             only_area: Optional[str] = None, dry_run: bool = False,
             max_ai: Optional[int] = None) -> dict:
    """
    Scan Google News for every risk area and store the articles the AI labels.
    dry_run=True: fetch + de-duplicate only (no AI calls, nothing stored).
    """
    from app.models.database import SessionLocal
    from app.models.emerging_risk import EmergingRiskArticle, EmergingRiskSeen, ensure_tables

    setup_logging()
    if not _scan_lock.acquire(blocking=False):
        logger.info("Emerging Risk scan already running - skipped (%s)", source)
        return {"status": "skipped", "reason": "a scan is already running"}
    try:
        ensure_tables()
        cfg = load_config()
        settings = cfg["settings"]
        areas = areas_by_id(cfg)
        with SessionLocal() as db:
            run = None if dry_run else _start_run(db, "scan", source)
            if run is not None and not _claim_scan(db, run):
                _finish_run(db, run, "skipped", {}, "another scan was already running")
                logger.info("Emerging Risk scan skipped (%s): another scan is already running", source)
                return {"status": "skipped", "reason": "another scan is already running"}
            now = datetime.now(timezone.utc)

            # forget old rejections so a story can be re-judged if it resurfaces later
            db.query(EmergingRiskSeen).filter(
                EmergingRiskSeen.seen_at < now - timedelta(days=REJECTED_MEMORY_DAYS)).delete()
            db.commit()

            known_urls = {u for (u,) in db.query(EmergingRiskArticle.url).all()}
            window = now - timedelta(days=2 * int(days or settings["lookback_days"]))
            known_keys = [k for (k, s) in db.query(EmergingRiskArticle.title_key, EmergingRiskArticle.scanned_at).all()
                          if s is None or (s.replace(tzinfo=timezone.utc) if s.tzinfo is None else s) >= window]
            rejected = {h for (h,) in db.query(EmergingRiskSeen.url_hash).all()}

            logger.info("SCAN START (%s): %d risk areas, %d queries", source, len(cfg["risk_areas"]),
                        sum(len(a["queries"]) for a in cfg["risk_areas"]))
            candidates, counts = scan_google_news(cfg, known_urls, known_keys, rejected, days=days, only_area=only_area)
            logger.info("Fetched %d results -> %d new candidates (too old %d, undated %d, duplicate url %d, "
                        "duplicate title %d, previously rejected %d, no 'Ghana' mention %d, failed queries %d)",
                        counts["fetched"], counts["new_candidates"], counts["too_old"], counts["undated"],
                        counts["duplicate_url"], counts["duplicate_title"], counts["previously_rejected"],
                        counts.get("not_about_ghana", 0), counts["query_errors"])
            if dry_run:
                counts["candidates_preview"] = [
                    {"area_query": c.query_risk_id, "title": c.title, "source": c.source,
                     "published": c.published_at.isoformat() if c.published_at else None}
                    for c in candidates[:50]]
                return {"status": "dry_run", **counts}

            budget = int(max_ai if max_ai is not None else settings["max_ai_calls_per_scan"])
            counts.update(kept=0, discarded=0, ai_failed=0, deferred=0, trigger_events=0, discard_reasons={})
            consecutive_failures = 0
            for i, cand in enumerate(candidates):
                if i >= budget:
                    counts["deferred"] = len(candidates) - i
                    logger.info("AI budget of %d calls reached - %d candidates wait for the next scan",
                                budget, counts["deferred"])
                    break
                if consecutive_failures >= STOP_AFTER_AI_FAILURES:
                    counts["deferred"] = len(candidates) - i
                    logger.warning("AI unavailable (%d failures in a row) - %d candidates wait for the next scan",
                                   consecutive_failures, counts["deferred"])
                    break

                result = analysis.analyse_article(cand, cfg)
                if result.status == analysis.AI_FAILED:
                    counts["ai_failed"] += 1
                    consecutive_failures += 1
                    logger.warning("AI FAILED (%s): %s", result.reason, cand.title[:90])
                    continue
                consecutive_failures = 0

                if result.status == analysis.DISCARDED:
                    counts["discarded"] += 1
                    reason = ("below relevance threshold" if result.reason.startswith("relevance")
                              else result.reason.split(" (")[0])
                    counts["discard_reasons"][reason] = counts["discard_reasons"].get(reason, 0) + 1
                    db.merge(EmergingRiskSeen(url_hash=url_hash(cand.url),
                                              decision="below_threshold" if result.risk_id else "unrelated"))
                    db.commit()
                    continue

                area = areas[result.risk_id]
                is_trig, trig_id, trig_label = find_trigger(f"{cand.title} {cand.snippet}", area, result.ai_trigger_id)
                db.add(EmergingRiskArticle(
                    url=cand.url, title=cand.title, title_key=cand.title_key or title_key(cand.title, cand.source),
                    source=(cand.source or "")[:200], published_at=cand.published_at, snippet=cand.snippet,
                    query=cand.query[:300], query_risk_id=cand.query_risk_id,
                    risk_id=result.risk_id, relevance=result.relevance, summary=result.summary,
                    scenario=result.scenario, implications=result.implications, actions=result.actions,
                    ai_model=result.model, is_trigger_event=is_trig, matched_trigger_id=trig_id,
                    matched_trigger=trig_label,
                ))
                try:
                    db.commit()
                except Exception as exc:  # noqa: BLE001 - e.g. the same URL stored by a parallel run
                    db.rollback()
                    logger.info("Not stored (duplicate?): %s - %s", cand.url[:80], exc)
                    continue
                counts["kept"] += 1
                if is_trig:
                    counts["trigger_events"] += 1
                logger.info("KEPT [%s %.0f%s] %s", result.risk_id, result.relevance,
                            f" TRIGGER {trig_id}" if is_trig else "", cand.title[:90])

            # same story from several outlets -> one article + "also reported by"
            from .stories import consolidate_stories
            story_counts = consolidate_stories(db, cfg)
            counts["same_story_duplicates"] = story_counts["duplicates"]
            counts["triggers_updated"] = refresh_triggers(db, cfg)
            if story_counts["duplicates"]:
                logger.info("Same-story check: %d later report(s) linked to an existing story (%d AI checks)",
                            story_counts["duplicates"], story_counts["ai_checks"])

            status = "ok" if not counts["ai_failed"] and not counts["query_errors"] else "partial"
            if counts["new_candidates"] and counts["ai_failed"] and not counts["kept"] and not counts["discarded"]:
                status = "failed"
            _finish_run(db, run, status, counts,
                        "AI unavailable - articles will be analysed on the next scan" if status == "failed" else None)
            logger.info("SCAN END (%s): %d kept (%d trigger events), %d discarded, %d AI failures, %d deferred",
                        status, counts["kept"], counts["trigger_events"], counts["discarded"],
                        counts["ai_failed"], counts["deferred"])
        refresh_excel("after scan")
        return {"status": status, **counts}
    except Exception as exc:  # noqa: BLE001
        logger.exception("Emerging Risk scan crashed: %s", exc)
        return {"status": "failed", "error": str(exc)}
    finally:
        _scan_lock.release()


# ── Steps 7-8: newsletter ─────────────────────────────────────────────────────

def _newsletter_path(out_dir: Path, generated_at: datetime, preview: bool) -> Path:
    """Emerging_Risks_04DEC2026_1423.pdf (local time) - every run gets its own file, nothing is overwritten.
    Previews: Emerging_Risks_04DEC2026_1423_PREVIEW.pdf. Two runs in the same minute get _2, _3, ..."""
    stamp = generated_at.astimezone().strftime("%d%b%Y_%H%M").upper()
    stem = f"Emerging_Risks_{stamp}" + ("_PREVIEW" if preview else "")
    path = out_dir / f"{stem}.pdf"
    n = 2
    while path.exists():
        path = out_dir / f"{stem}_{n}.pdf"
        n += 1
    return path


def newsletter_title(generated_at: datetime, trigger_count: int) -> str:
    """'Emerging Risks – 14 Dec 2026' (+ ' – 3 trigger events')."""
    title = f"Emerging Risks – {generated_at.strftime('%d %b %Y').lstrip('0')}"
    if trigger_count:
        title += f" – {trigger_count} trigger event{'s' if trigger_count != 1 else ''}"
    return title


def run_newsletter(preview: bool = False, dry_run: bool = False, source: str = "manual script",
                   created_by: Optional[str] = None, days: Optional[int] = None, open_file: bool = False) -> dict:
    """
    Build the PDF from articles NOT yet in a newsletter (last N days).
      preview=True  -> PDF saved as *_PREVIEW.pdf, articles NOT marked (can be re-run)
      dry_run=True  -> only report what would be included, no PDF
    """
    from app.models.database import SessionLocal
    from app.models.emerging_risk import EmergingRiskArticle, EmergingRiskNewsletter, ensure_tables
    from .pdf_newsletter import render_newsletter_pdf

    setup_logging()
    ensure_tables()
    er = _settings_module()
    cfg = load_config()
    now = datetime.now(timezone.utc)
    period_from = now - timedelta(days=int(days or cfg["settings"]["lookback_days"]))

    with SessionLocal() as db:
        if not dry_run:
            from .stories import consolidate_stories
            consolidate_stories(db, cfg)
            refresh_triggers(db, cfg)
        report = build_report(db, cfg, period_from, now, only_unpublished=True)
        count, triggers = report["articleCount"], report["triggerCount"]
        title = newsletter_title(now, triggers)
        logger.info("NEWSLETTER (%s%s): %d new article(s), %d trigger event(s) since the last issue",
                    source, ", preview" if preview else ", dry run" if dry_run else "", count, triggers)

        if dry_run:
            return {"status": "dry_run", "title": title, "articleCount": count, "triggerCount": triggers,
                    "articles": [f"[{a['riskId']}{' TRIGGER' if a['isTriggerEvent'] else ''}] {a['title']}"
                                 for g in report["groups"] for a in g["articles"]]}

        if count == 0 and getattr(er, "NO_SIGNAL_MODE", "note") == "skip":
            logger.info("No new emerging-risk signals - newsletter skipped (NO_SIGNAL_MODE = 'skip')")
            return {"status": "skipped", "reason": "no new emerging-risk signals", "title": title}

        if count and getattr(er, "AI_EXECUTIVE_SUMMARY", True):
            ai_text = ai_executive_summary(report)
            if ai_text:
                report["executiveSummary"] = ai_text

        issue = db.query(EmergingRiskNewsletter).count() + 1
        out_dir = BACKEND_ROOT / getattr(er, "NEWSLETTER_OUTPUT_DIR", "app/reports/emerging_risk")
        path = _newsletter_path(out_dir, now, preview)
        logo = getattr(er, "LOGO_PATH", "") or ""
        if logo and not Path(logo).is_absolute():
            logo = str(BACKEND_ROOT / logo)
        render_newsletter_pdf(
            report, path, issue, now,
            org=getattr(er, "ORGANISATION_NAME", "MTN Ghana"),
            title=getattr(er, "NEWSLETTER_TITLE", "Emerging Risks"),
            doc_title=title,
            classification=getattr(er, "CLASSIFICATION_LABEL", "Internal"),
            page_url=getattr(er, "EMERGING_RISK_PAGE_URL", ""),
            logo_path=logo,
        )
        logger.info("Newsletter written: %s", path)

        result = {"status": "preview" if preview else "created", "title": title, "file": str(path),
                  "issue": issue, "articleCount": count, "triggerCount": triggers}
        if not preview:
            letter = EmergingRiskNewsletter(
                issue_number=issue, period_from=period_from, period_to=now,
                file_path=str(path.relative_to(BACKEND_ROOT)), article_count=count, trigger_count=triggers,
                executive_summary=report["executiveSummary"], created_by=created_by or source,
            )
            db.add(letter)
            db.flush()
            ids = [a["id"] for g in report["groups"] for a in g["articles"]]
            if ids:
                db.query(EmergingRiskArticle).filter(EmergingRiskArticle.id.in_(ids)) \
                    .update({EmergingRiskArticle.newsletter_id: letter.id}, synchronize_session=False)
            db.commit()
            result["newsletterId"] = letter.id
            logger.info("Issue %d recorded: %d article(s) marked as published", issue, len(ids))

    if not preview:
        refresh_excel("after newsletter")

    if open_file:
        webbrowser.open(path.resolve().as_uri())
    return result
