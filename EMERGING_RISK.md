# Emerging Risk

A separate module that tracks news against MTN Ghana's 8 emerging risk areas. It shows the results on the **Emerging Risk** page and publishes them as an MTN-themed **PDF newsletter**. It doesn't change anything in the News Feed, its scraper, its rules or its emails.

## How it works

| Step | What happens | Code (`backend/app/services/emerging_risk/`) |
|---|---|---|
| 1. Scan | Google News RSS searches for every risk area, last 7 days only. **Ghana filter:** a result is only kept if its headline or snippet mentions Ghana (a word from `ghana_keywords`, e.g. Ghana, Accra, BoG, NCA, cedi, GH¢) or its publisher is a Ghanaian outlet (`ghana_sources`, e.g. GhanaWeb, 3News, MyJoyOnline). Nigerian and purely global news is dropped before the AI sees it. Duplicates are removed by URL and by near-identical title, including against articles already stored | `scanner.py` |
| 2. Trigger events | Each article is checked against its area's trigger events. **Only the configured phrases decide.** The AI doesn't flag triggers, because in testing it flagged most ordinary articles | `triggers.py` |
| 3–6. Analyse | One AI call per article. It picks exactly **one** risk area (ER1–ER8), a relevance score from 0 to 100, a summary, a scenario for MTN Ghana, tagged implications and 1–3 actions. **Articles scoring below the threshold (60) are discarded.** Only labelled articles are ever stored | `analysis.py` |
| Same story | Articles in the same risk area are compared (see "No repeated stories" below) | `stories.py` |
| 7. Trend | For each area, this period's signal is compared with the previous period: ↑ upward, ⇔ no change, ↓ downward, ● new. A suggested velocity is shown next to the **baseline**, which is never changed automatically | `trends.py` |
| 8. Report | The same data feeds the page and the PDF | `report.py`, `pdf_newsletter.py` |

**No repeated stories.** Articles are checked in three ways:
- **Same link (URL):** it's never stored twice.
- **Same headline:** a near-identical title is dropped before analysis.
- **Same story, different outlet and wording:** after the AI labels an article, its title and summary words are compared with every stored report in the same risk area over the last 14 days.
  - Clear matches are linked automatically.
  - Borderline matches are sent to the AI with the question "same underlying event?"
  - Duplicates stay in the database but appear only under the first report, as "Also reported by (n)".
  - Duplicates never count twice in the trends and never appear in a later newsletter.
  - The settings `same_story_auto`, `same_story_check`, `same_story_window_days` and `max_same_story_ai_checks` control this.

**Schedule.** This works the same way as the news digest:
- **Scan:** the API server scans automatically every 6 hours (`SCAN_INTERVAL_MINUTES`). The first scan runs 3 minutes after the server starts. You can also click **Scan now** on the page.
- **Newsletter:** it is created only when you run the script below. Every article in an issue is marked with that issue's ID, so the next issue never repeats it.

**AI.** The module uses the same AI connection as the News Feed (`HF_TOKEN` in `backend/.env`). If the AI is down, nothing is stored unlabelled. The articles are simply picked up again by the next scan.

**Skipped search results.** A Google News search matches keywords, not meaning, so some results aren't about our risks at all. For example, "cloud outage" can return weather news. The AI rejects these. To avoid paying for the same rejection again, only a fingerprint of the URL is kept for 30 days. It holds no title or text and is never shown.

## Running it by hand (from `backend/`)

```bash
python -m app.scripts.run_emerging_risk scan --dry-run        # fetch + de-duplicate only: no AI, nothing stored
python -m app.scripts.run_emerging_risk scan --max-ai 10      # quick test with at most 10 AI calls
python -m app.scripts.run_emerging_risk scan --area ER7       # one risk area
python -m app.scripts.run_emerging_risk scan                  # full scan

python -m app.scripts.run_emerging_risk newsletter --dry-run  # list what the next issue would contain
python -m app.scripts.run_emerging_risk newsletter --preview  # creates Emerging_Risks_<DDMONYYYY_HHMM>_PREVIEW.pdf and opens it; nothing is marked
python -m app.scripts.run_emerging_risk newsletter            # creates the issue and marks its articles as published

python -m app.scripts.run_emerging_risk all                   # scan, then newsletter
python -m app.scripts.run_emerging_risk excel                 # rewrite the Excel copy
python -m app.scripts.run_emerging_risk dedupe                # link same-story articles now (also runs after each scan)
```

- **Where the PDFs go:** `backend/app/reports/emerging_risk/`. Past issues can also be downloaded from the Emerging Risk page.
- **Excel copy of all data:** `backend/app/reports/emerging_risk/Emerging_Risk_Database.xlsx`. It's rewritten after every scan and newsletter. You can also use **Download Excel** on the page, or run `python -m app.scripts.run_emerging_risk excel`. Its sheets:
  - Read me / Key terms
  - Current status
  - **All articles**: the one big table, holding every article including duplicates, with its analysis, trigger and newsletter issue
  - Newsletters
  - Weekly trend history
  - Scan runs
  - Risk register
  
  If the file is open in Excel, it can't be rewritten. Close it, and the next run updates it.
- **Key terms:** the PDF, the page and the Excel file all explain the terms used (ER codes, baseline rating, velocity, signal trend, trigger event and so on). The wording is in `KEY_TERMS` in `report.py`.
- **Log:** `backend/app/logs/emerging_risk.log` records every kept and discarded article, AI failures, and counts per run.
- **First install:** run `pip install "reportlab>=4.0,<4.3"` once. It's the PDF library and is listed in `backend/requirements.txt`.

## Editing risk areas, ratings, keywords and triggers

Everything lives in **`backend/app/config/emerging_risks.json`**. Changes apply on the next scan or page load; no restart is needed.

```jsonc
{
  "id": "ER7",                          // keep IDs unique; used on badges ("ER7 · e-Cedi")
  "name": "Introduction of e-Cedi by Bank of Ghana",
  "short_label": "e-Cedi",
  "baseline_rating": "High",            // Low | Medium | High | Critical (official register rating)
  "baseline_velocity": "Fast",          // Fast (< 9 months) | Moderate (9–24 months)
  "baseline_trend": "new",              // upward | no_change | downward | new (register legend)
  "key_concerns": "e-Cedi threatening market share and revenue ...",
  "ai_guidance": "Only the e-Cedi / CBDC and Bank of Ghana rules ...",   // scope the AI must respect
  "queries": [
    {"q": "eCedi Bank of Ghana", "region": "GH"},      // GH = Ghana edition of Google News
    {"q": "CBDC Africa mobile money impact", "region": "GLOBAL"}
  ],
  "triggers": [
    {"id": "ER7-T1", "label": "BoG announces e-Cedi launch date or roll-out phase",
     "phrases": ["launch", "roll out", "pilot"],   // ANY of these words/phrases ...
     "context": ["ecedi", "e-cedi", "digital cedi"]} // ... AND (if given) ANY of these
  ]
}
```

- **Change a rating:** edit `baseline_rating`, `baseline_velocity` or `baseline_trend`. The system only displays these values and never overwrites them.
- **Add a search:** add an entry to `queries`. Google News search syntax works, e.g. `OR`, `"exact phrase"` and `-exclude`.
- **Add a trigger:** add an entry to `triggers` with a unique `id`. The AI may also flag a trigger, but only one that is listed here for the same area.
- **Add or remove a risk area:** add or delete an object in `risk_areas`. Articles stored under a removed area are no longer shown.
- **Tuning settings** (in the `settings` block):

| Setting | Default | What it controls |
|---|---|---|
| `lookback_days` | 7 | Scan window and report period |
| `relevance_threshold` | 60 | Minimum AI relevance score to keep an article |
| `max_ai_calls_per_scan` | 80 | Cost control. Extra articles wait for the next scan |
| `max_results_per_query` | 25 | Results taken from each Google News search |
| `query_delay_seconds` | 1.5 | Pause between searches, to avoid Google's rate limit |
| `title_similarity_threshold` | 0.9 | How similar two titles must be to count as duplicates |
| `trend_upward_pct`, `trend_downward_pct`, `trend_min_change` | 25, 25, 2 | When the signal counts as upward or downward |
| `trigger_weight` | 2 | How much one trigger event counts towards the trend score |
| `fast_velocity_min_articles` | 3 | Minimum articles for a suggested "Fast" velocity |
| `ghana_keywords` | Ghana, Accra, BoG, NCA, cedi, GH¢, … | Ghana filter: whole words that count as "about Ghana" in a headline or snippet |
| `ghana_sources` | ghana, 3news, citinewsroom, myjoyonline, … | Ghana filter: a publisher whose name contains one of these counts as Ghanaian. Empty both lists to switch the filter off |

If the JSON is invalid, the page and the script say which line is wrong.

**PDF layout.** Each risk area has its own colour (`AREA_COLORS` in `pdf_newsletter.py`). Every story card has the same bands: header, title with a blue **Read the full article →** button, *What happened* next to *What it could mean for MTN Ghana*, implications, *What we should do*, and other outlets that reported the same story. A long card that continues on the next page repeats its header and title. PDF names carry the date and time (`Emerging_Risks_15DEC2026_1423.pdf`), so nothing is overwritten.

**Newsletter settings** are in `backend/app/config/emerging_risk_config.py`:
- `NO_SIGNAL_MODE`: `"note"` creates a short "no significant signals" PDF when nothing is new; `"skip"` creates nothing.
- `AI_EXECUTIVE_SUMMARY`: whether the AI writes the executive summary.
- `EMERGING_RISK_PAGE_URL`: the link printed in the PDF.
- Also: output folder, title, classification label, an optional `LOGO_PATH`, and `SCAN_INTERVAL_MINUTES`.

## Files

- **New, backend:**
  - `app/config/emerging_risks.json`
  - `app/config/emerging_risk_config.py`
  - `app/models/emerging_risk.py` (creates its own 4 tables)
  - `app/services/emerging_risk/*`
  - `app/api/emerging_risk_routes.py`
  - `app/scripts/run_emerging_risk.py`
- **New, frontend:**
  - `app/(app)/emerging-risk/page.tsx`
  - `lib/emergingRisk.ts`
- **Existing files with small additions:**
  - `backend/app/main.py`: registers the router and adds the `emerging_risk_scan` job.
  - `backend/requirements.txt`: adds `reportlab`.
  - `frontend/components/shell/Sidebar.tsx`: adds the nav link.
  - `frontend/lib/auth.ts`: lets the `risk` role open `/emerging-risk`.
