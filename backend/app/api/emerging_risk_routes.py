"""
Emerging Risk API (separate from the news feed routes).

GET  /api/emerging-risk/config                 risk areas + legends from emerging_risks.json
GET  /api/emerging-risk/report                 dashboard + articles  (?risk_id=ER7&triggers_only=true&date_from=&date_to=)
GET  /api/emerging-risk/status                 last scan, last newsletter, articles waiting for the next issue
POST /api/emerging-risk/scan                   start a scan in the background
GET  /api/emerging-risk/newsletters            past PDF issues
GET  /api/emerging-risk/newsletters/{id}/pdf   download one issue
GET  /api/emerging-risk/export.xlsx            Excel copy of all Emerging Risk data (current + historic)
"""
from __future__ import annotations

import threading
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

router = APIRouter(prefix="/api/emerging-risk", tags=["emerging-risk"])

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _cfg():
    from app.services.emerging_risk.config import EmergingRiskConfigError, load_config
    try:
        return load_config()
    except EmergingRiskConfigError as exc:
        raise HTTPException(status_code=500, detail=f"Emerging risk config error: {exc}") from exc


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).isoformat()


@router.get("/config")
def get_config():
    cfg = _cfg()
    return {
        "settings": cfg["settings"],
        "velocityLegend": cfg["velocity_legend"],
        "riskAreas": [
            {k: a.get(k) for k in ("id", "name", "short_label", "baseline_rating", "baseline_velocity",
                                    "baseline_trend", "key_concerns")}
            | {"triggers": [{"id": t["id"], "label": t["label"]} for t in a.get("triggers") or []]}
            for a in cfg["risk_areas"]
        ],
    }


@router.get("/report")
def get_report(
    risk_id: Optional[str] = None,
    triggers_only: bool = False,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
):
    from app.models.database import SessionLocal
    from app.models.emerging_risk import ensure_tables
    from app.services.emerging_risk.report import build_report, default_period

    cfg = _cfg()
    ensure_tables()
    d_from, d_to = default_period(cfg)
    start = datetime.combine(date_from, time.min, tzinfo=timezone.utc) if date_from else d_from
    end = datetime.combine(date_to, time.max, tzinfo=timezone.utc) if date_to else d_to
    if end < start:
        raise HTTPException(status_code=400, detail="date_to must be on or after date_from")
    with SessionLocal() as db:
        return build_report(db, cfg, start, end, risk_id=risk_id, triggers_only=triggers_only)


@router.get("/status")
def get_status():
    from app.models.database import SessionLocal
    from app.models.emerging_risk import (EmergingRiskArticle, EmergingRiskNewsletter, EmergingRiskRun,
                                          ensure_tables)

    cfg = _cfg()
    ensure_tables()
    cutoff = datetime.now(timezone.utc) - timedelta(days=int(cfg["settings"]["lookback_days"]))
    with SessionLocal() as db:
        scan = (db.query(EmergingRiskRun)
                .filter(EmergingRiskRun.kind == "scan", EmergingRiskRun.status != "skipped")
                .order_by(EmergingRiskRun.started_at.desc()).first())
        letter = db.query(EmergingRiskNewsletter).order_by(EmergingRiskNewsletter.created_at.desc()).first()
        waiting = 0
        for (pub, scanned) in db.query(EmergingRiskArticle.published_at, EmergingRiskArticle.scanned_at) \
                .filter(EmergingRiskArticle.newsletter_id.is_(None), EmergingRiskArticle.duplicate_of.is_(None)).all():
            when = pub or scanned
            if when is not None and (when.replace(tzinfo=timezone.utc) if when.tzinfo is None else when) >= cutoff:
                waiting += 1
        return {
            "lastScan": None if not scan else {
                "startedAt": _iso(scan.started_at), "finishedAt": _iso(scan.finished_at), "status": scan.status,
                "source": scan.source, "error": scan.error,
                "counts": {k: v for k, v in (scan.counts or {}).items() if not isinstance(v, (list, dict))},
            },
            "lastNewsletter": None if not letter else {
                "id": letter.id, "issue": letter.issue_number, "createdAt": _iso(letter.created_at),
                "articleCount": letter.article_count, "triggerCount": letter.trigger_count,
            },
            "waitingForNextIssue": waiting,
            "scanRunning": _is_running(scan),
        }


def _is_running(run) -> bool:
    """A 'running' scan older than STALE_RUN_MINUTES was interrupted (e.g. server restart)."""
    from app.services.emerging_risk.pipeline import STALE_RUN_MINUTES

    if run is None or run.status != "running" or run.started_at is None:
        return False
    started = run.started_at.replace(tzinfo=timezone.utc) if run.started_at.tzinfo is None else run.started_at
    return datetime.now(timezone.utc) - started < timedelta(minutes=STALE_RUN_MINUTES)


@router.post("/scan")
def start_scan():
    from app.services.emerging_risk.pipeline import _scan_lock, run_scan

    _cfg()  # fail fast on a broken config
    if _scan_lock.locked():
        return {"started": False, "message": "A scan is already running."}
    threading.Thread(target=run_scan, kwargs={"source": "page (Scan now)"}, daemon=True).start()
    return {"started": True, "message": "Scan started - results appear on this page as articles are analysed."}


@router.get("/newsletters")
def list_newsletters():
    from app.models.database import SessionLocal
    from app.models.emerging_risk import EmergingRiskNewsletter, ensure_tables

    ensure_tables()
    with SessionLocal() as db:
        rows = db.query(EmergingRiskNewsletter).order_by(EmergingRiskNewsletter.created_at.desc()).all()
        return [{
            "id": r.id, "issue": r.issue_number, "createdAt": _iso(r.created_at),
            "periodFrom": _iso(r.period_from), "periodTo": _iso(r.period_to),
            "articleCount": r.article_count, "triggerCount": r.trigger_count,
            "fileName": Path(r.file_path).name,
            "fileAvailable": (BACKEND_ROOT / r.file_path).exists(),
        } for r in rows]


@router.get("/newsletters/{newsletter_id}/pdf")
def download_newsletter(newsletter_id: str):
    from app.models.database import SessionLocal
    from app.models.emerging_risk import EmergingRiskNewsletter, ensure_tables

    ensure_tables()
    with SessionLocal() as db:
        row = db.get(EmergingRiskNewsletter, newsletter_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Newsletter not found")
    reports_dir = (BACKEND_ROOT / "app" / "reports").resolve()
    path = (BACKEND_ROOT / row.file_path).resolve()
    if reports_dir not in path.parents:
        raise HTTPException(status_code=400, detail="Invalid newsletter path")
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"PDF file is missing on the server: {path.name}")
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@router.get("/export.xlsx")
def export_excel():
    from app.services.emerging_risk.excel_export import WORKBOOK_NAME, build_workbook_bytes

    _cfg()
    data = build_workbook_bytes()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    name = WORKBOOK_NAME.replace(".xlsx", f"_{stamp}.xlsx")
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
