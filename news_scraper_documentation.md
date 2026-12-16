# MTN QuantRisk — News Scraper & Email Logic

How MTN QuantRisk finds news about MTN Ghana, decides what matters, and emails the right items to the right people.

> Settings quoted here are the values in the code when this document was written. Thresholds can be changed in the files named in each section. Always check the file for the current value.

---

## 1. The big picture

The process has two halves. Part A (stages 1–4) runs on its own while the API server is up. Part B (stage 5) runs when someone starts the email scripts.

```
 ┌─────────────────────────────── PART A: AUTOMATIC (while the API server runs) ───────────────────────────────┐
 │                                                                                                             │
 │  1. COLLECT            2. FILTER                 3. STORE             4. ANALYSE (per new article)          │
 │  every 15 min          ───────────               ───────────          ────────────────────────────          │
 │  41 sources       →    Nairametrics topic   →    skip URLs we    →    MTN relevance  (drop if < 0.5)        │
 │  (RSS, websites,       check                     already have         Risk category + subcategory           │
 │   Google News,         Age check (≤ 7 days)      save the rest        Sentiment (negative/neutral/positive) │
 │   GNews API)                                                          Severity & GHS impact estimate        │
 │                                                                       Alert tier (Watch/Warning/Critical)   │
 │                                                                       AI summary + "so what?" implications  │
 │                                                                                                             │
 │  AI retry job (every 10 min): articles whose AI step failed get the summary done later,                    │
 │  items about to be emailed go first.                                                                        │
 └─────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
                                                      │
                                                      ▼
 ┌─────────────────────────────── PART B: EMAIL (run when we choose) ──────────────────────────────────────────┐
 │                                                                                                             │
 │  5. SELECT & SEND                                                                                           │
 │  News digest:   every article goes through the email rules → best NEWS_TOP_N per category                   │
 │                 → consolidated email to Head of Risks (+ optional team emails per category)                 │
 │  Risk alerts:   Warning/Critical alerts through the alert rules                                             │
 │                 → consolidated alert email to Head of Risks (+ optional team list)                          │
 │  Everything emailed is recorded in a sent log, so it is never emailed twice.                               │
 └─────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

**One-line summary for a slide:** *We collect Ghanaian news every 15 minutes, keep only items from the last 7 days that are relevant to MTN Ghana, score each for risk with NLP and AI, and email only the most relevant, analysed, recent items to the Head of Risks. Each item goes out once.*

---

## 2. Stage 1 — Collecting news (where it comes from)

**Code:** `backend/app/services/scraper_service.py` → `run_scrape_and_store()`
**Schedule:** every `SCRAPE_INTERVAL_MINUTES`, 15 by default, set in `backend/.env`. The first run is at server start-up. A run can also be started with the **Scrape Now** button on the News Feed page.

There are four kinds of source:

| Type | How it works | Sources |
|---|---|---|
| **News RSS feeds** (17) | Reads each site's RSS feed (a machine-readable list of the latest articles) | JoyFM, Citi FM, Modern Ghana, GhanaWeb, Graphic Online, Ghana Business News, Pulse Ghana, TechCabal, Disrupt Africa, BBC Africa, The Africa Report, African Business, CNBC Africa, Nairametrics, plus 3 Google News searches |
| **Google News searches** | Pre-set searches limited to the last 7 days (`when:7d`) | "MTN Ghana", "Ghana telecom NCA regulation", "MoMo mobile money Ghana" |
| **Trusted government/industry feeds** (8) | RSS read with a browser identity, because some government sites block automated readers | Data Protection Commission, NCA, National Identification Authority, Ministry of Communications, Ghana Telecom Chamber, SEC, GRA, EPA |
| **Trusted websites without a feed** (6) | The scraper opens the news listing page, finds the article links, then opens each article and pulls the title, date and text | National Insurance Commission, Cyber Security Authority, NITA, Registrar of Companies, GIFEC, GIPC |
| **Global tech / cyber / telecom feeds** (10) | Same RSS logic. World news that matters even without a Ghana mention. The three Google News searches keep only the newest 25 items per scrape (`max_entries`) | Cisco, Fortinet and Palo Alto security advisories, Microsoft Security Blog, The Hacker News, BleepingComputer, Light Reading, and Google News searches for Microsoft security, Microsoft 365 / Copilot outages and global telecom incidents |
| **GNews API** (optional) | Two targeted searches ("MTN Ghana telecom MoMo", "Ghana cedi inflation NCA regulation"). Only runs if `GNEWS_TOKEN` is set | Any publisher GNews indexes |

The trusted sources are listed in `backend/app/config/trusted_sources.py`; the global sources in `backend/app/config/global_sources.py`.

**Built-in safeguards:**
- **One broken site never stops the run:** each source is wrapped separately. A failure is logged and the scraper moves on.
- **No unnecessary downloads:** for the websites without a feed, article pages we already have are not downloaded again.
- **Tolerant of bad certificates:** some `.gov.gh` sites have invalid security certificates, so the scraper retries without the certificate check.
- **A health result per source:** every source reports Healthy, Degraded or Failed plus an article count, which the app's status screens use.

---

## 3. Stage 2 — Filtering before anything is stored

Two filters run on the raw list before anything touches the database.

### 3a. Topic filter for broad regional sources
Nairametrics is a Nigerian business site and publishes many articles that have nothing to do with us. An article from Nairametrics is kept **only** if it mentions at least one of: MTN, Ghana, telecoms, mobile money / network / operator / data, MoMo, fintech, 5G, spectrum, cellular network, network outage/infrastructure, cybersecurity/cyberattack, digital or mobile payments.
Articles from every other source pass this step.

### 3b. Age filter: nothing older than 7 days
- `SCRAPE_MAX_AGE_DAYS = 7`: articles published more than 7 days ago are thrown away.
- `SCRAPE_KEEP_UNDATED = False`: articles with **no** publish date are also thrown away, because we can't prove they are recent.
- The filter is applied three times, so old news is caught early:
  1. Google News searches only ask for the last 7 days.
  2. On the websites without a feed, links whose listing page already shows an old date are never opened.
  3. Every collected article is checked again before it is saved.

The scrape log reports how many were dropped, e.g. *"Skipped 42 articles older than 7 days (or with no publish date)"*.

---

## 4. Stage 3 — Storing (no duplicates)

- Each article is identified by its **URL**. Any URL already in the database is skipped, so running the scraper repeatedly never creates duplicates.
- Each new article is saved with its title, text, source, source URL and publish date, and is then immediately sent through the analysis pipeline (stage 4).
- If the analysis of one article fails, the article stays saved and the scraper moves on to the next one.

---

## 5. Stage 4 — Analysing each article (the risk pipeline)

**Code:** `backend/app/services/pipeline_service.py` → `process_article()`

Every new article passes through these steps in order:

### Step 1 — MTN relevance score (0 to 1)
**Code:** `nlp_service.compute_mtn_relevance()`

| Condition | Score |
|---|---|
| Not about Ghana (and not from a trusted Ghana source), **and** no global keyword | **0.0**, dropped |
| Not about Ghana, but matches **GLOBAL_KEYWORDS** (cyber, Microsoft / Copilot, AI, cloud, telecom / network) | 0.5 + 0.05 per extra keyword (max 0.7), so it is kept but ranks below Ghana news |
| Mentions **MTN** | 0.85 + 0.03 per risk-topic hit (max 1.0) |
| No MTN mention, but hits risk topics | 0.5 + 0.1 per topic hit (max 0.8) |
| From a trusted Ghana source, no topic hits | 0.5 |

"About Ghana" means the text mentions terms like *Ghana, Accra, Kumasi, cedi, GHS, AirtelTigo*, or names the NCA or Bank of Ghana in a Ghanaian context.

**Global exception.** As a telecom operator using Microsoft 365 and Copilot, MTN Ghana must also see world news on cybersecurity, AI, cloud and telecoms, for example a Cisco or Fortinet vulnerability, or an out-of-band Microsoft security update. These have no Ghana angle, so they get a separate score from `GLOBAL_KEYWORDS` in `nlp_service.py`. Ghana news is scored exactly as before. These articles carry a **🌐 Global** label on the News Feed, Risk Alerts and in the emails (`is_global_article()` in `nlp_service.py`).

**Rule:** if relevance is **below 0.5** the article is kept in the database but **not analysed further**. It gets no risk score and will never be emailed. This keeps the feed focused, and it saves AI cost because these articles never reach the AI step.

### Step 2 — Risk category & subcategory
**Code:** `nlp_service.run_nlp()`

The article is placed in MTN's risk taxonomy:

| Category | Subcategories (examples) |
|---|---|
| Strategic | Strategic & Execution; Regulatory & Stakeholders; Products & Innovation; M&A / Partnerships |
| Governance | Compliance; Internal Control; Fraud & Financial Crime; Governance; Social & Ethics |
| Financial | Financial Markets; Liquidity & Funding; Tax; Accounting & Reporting; Credit Risk; Performance & Returns |
| Technology | Network; Information Technology; Information Security |
| Operational | Supply Chain; Sales & Distribution; Customer Experience; Continuity; Human Capital; Environment; Reputation |
| External | Competition; Legal; Political & Macroeconomy |
| Other | Anything that doesn't fit. Shown in the app but **never emailed** |

Two methods are combined:
1. **Keyword matching** against a list of risk terms for every subcategory (e.g. *"fraud", "laundering", "scam"* → Fraud & Financial Crime).
2. **An AI classifier**, Facebook's *bart-large-mnli* zero-shot model via Hugging Face. If it is **more than 80% confident**, its category wins and the severity is a 50/50 blend of the keyword and AI scores. Otherwise the keyword result is used.

The step also extracts **named entities**, the organisations, places, people and amounts of money mentioned.

### Step 3 — Sentiment
**Code:** `sentiment_service.run_sentiment()`

The article is labelled **negative / neutral / positive** using *FinBERT*, a finance-specific language model, with a word-list method as backup.

### Step 4 — Severity & financial impact
**Code:** `impact_service.estimate_impact()`

- **Severity** is scored 0–10.
- The **impact estimate** is given in GHS millions:
  `mid impact = annual revenue (GHS 12.5bn) × max loss % for the category × (severity ÷ 10) × MTN relevance`
  - Max loss % per category: Financial 8%, Strategic 6%, Technology 5%, Operational 4%, Governance 3%, External 3%, Other 1%.
  - A min–max range is added around the mid value, from ±15% to ±60% depending on how confident the classification is.
- **Positive news has zero impact**, because good news is not a financial risk.

### Step 5 — Alert tier
**Code:** `impact_service.compute_alert_tier()`

`effective severity = severity × MTN relevance`. Using this product means a severe story that is only loosely related to MTN doesn't raise a false Critical.

| Effective severity | Tier |
|---|---|
| ≥ 7.0 | **Critical** |
| ≥ 5.0 | **Warning** |
| ≥ 3.0 | **Watch** |
| below 3.0 | no alert |

Only **negative** news can raise an alert. Neutral and positive news never does. When there is a tier, an **Alert** record is created.

### Step 6 — AI summary and "So what?" implications
**Code:** `so_what_service.generate_ai_content()`, through `llm_client` (Hugging Face models, by default *gpt-oss-120b*, with *Llama-3.3-70B* as a fallback)

The AI writes:
- a short **summary**, and
- an analyst-style **"so what?"** for MTN Ghana:
  - what is happening, why it is happening and why it matters to MTN;
  - whether it is good or bad, with an impact rating, and what is likely next;
  - **what we should do**;
  - **what happens if we act** and **what happens if we do not**.

**If the AI is unavailable** (no credits, wrong token permission, provider outage), the article is still saved with all its risk scores and simply has no AI text yet. A **background retry job runs every 10 minutes** (`AI_BACKFILL_INTERVAL_MINUTES`) and fills in the missing AI text. It works in priority order:
1. alerts waiting to be emailed,
2. news articles waiting to be emailed,
3. everything else, newest first.

Every AI success and failure, and the reason for any failure, is recorded in `backend/app/logs/ai_summarizer.log` and `ai_status.json`.

---

## 6. Stage 5 — The email logic

### 6a. How emails are sent
- The scripts send through **Microsoft Outlook on the Windows machine**.
- They send from **`SENDER_EMAIL`** (currently `BRMCompliance@mtn.com`). If that mailbox is a full Outlook account it is selected directly. If it is a shared mailbox, the email is sent *on behalf of* it, which requires "Send As" or "Send on Behalf" rights.
- Emails are **not** sent automatically by the server. They go out when these scripts are run:

```
cd backend
python -m app.scripts.send_news_digest           # news digest
python -m app.scripts.send_alert_notifications   # risk alerts

# add --preview  to open the email in the browser instead of sending
# add --dry-run  to only log what would be sent
```

### 6b. The rules: one rulebook for everything
**Code:** `backend/app/services/email_rules.py`. The digest sender, the alert sender, the eligibility report and the News Feed filters all read from this file, so they can never disagree.

Every article is checked against the rules **in order**. The first rule it fails decides its fate:
- a **NOT SENT** rule means it won't be emailed;
- a **WAITING** rule means it may go out on a later run.

**News digest rules:**

| # | Rule | Setting (`email_config.py`) | If it fails |
|---|---|---|---|
| 1 | Not already emailed | sent log `app/logs/sent_news.csv` | NOT SENT |
| 2 | Not put on hold by a user | "Hold from email" on the News Feed | NOT SENT (until released) |
| 3 | Recent enough | `MAX_AGE_DAYS` = 5 | NOT SENT |
| 4 | Has a risk score (passed the relevance gate in stage 4) | n/a | NOT SENT |
| 5 | Category is one we email | `NEWS_CATEGORIES` = strategic, governance, financial, technology, operational, external (not "other") | NOT SENT |
| 6 | Highly relevant to MTN (🌐 Global news: its own bar) | `NEWS_MIN_MTN_RELEVANCE` = 0.80; global: `NEWS_MIN_GLOBAL_RELEVANCE` = 0.5 | NOT SENT |
| 7 | AI summary & implications are finished | n/a | **WAITING** (retried by the AI job) |

**Ranking:** articles that pass all 7 rules are ranked within each category by:

```
score = 30% recency (newer = higher, fades over 7 days)
      + 40% MTN relevance
      + 30% severity
```

Only the **top `NEWS_TOP_N`** (currently 1) per category is sent in each run. The rest stay *ready · queued* for later runs, as long as they are still inside `MAX_AGE_DAYS`.

**🌐 Global news** (world cyber / tech / AI / telecom, no Ghana angle) is always filed under **technology** and gets its **own slots**: `NEWS_GLOBAL_TOP_N` (currently 1) per run, on top of `NEWS_TOP_N`, so it never pushes Ghana news out. Among global stories, real threats and incidents (vulnerability, exploit, breach, outage… in the headline) go first.

**Alert rules:**

| # | Rule | Setting | If it fails |
|---|---|---|---|
| 1 | Not already emailed | `app/logs/sent_alerts.csv` | NOT SENT |
| 2 | Recent enough | `MAX_AGE_DAYS` | NOT SENT |
| 3 | Tier is one we email | `ALERT_TIERS_TO_SEND` = Warning, Critical (Watch is shown in the app only) | NOT SENT |
| 4 | Article has a risk score | n/a | NOT SENT |
| 5 | AI summary & implications are finished | n/a | **WAITING** |

### 6c. Who receives what
| Email | Recipients | Required? |
|---|---|---|
| **Consolidated news digest**: the selected articles from all categories in one email | `HEAD_OF_RISKS_RECIPIENTS` | **Always sent** when anything is selected |
| Per-category team news emails | `NEWS_RECIPIENTS[category]` | Optional. A category with no `to` address is skipped |
| **Consolidated alert email**: all Warning & Critical alerts | `HEAD_OF_RISKS_RECIPIENTS` | **Always sent** when anything is selected |
| Team alert email | `ALERT_RECIPIENTS` | Optional, skipped if empty |

Nothing is sent only when no recipients are configured anywhere.

### 6d. "Never twice"
After a successful send, the article or alert IDs are added to the sent log (`sent_news.csv` / `sent_alerts.csv`). Rule 1 then blocks them forever. Items are only marked as sent if the email really went out, so a failed send is retried on the next run.

### 6e. What the email looks like
Each article shows its headline, source and date, category, risk tier, the AI summary, and an **Implications** block. The analysis paragraphs are merged into one easy-to-read paragraph, followed by the action sections: **What we should do**, **If we act** and **If we do not**.

---

## 7. Seeing what is going on

| Question | Where to look |
|---|---|
| Which articles will go out in the next email? | News Feed → **Email status → Ready to send**. "Ready · next email" = next run, "Ready · queued" = later |
| Which articles are stuck waiting for the AI? | News Feed → **Email status → Waiting for AI** |
| I don't want an article emailed yet | Open it in the News Feed → **Hold from email**. Release it again with **Release for email**. The **On hold** filter lists them all |
| How many items are ready / waiting / dropped, and **which rule dropped them**? | `python -m app.scripts.explain_email_eligibility` |
| Is the AI summarizer working? How far has it got? | Section 3 of the same report, or `backend/app/logs/ai_summarizer.log` |
| Run a scrape by hand | `python -m app.services.scraper_service` (from `backend/`), or **Scrape Now** in the News Feed |
| Test only the feedless websites | `python -m app.services.scraper_service --check-html` (writes nothing) |
| Retry AI summaries now | `python app/scripts/run_ai_backfill.py` |
| What was emailed, and when? | `backend/app/logs/sent_news.csv`, `sent_alerts.csv` |

---

## 8. Where to change things

| To change… | Edit |
|---|---|
| Recipients, sender mailbox, subjects | `backend/app/config/email_config.py` |
| Order of the category sections in the emails (`EMAIL_CATEGORY_ORDER`) | `backend/app/config/email_config.py` |
| Email thresholds (`MAX_AGE_DAYS`, `NEWS_MIN_MTN_RELEVANCE`, `NEWS_TOP_N`, `NEWS_MIN_GLOBAL_RELEVANCE`, `NEWS_GLOBAL_TOP_N`, `ALERT_TIERS_TO_SEND`, `NEWS_CATEGORIES`) | `backend/app/config/email_config.py` |
| The email rules themselves (add / remove / reorder) | `backend/app/services/email_rules.py`. Senders, report and News Feed all follow automatically |
| How far back the scraper collects (`SCRAPE_MAX_AGE_DAYS`) | `backend/app/services/scraper_service.py` |
| News sources | `RSS_SOURCES` in `scraper_service.py`; trusted gov/industry sources in `backend/app/config/trusted_sources.py`; global tech / cyber / telecom sources in `backend/app/config/global_sources.py` |
| Which world news counts without a Ghana mention | `GLOBAL_KEYWORDS` in `backend/app/services/nlp_service.py` |
| Scrape / AI retry frequency | `SCRAPE_INTERVAL_MINUTES`, `AI_BACKFILL_INTERVAL_MINUTES` in `backend/.env` |
| AI provider / models | `HF_TOKEN`, `HF_MODELS` in `backend/.env` |

---

## 9. Talking points / likely questions

- **"How do we avoid spamming people?"** Three things stop it. Only the top `NEWS_TOP_N` articles per category are sent per run. Only items with MTN relevance of 0.80 or more qualify. The sent log means nothing goes out twice.
- **"How do we avoid stale news?"** Two age limits: the scraper only collects news from the last 7 days, and emails only include items from the last `MAX_AGE_DAYS` (5) days.
- **"Is it only keyword matching?"** No. Keywords give a dependable baseline. On top of that, AI models classify the risk (bart-large-mnli), judge the sentiment (FinBERT), and write the analyst summary and implications (an LLM).
- **"What if the AI is down?"** Articles are still collected and scored. Emails simply wait (status *Waiting for AI*) until the 10-minute retry job fills in the AI text. Nothing half-finished is ever emailed.
- **"Why didn't article X get emailed?"** Run `explain_email_eligibility`, which names the exact rule that stopped it. Or check its badge in the News Feed.
- **"Can a person overrule the system?"** Yes. **Hold from email** stops a specific article until it is released.
- **"Why multiply severity by relevance for alerts?"** A severe story only loosely linked to MTN, such as a global event, shouldn't raise a Critical alert. Only stories that are both severe *and* clearly about MTN do.
