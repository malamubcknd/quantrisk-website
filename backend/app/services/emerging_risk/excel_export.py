"""
EXCEL COPY of all Emerging Risk data (current + historic), one readable workbook.

Sheets (each holds ONE filterable Excel table; data is deliberately NOT normalised, so every
row can be read on its own):
  Read me               what each sheet is + key terms
  Current status        the 8 risk areas this period: baseline next to the news signal
  All articles          THE BIG TABLE - every article ever kept (main stories and same-story
                        duplicates), its risk label, analysis, trigger, and the newsletter issue it went into
  Newsletters           every issue: period, counts, executive summary, the articles in it
  Weekly trend history  per week x risk area: stories, reports and trigger events
  Scan runs             every scan / newsletter run with its counts and errors
  Risk register         the configured areas, ratings, Google News queries and trigger events

write_database_workbook()  -> rewrites backend/app/reports/emerging_risk/Emerging_Risk_Database.xlsx
build_workbook_bytes()     -> the same workbook in memory (download from the page)
"""
from __future__ import annotations

import io
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from .config import areas_by_id, badge, load_config
from .report import KEY_TERMS, build_report
from .trends import TREND_LABEL, TREND_SYMBOL, article_date, aware

BACKEND_ROOT = Path(__file__).resolve().parents[3]
WORKBOOK_NAME = "Emerging_Risk_Database.xlsx"

HEADER_FILL = PatternFill("solid", fgColor="111111")
HEADER_FONT = Font(bold=True, color="FFCC00")
TITLE_FONT = Font(bold=True, size=16)
WRAP = Alignment(wrap_text=True, vertical="top")
TOP = Alignment(vertical="top")
IMPLICATION_TYPES = ("revenue", "operational", "regulatory", "reputational", "customer", "security")


def _clean(value: Any) -> Any:
    """Excel-safe value: naive UTC datetimes, no illegal control characters."""
    if isinstance(value, datetime):
        return aware(value).astimezone(timezone.utc).replace(tzinfo=None)
    if isinstance(value, str):
        return ILLEGAL_CHARACTERS_RE.sub("", value)[:32000]
    return value


def _add_table(ws, name: str, headers: list[str], rows: Iterable[list], start_row: int = 1,
               widths: Optional[dict[str, int]] = None, wrap: Iterable[str] = ()) -> None:
    """Write headers + rows as an Excel table with MTN header colours, filters and frozen header."""
    wrap = set(wrap)
    widths = widths or {}
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=start_row, column=c, value=h)
        cell.fill, cell.font, cell.alignment = HEADER_FILL, HEADER_FONT, Alignment(wrap_text=True, vertical="center")
    r = start_row
    for r, row in enumerate(rows, start_row + 1):
        for c, value in enumerate(row, 1):
            cell = ws.cell(row=r, column=c, value=_clean(value))
            cell.alignment = WRAP if headers[c - 1] in wrap else TOP
            if isinstance(value, datetime):
                cell.number_format = "dd mmm yyyy hh:mm"
    if r == start_row:          # empty table: Excel needs at least one data row
        r = start_row + 1
        ws.cell(row=r, column=1, value="(no data yet)")
    ref = f"A{start_row}:{get_column_letter(len(headers))}{r}"
    table = Table(displayName=name, ref=ref)
    table.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True)
    ws.add_table(table)
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)
    for c, h in enumerate(headers, 1):
        ws.column_dimensions[get_column_letter(c)].width = widths.get(h, 14 if len(h) < 14 else min(len(h) + 2, 30))
    ws.row_dimensions[start_row].height = 30


def _yes(flag: Any) -> str:
    return "Yes" if flag else "No"


def build_workbook(db=None) -> Workbook:
    from app.models.database import SessionLocal
    from app.models.emerging_risk import (EmergingRiskArticle, EmergingRiskNewsletter, EmergingRiskRun,
                                          ensure_tables)

    ensure_tables()
    cfg = load_config()
    areas = areas_by_id(cfg)
    own_session = db is None
    db = db or SessionLocal()
    try:
        articles = db.query(EmergingRiskArticle).all()
        letters = db.query(EmergingRiskNewsletter).order_by(EmergingRiskNewsletter.issue_number).all()
        runs = db.query(EmergingRiskRun).order_by(EmergingRiskRun.started_at.desc()).all()
        report = build_report(db, cfg)
    finally:
        if own_session:
            db.close()

    by_id = {a.id: a for a in articles}
    letter_by_id = {n.id: n for n in letters}
    dupes_of: dict[str, list] = {}
    for a in articles:
        if a.duplicate_of:
            dupes_of.setdefault(a.duplicate_of, []).append(a)
    now = datetime.now(timezone.utc)
    period_from = datetime.fromisoformat(report["period"]["from"])

    wb = Workbook()

    # ── Read me ──────────────────────────────────────────────────────────────
    ws = wb.active
    ws.title = "Read me"
    ws["A1"] = "MTN Ghana – Emerging Risk database (Excel copy)"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"Generated {now.strftime('%d %b %Y %H:%M')} UTC. Rewritten automatically after every scan and newsletter."
    ws["A3"] = "Read-only copy: changes made here are not saved back. Edit risk areas in backend/app/config/emerging_risks.json."
    sheets = [
        ("Current status", "The 8 emerging risk areas for the current period: baseline rating/velocity next to the news signal."),
        ("All articles", "Every article ever kept - main stories and same-story duplicates - with its risk label, "
                         "analysis, trigger event and the newsletter issue it appeared in. Use the filters."),
        ("Newsletters", "Every PDF issue: period, counts, executive summary and the list of articles in it."),
        ("Weekly trend history", "Per week and risk area: separate stories, total reports and trigger events."),
        ("Scan runs", "Every Google News scan and newsletter run with its counts and any errors."),
        ("Risk register", "The configured risk areas, baseline ratings, Google News queries and trigger events."),
    ]
    _add_table(ws, "SheetGuide", ["Sheet", "What it contains"], [list(x) for x in sheets], start_row=5,
               widths={"Sheet": 24, "What it contains": 110}, wrap={"What it contains"})
    kt_start = 5 + len(sheets) + 3
    ws.cell(row=kt_start - 1, column=1, value="Key terms").font = Font(bold=True, size=13)
    _add_table(ws, "KeyTerms", ["Term", "What it means"], [[t, d] for t, d in KEY_TERMS], start_row=kt_start,
               widths={"Term": 24, "What it means": 110}, wrap={"What it means"})
    ws.freeze_panes = None

    # ── Current status ───────────────────────────────────────────────────────
    ws = wb.create_sheet("Current status")
    ws["A1"] = f"Current status – {report['period']['label']}"
    ws["A1"].font = TITLE_FONT
    last_scan = next((r for r in runs if r.kind == "scan" and r.status != "skipped"), None)
    last_letter = letters[-1] if letters else None
    ws["A2"] = (f"Last scan: {aware(last_scan.started_at).strftime('%d %b %Y %H:%M') + ' UTC (' + last_scan.status + ')' if last_scan else 'none yet'}"
                f"   ·   Last newsletter: {('Issue ' + str(last_letter.issue_number) + ', ' + aware(last_letter.created_at).strftime('%d %b %Y')) if last_letter else 'none yet'}")
    waiting_by_area: dict[str, int] = {}
    latest_by_area: dict[str, Any] = {}
    for a in articles:
        if a.duplicate_of:
            continue
        when = article_date(a)
        if not a.newsletter_id and when >= period_from:
            waiting_by_area[a.risk_id] = waiting_by_area.get(a.risk_id, 0) + 1
        if a.risk_id not in latest_by_area or when > article_date(latest_by_area[a.risk_id]):
            latest_by_area[a.risk_id] = a
    rows = []
    for r in report["dashboard"]:
        latest = latest_by_area.get(r["id"])
        rows.append([
            r["id"], r["name"], r["short_label"], r["key_concerns"], r["baseline_rating"], r["baseline_velocity"],
            TREND_LABEL.get(r["baseline_trend"], r["baseline_trend"]),
            f"{TREND_SYMBOL[r['signal_trend']]} {r['signal_label']}", r["suggested_velocity"] or "–",
            _yes(r["suggested_velocity"] and r["suggested_velocity"] != r["baseline_velocity"]),
            r["article_count"], r["trigger_count"], r["previous_article_count"], r["previous_trigger_count"],
            waiting_by_area.get(r["id"], 0),
            article_date(latest) if latest else None, latest.title if latest else "",
        ])
    _add_table(ws, "CurrentStatus", [
        "Risk ID", "Risk area", "Short label", "Key concerns", "Baseline rating", "Baseline velocity",
        "Register trend", "News signal (this period)", "Suggested velocity", "Suggested differs from baseline?",
        "Stories this period", "Trigger events this period", "Stories previous period", "Trigger events previous period",
        "Waiting for next newsletter", "Latest article date", "Latest headline",
    ], rows, start_row=4, widths={"Risk area": 34, "Key concerns": 50, "Latest headline": 60, "Latest article date": 18},
        wrap={"Risk area", "Key concerns", "Latest headline"})

    # ── All articles (the big table) ─────────────────────────────────────────
    ws = wb.create_sheet("All articles")
    rows = []
    for a in sorted(articles, key=lambda x: article_date(x), reverse=True):
        area = areas.get(a.risk_id)
        main = by_id.get(a.duplicate_of) if a.duplicate_of else a
        letter = letter_by_id.get(main.newsletter_id) if main and main.newsletter_id else None
        imps = {t: [] for t in IMPLICATION_TYPES}
        for imp in a.implications or []:
            if isinstance(imp, dict) and imp.get("type") in imps:
                imps[imp["type"]].append(imp.get("text", ""))
        acts = list(a.actions or []) + ["", "", ""]
        others = dupes_of.get(a.id, [])
        if letter:
            nl_status = f"In issue {letter.issue_number}"
        elif article_date(main or a) >= period_from:
            nl_status = "Waiting for next issue"
        else:
            nl_status = "Not published (older than the newsletter period)"
        rows.append([
            a.id, "Duplicate (same story, other outlet)" if a.duplicate_of else "Main story",
            main.id if a.duplicate_of and main else "", main.title if a.duplicate_of and main else "",
            a.risk_id, area["name"] if area else "(area removed from config)", badge(area) if area else a.risk_id,
            area["baseline_rating"] if area else "", area["baseline_velocity"] if area else "",
            a.published_at, a.scanned_at, a.source, a.title, a.url, round(a.relevance or 0),
            _yes(a.is_trigger_event), a.matched_trigger_id or "", a.matched_trigger or "",
            a.summary, a.scenario,
            *["\n".join(imps[t]) for t in IMPLICATION_TYPES],
            acts[0], acts[1], acts[2],
            len(others), ", ".join(sorted({o.source or "?" for o in others})),
            nl_status, letter.issue_number if letter else None, letter.created_at if letter else None,
            Path(letter.file_path).name if letter else "",
            a.query, a.query_risk_id, a.ai_model,
        ])
    _add_table(ws, "AllArticles", [
        "Article ID", "Story status", "Main article ID", "Main article title",
        "Risk ID", "Risk area", "Risk label", "Baseline rating", "Baseline velocity",
        "Published (UTC)", "Found by scan (UTC)", "Source", "Title", "URL", "Relevance (0-100)",
        "Trigger event", "Trigger ID", "Trigger",
        "Summary", "Risk scenario",
        "Revenue implication", "Operational implication", "Regulatory implication",
        "Reputational implication", "Customer implication", "Security implication",
        "Action 1", "Action 2", "Action 3",
        "Also reported by (count)", "Also reported by (sources)",
        "Newsletter status", "Newsletter issue", "Newsletter date", "Newsletter file",
        "Google News query", "Query risk area", "AI model",
    ], rows, widths={
        "Article ID": 12, "Main article ID": 12, "Main article title": 40, "Risk area": 30, "Risk label": 24,
        "Published (UTC)": 18, "Found by scan (UTC)": 18, "Source": 20, "Title": 60, "URL": 40,
        "Trigger": 34, "Summary": 60, "Risk scenario": 60,
        "Revenue implication": 40, "Operational implication": 40, "Regulatory implication": 40,
        "Reputational implication": 40, "Customer implication": 40, "Security implication": 40,
        "Action 1": 40, "Action 2": 40, "Action 3": 40, "Also reported by (sources)": 34,
        "Newsletter status": 24, "Newsletter date": 18, "Newsletter file": 32, "Google News query": 34,
    }, wrap={"Title", "Summary", "Risk scenario", "Main article title", "Trigger", "Revenue implication",
             "Operational implication", "Regulatory implication", "Reputational implication",
             "Customer implication", "Security implication", "Action 1", "Action 2", "Action 3"})

    # ── Newsletters ──────────────────────────────────────────────────────────
    ws = wb.create_sheet("Newsletters")
    rows = []
    for n in sorted(letters, key=lambda x: x.issue_number, reverse=True):
        members = [a for a in articles if a.newsletter_id == n.id]
        members.sort(key=lambda a: (a.risk_id, not a.is_trigger_event))
        listing = "\n".join(f"[{a.risk_id}{' · TRIGGER' if a.is_trigger_event else ''}] {a.title}" for a in members)
        areas_in = ", ".join(sorted({a.risk_id for a in members}))
        rows.append([n.issue_number, n.created_at, n.period_from, n.period_to, n.article_count, n.trigger_count,
                     areas_in, Path(n.file_path).name, _yes((BACKEND_ROOT / n.file_path).exists()),
                     n.created_by, n.executive_summary, listing])
    _add_table(ws, "Newsletters", [
        "Issue", "Created (UTC)", "Period from", "Period to", "Articles", "Trigger events", "Risk areas covered",
        "PDF file", "PDF still on server", "Created by", "Executive summary", "Articles in this issue",
    ], rows, widths={"Created (UTC)": 18, "Period from": 18, "Period to": 18, "Risk areas covered": 22,
                     "PDF file": 34, "Executive summary": 80, "Articles in this issue": 90},
        wrap={"Executive summary", "Articles in this issue"})

    # ── Weekly trend history ─────────────────────────────────────────────────
    ws = wb.create_sheet("Weekly trend history")
    rows = []
    if articles:
        first = min(article_date(a) for a in articles)
        week = (first - timedelta(days=first.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        while week <= now:
            end = week + timedelta(days=7)
            for area in cfg["risk_areas"]:
                in_week = [a for a in articles if a.risk_id == area["id"] and week <= article_date(a) < end]
                stories = [a for a in in_week if not a.duplicate_of]
                rows.append([week, (end - timedelta(days=1)), area["id"], area["name"], area["baseline_rating"],
                             area["baseline_velocity"], len(stories), len(in_week),
                             sum(1 for a in stories if a.is_trigger_event)])
            week = end
    rows.reverse()
    _add_table(ws, "WeeklyTrend", [
        "Week starting", "Week ending", "Risk ID", "Risk area", "Baseline rating (current)",
        "Baseline velocity (current)", "Stories", "Reports incl. same-story duplicates", "Trigger events",
    ], rows, widths={"Week starting": 16, "Week ending": 16, "Risk area": 40})
    for row in ws.iter_rows(min_row=2, max_col=2):
        for cell in row:
            if isinstance(cell.value, datetime):
                cell.number_format = "dd mmm yyyy"

    # ── Scan runs ────────────────────────────────────────────────────────────
    ws = wb.create_sheet("Scan runs")
    count_keys = ["queries", "query_errors", "fetched", "too_old", "undated", "duplicate_url", "duplicate_title",
                  "previously_rejected", "not_about_ghana", "new_candidates", "kept", "discarded", "ai_failed", "deferred",
                  "trigger_events", "same_story_duplicates"]
    rows = []
    for r in runs:
        c = r.counts or {}
        dur = None
        if r.finished_at and r.started_at:
            dur = round((aware(r.finished_at) - aware(r.started_at)).total_seconds() / 60, 1)
        reasons = c.get("discard_reasons") or {}
        rows.append([r.started_at, r.finished_at, dur, r.kind, r.source, r.status, r.error or "",
                     *[c.get(k) for k in count_keys],
                     "; ".join(f"{k}: {v}" for k, v in reasons.items()) if isinstance(reasons, dict) else ""])
    _add_table(ws, "ScanRuns", [
        "Started (UTC)", "Finished (UTC)", "Minutes", "Kind", "Started by", "Status", "Error",
        "Queries", "Query errors", "Results fetched", "Too old", "Undated", "Duplicate URL", "Duplicate title",
        "Previously rejected", "Not about Ghana", "New candidates", "Kept", "Discarded", "AI failures", "Deferred to next scan",
        "Trigger events", "Same-story duplicates", "Discard reasons",
    ], rows, widths={"Started (UTC)": 18, "Finished (UTC)": 18, "Error": 40, "Discard reasons": 50},
        wrap={"Error", "Discard reasons"})

    # ── Risk register (config) ───────────────────────────────────────────────
    ws = wb.create_sheet("Risk register")
    rows = []
    for area in cfg["risk_areas"]:
        queries = "\n".join(f"{q['q']} ({q.get('region', 'GH')})" for q in area["queries"])
        for t in area.get("triggers") or [{"id": "", "label": "", "phrases": [], "context": []}]:
            rows.append([area["id"], area["name"], area.get("short_label"), area["baseline_rating"],
                         area["baseline_velocity"], TREND_LABEL.get(area["baseline_trend"], area["baseline_trend"]),
                         area.get("key_concerns"), area.get("ai_guidance"), queries,
                         t["id"], t["label"], ", ".join(t.get("phrases") or []), ", ".join(t.get("context") or [])])
    _add_table(ws, "RiskRegister", [
        "Risk ID", "Risk area", "Short label", "Baseline rating", "Baseline velocity", "Register trend",
        "Key concerns", "AI scope guidance", "Google News queries", "Trigger ID", "Trigger event",
        "Trigger phrases (any)", "Must also mention (any)",
    ], rows, widths={"Risk area": 32, "Key concerns": 45, "AI scope guidance": 50, "Google News queries": 45,
                     "Trigger event": 40, "Trigger phrases (any)": 40, "Must also mention (any)": 35},
        wrap={"Risk area", "Key concerns", "AI scope guidance", "Google News queries", "Trigger event",
              "Trigger phrases (any)", "Must also mention (any)"})
    return wb


def build_workbook_bytes() -> bytes:
    buf = io.BytesIO()
    build_workbook().save(buf)
    return buf.getvalue()


def database_workbook_path() -> Path:
    try:
        from app.config import emerging_risk_config as er
        out = getattr(er, "NEWSLETTER_OUTPUT_DIR", "app/reports/emerging_risk")
    except Exception:  # noqa: BLE001
        out = "app/reports/emerging_risk"
    return BACKEND_ROOT / out / WORKBOOK_NAME


def write_database_workbook(path: Optional[Path] = None) -> Path:
    """Rewrite the Excel copy (raises PermissionError when the file is open in Excel on Windows)."""
    path = Path(path or database_workbook_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp.xlsx")
    build_workbook().save(tmp)
    try:
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return path
