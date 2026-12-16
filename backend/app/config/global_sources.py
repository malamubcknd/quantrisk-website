"""
================================================================================
MTN QuantRisk - GLOBAL TECH / CYBER / TELECOM SOURCES
================================================================================
World news that matters to MTN Ghana even when Ghana is not mentioned:
vendor security advisories (Cisco, Fortinet, Palo Alto, Microsoft), global
cybersecurity news, AI / Microsoft 365 / Copilot, and global telecom news.

Imported by scraper_service.py and added to RSS_SOURCES (same scraping logic as
every other feed). An article from these feeds is only kept if it matches a word
in GLOBAL_KEYWORDS (nlp_service.py) - see compute_mtn_relevance().

To add a feed: copy one entry below. To pause one: comment it out.
"max_entries" (optional) keeps only the newest N items from that feed per scrape.
The "name" is stored in articles.source_name (max 100 characters).
================================================================================
"""
from __future__ import annotations

_GN = "https://news.google.com/rss/search?q={q}+when:7d&hl=en-US&gl=US&ceid=US:en"

GLOBAL_RSS_SOURCES: list[dict] = [
    # ── Vendor security advisories (products used in telecom networks / offices) ──
    {
        "name": "Cisco Security Advisories",
        "url": "https://sec.cloudapps.cisco.com/security/center/psirtrss20/CiscoSecurityAdvisory.xml",
        "category_hint": "global_cyber",
        "browser_ua": True,
    },
    {
        "name": "Fortinet PSIRT Advisories",
        "url": "https://filestore.fortinet.com/fortiguard/rss/ir.xml",
        "category_hint": "global_cyber",
        "browser_ua": True,
    },
    {
        "name": "Palo Alto Networks Security Advisories",
        "url": "https://security.paloaltonetworks.com/rss.xml",
        "category_hint": "global_cyber",
        "browser_ua": True,
    },
    # ── Microsoft (Office 365, Copilot, Azure, Windows) ──
    {
        "name": "Microsoft Security Blog",
        "url": "https://www.microsoft.com/en-us/security/blog/feed/",
        "category_hint": "global_cyber",
        "browser_ua": True,
    },
    {
        "name": "Google News: Microsoft Security",
        "url": _GN.format(q="%22Microsoft+Security+Response+Center%22+OR+MSRC+OR+%22out-of-band%22+Microsoft+security+update"),
        "category_hint": "global_cyber",
        "browser_ua": True,
        "max_entries": 25,          # newest 25 per scrape (big events are reported by dozens of outlets)
    },
    {
        "name": "Google News: Microsoft 365 & Copilot Outages",
        "url": _GN.format(q="(%22Microsoft+365%22+OR+Copilot+OR+Azure+OR+Outlook+OR+Teams)+(outage+OR+%22service+disruption%22+OR+down)"),
        "category_hint": "global_tech",
        "browser_ua": True,
        "max_entries": 25,          # newest 25 per scrape (big events are reported by dozens of outlets)
    },
    # ── Global cybersecurity news ──
    {
        "name": "The Hacker News",
        "url": "https://feeds.feedburner.com/TheHackersNews",
        "category_hint": "global_cyber",
        "browser_ua": True,
    },
    {
        "name": "BleepingComputer",
        "url": "https://www.bleepingcomputer.com/feed/",
        "category_hint": "global_cyber",
        "browser_ua": True,
    },
    # ── Global telecom / network news ──
    {
        "name": "Light Reading",
        "url": "https://www.lightreading.com/rss.xml",
        "category_hint": "global_telecom",
        "browser_ua": True,
    },
    {
        "name": "Google News: Global Telecom",
        "url": _GN.format(q="(telecom+OR+telco+OR+%22mobile+operator%22)+(outage+OR+cyberattack+OR+breach+OR+hack)+OR+%22submarine+cable%22+OR+%22subsea+cable+cut%22"),
        "category_hint": "global_telecom",
        "browser_ua": True,
        "max_entries": 25,          # newest 25 per scrape (big events are reported by dozens of outlets)
    },
]
