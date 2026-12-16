"""
================================================================================
MTN QuantRisk - EMAIL CONFIGURATION
================================================================================
All email recipients, sender preferences, and thresholds are configured here.
================================================================================
"""
 
# ── 1. OUTLOOK SENDER PREFERENCE ──────────────────────────────────────────────
# If you have multiple accounts set up in your Outlook profile, input your work email here.
# Leave it as "" (empty string) to automatically use your default Outlook account.
# SENDER_EMAIL = "marvin.alamu@mtn.com"
SENDER_EMAIL = "BRMCompliance@mtn.com" 
 
# ── 2. NEWS FEED DIGEST RECIPIENTS (OPTIONAL) ──────────────────────────────────
# Risk categories pulled into the digests (always used for the Head of Risks email).
NEWS_CATEGORIES = ["strategic", "governance", "financial", "technology", "operational", "external"]

# ORDER of the category sections in the emails (top to bottom). Used by the Head of Risks
# news digest AND the consolidated alert email. Rearrange freely; any category not listed
# here is shown after these, alphabetically.
EMAIL_CATEGORY_ORDER = ["technology", "financial", "governance", "strategic", "operational", "external"]

# Per-category team emails are OPTIONAL. Leave this as {} (or comment it out, or
# leave a category's "to" empty) and that category's team email is simply skipped —
# its articles still go into the consolidated Head of Risks digest.
NEWS_RECIPIENTS = {
    "strategic": {
        "to":  [""],
        "cc":  [""],
    },
    "governance": {
        "to":  [""],
        "cc":  [""],
    },
    "financial": {
        "to":  [""],
        "cc":  [""],
    },
    "technology": {
        "to":  [""],
        "cc":  [""],
    },
    "operational": {
        "to":  [""],
        "cc":  [""],
    },
    "external": {
        "to":  [""],
        "cc":  [""],
    },
}
 
NEWS_MIN_MTN_RELEVANCE = 0.80
NEWS_TOP_N = 1  # Top 2 per category (recency + relevance + severity)

# GLOBAL news (world cyber / tech / AI / telecom with no Ghana angle - "Global" label).
# Always filed under "technology". It has its own relevance bar and its own slots, so it
# never pushes out (or is pushed out by) Ghana news. Set NEWS_GLOBAL_TOP_N = 0 to stop emailing it.
NEWS_MIN_GLOBAL_RELEVANCE = 0.5   # global news scores 0.5 - 0.7 (Ghana news uses NEWS_MIN_MTN_RELEVANCE)
NEWS_GLOBAL_TOP_N = 2            # global stories per digest, ON TOP OF NEWS_TOP_N
 
# Max age cutoff for sending news or alerts (any items older than this are skipped)
MAX_AGE_DAYS = 3
 
 
# ── 3. RISK ALERT NOTIFICATION RECIPIENTS ──────────────────────────────────────
# ALERT_RECIPIENTS = {
#     "to":  ["David.Hadjor@mtn.com", "Yaw.Asiedu-Danquah@mtn.com", "Kwodwo.Filson@mtn.com","Boaz.Owiredu@mtn.com"],
#     "cc":  ["marvin.alamu@mtn.com"],
# }


 
# ALERT_RECIPIENTS = {
#     "to":  ["marvin.alamu@mtn.com"],
#     "cc":  [""],
# }
# OPTIONAL: if left empty (or commented out), the team alert email is skipped and
# alerts go only to HEAD_OF_RISKS_RECIPIENTS.
ALERT_RECIPIENTS = {"to": [], "cc": []}

ALERT_TIERS_TO_SEND = ["Warning", "Critical"]
 
 
# ── 4. HEAD OF ALL RISKS RECIPIENTS (CONSOLIDATED RECIPIENT) ───────────────────
# Receives aggregated news and alerts from all categories in a clean consolidated layout.
HEAD_OF_RISKS_RECIPIENTS = {
    "to":  ["Boaz.Owiredu@mtn.com","Kukua.AwoPratt@mtn.com","Joseph.Dogbe@mtn.com","Emmanuel.Nikoi@mtn.com","Foster.Kplomdo@mtn.com"
            ,"Benjamin.Kpodo@mtn.com","Kwodwo.Filson@mtn.com","Anthony.Takyi@mtn.com","Raynolds.Darkwah@mtn.com","Abena.AsantewaaSakyi@mtn.com","Vera.Amaning-Kwarteng@mtn.com"
            ,"Glory.Dzramedo@mtn.com","Dickson.Agalga@mtn.com","Linda.Asamoah@mtn.com"],
    "cc":  ["Risk_Compliance.GH@mtn.com"],
}
# HEAD_OF_RISKS_RECIPIENTS = {
#     "to":  ["marvin.alamu@mtn.com"],
#     "cc":  [],
# }
 
# ── 5. CATCHY SUBJECT LINES ───────────────────────────────────────────────────
EMAIL_SUBJECT_NEWS  = "🔍 MTN QuantRisk — {category} - Daily Intelligence Briefing"
EMAIL_SUBJECT_ALERT = "🚨 MTN QuantRisk — {category} Risk - Daily Intelligence Briefing ({critical} Critical, {warning} Warning)"
 
EMAIL_SUBJECT_CONSOLIDATED_NEWS  = "📡 MTN QuantRisk Consolidated — All Categories Daily Intelligence Briefing"
EMAIL_SUBJECT_CONSOLIDATED_ALERT = "🚨 MTN QuantRisk Consolidated — All Active Warning & Critical Alerts ({critical} Critical, {warning} Warning)"
 
SENT_NEWS_LOG   = "app/logs/sent_news.csv"
SENT_ALERTS_LOG = "app/logs/sent_alerts.csv"
 
SEND_EMAILS = True
VERBOSE = True