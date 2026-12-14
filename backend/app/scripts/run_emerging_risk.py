"""
================================================================================
MTN QuantRisk - EMERGING RISK (manual / scheduled runs)
================================================================================
Run from the backend folder:

  python -m app.scripts.run_emerging_risk scan                 # Google News -> AI labelling -> store
  python -m app.scripts.run_emerging_risk scan --dry-run       # fetch + de-duplicate only (no AI, nothing stored)
  python -m app.scripts.run_emerging_risk scan --area ER7      # one risk area only
  python -m app.scripts.run_emerging_risk scan --max-ai 10     # quick test: at most 10 AI calls

  python -m app.scripts.run_emerging_risk newsletter --preview # PDF *_PREVIEW.pdf, nothing marked (repeatable)
  python -m app.scripts.run_emerging_risk newsletter --dry-run # list what would go into the next issue
  python -m app.scripts.run_emerging_risk newsletter           # create the issue + mark its articles as published

  python -m app.scripts.run_emerging_risk all                  # scan, then create the newsletter

  python -m app.scripts.run_emerging_risk excel                # rewrite the Excel copy of all data
  python -m app.scripts.run_emerging_risk dedupe               # link same-story articles now

The API server also scans automatically every SCAN_INTERVAL_MINUTES
(app/config/emerging_risk_config.py). The newsletter is only created when you run it,
the same way the news digest is sent.
================================================================================
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    handlers=[logging.StreamHandler(sys.stdout)])


def _print(title: str, result: dict) -> None:
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)
    for key, value in result.items():
        if isinstance(value, list):
            print(f"  {key}:")
            for item in value[:50]:
                print(f"    - {json.dumps(item, ensure_ascii=False) if isinstance(item, dict) else item}")
        elif isinstance(value, dict):
            print(f"  {key}: " + ", ".join(f"{k}={v}" for k, v in value.items()))
        else:
            print(f"  {key}: {value}")
    print("=" * 80 + "\n")


def main() -> int:
    from app.services.emerging_risk.config import EmergingRiskConfigError
    from app.services.emerging_risk.pipeline import LOG_FILE, run_newsletter, run_scan

    parser = argparse.ArgumentParser(description="MTN QuantRisk Emerging Risk pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Scan Google News and label articles with the AI")
    p_scan.add_argument("--dry-run", action="store_true", help="Fetch + de-duplicate only; no AI, nothing stored")
    p_scan.add_argument("--area", help="Only scan one risk area, e.g. ER7")
    p_scan.add_argument("--days", type=int, help="Look-back window (default: lookback_days in the config)")
    p_scan.add_argument("--max-ai", type=int, help="Max articles sent to the AI this run (default: max_ai_calls_per_scan)")

    p_news = sub.add_parser("newsletter", help="Create the PDF newsletter")
    p_news.add_argument("--preview", action="store_true", help="Create *_PREVIEW.pdf and open it; nothing is marked")
    p_news.add_argument("--dry-run", action="store_true", help="Only list what would be included")
    p_news.add_argument("--days", type=int, help="Period length (default: lookback_days in the config)")

    p_all = sub.add_parser("all", help="Scan, then create the newsletter")
    p_all.add_argument("--preview", action="store_true", help="Newsletter as preview only")

    sub.add_parser("excel", help="Rewrite the Excel copy (app/reports/emerging_risk/Emerging_Risk_Database.xlsx)")
    sub.add_parser("dedupe", help="Link articles that report the same story (also runs after every scan)")

    args = parser.parse_args()
    try:
        if args.command in ("scan", "all"):
            result = run_scan(source="manual script", days=getattr(args, "days", None),
                              only_area=getattr(args, "area", None), dry_run=getattr(args, "dry_run", False),
                              max_ai=getattr(args, "max_ai", None))
            _print("EMERGING RISK - SCAN", result)
        if args.command in ("newsletter", "all"):
            result = run_newsletter(preview=args.preview, dry_run=getattr(args, "dry_run", False),
                                    source="manual script", days=getattr(args, "days", None),
                                    open_file=args.preview)
            _print("EMERGING RISK - NEWSLETTER", result)
        if args.command == "dedupe":
            from app.models.database import SessionLocal
            from app.models.emerging_risk import ensure_tables
            from app.services.emerging_risk.config import load_config
            from app.services.emerging_risk.pipeline import refresh_excel, refresh_triggers, setup_logging
            from app.services.emerging_risk.stories import consolidate_stories
            setup_logging()
            ensure_tables()
            cfg = load_config()
            with SessionLocal() as db:
                result = consolidate_stories(db, cfg)
                result["triggers_updated"] = refresh_triggers(db, cfg)
            refresh_excel("after dedupe")
            _print("EMERGING RISK - SAME-STORY CHECK", result)
        if args.command == "excel":
            from app.services.emerging_risk.excel_export import write_database_workbook
            try:
                _print("EMERGING RISK - EXCEL COPY", {"file": str(write_database_workbook())})
            except PermissionError:
                print("\nThe Excel file is open - close it in Excel and run this again.\n")
                return 1
    except EmergingRiskConfigError as exc:
        print(f"\nCONFIG ERROR: {exc}\nFix app/config/emerging_risks.json and run again.\n")
        return 2
    print(f"Log: {LOG_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
