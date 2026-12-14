"""
================================================================================
MTN QuantRisk - EMERGING RISK NEWSLETTER SETTINGS
================================================================================
Settings for the Emerging Risk PDF newsletter (separate from the news digest).
Risk areas, ratings, Google News queries and trigger events live in
app/config/emerging_risks.json - see EMERGING_RISK.md.
================================================================================
"""

# Folder (relative to backend/) where newsletters are saved.
NEWSLETTER_OUTPUT_DIR = "app/reports/emerging_risk"

# What to do when there are NO new articles since the last newsletter:
#   "skip" -> do not create a PDF
#   "note" -> create a short PDF saying there are no significant emerging-risk signals
NO_SIGNAL_MODE = "note"

# Use the AI to write the 3-5 sentence executive summary (falls back to a
# rule-based summary if the AI is unavailable).
AI_EXECUTIVE_SUMMARY = True

# Link printed in the newsletter to the Emerging Risk page.
EMERGING_RISK_PAGE_URL = "http://localhost:3000/emerging-risk"

# Shown on the cover and in the footer.
ORGANISATION_NAME = "MTN Ghana"
NEWSLETTER_TITLE = "Emerging Risks"
CLASSIFICATION_LABEL = "Internal - Enterprise Risk Management"

# Optional logo (PNG/JPG) shown on the cover. Leave "" for the built-in text mark.
LOGO_PATH = ""

# Scan schedule inside the API server (minutes). The newsletter itself is created
# by running the script, the same way the news digest is sent.
SCAN_INTERVAL_MINUTES = 360
