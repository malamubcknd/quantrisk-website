# from __future__ import annotations
# """
# NLP service — spaCy NER + keyword classifier + HF zero-shot category validation.
# Supports dynamic MTN 2-layer universe mapping (6 Categories, 28 Clean Subcategories + Other).
# """
 
# import logging
# import os
# import re
# from typing import Optional
 
# logger = logging.getLogger(__name__)
 
# HF_TOKEN = os.environ.get("HF_TOKEN", "")
# _ZEROSHOT_URL = "https://router.huggingface.co/hf-inference/models/facebook/bart-large-mnli"
# _CANDIDATE_LABELS = ["strategic", "governance", "financial", "technology", "operational", "external"]
 
# # ── spaCy (optional) ──────────────────────────────────────────────────────────
 
# _nlp = None
 
# def _get_nlp():
#     global _nlp
#     if _nlp is None:
#         try:
#             import spacy
#             _nlp = spacy.load("en_core_web_sm")
#             logger.info("spaCy en_core_web_sm loaded")
#         except Exception as exc:
#             logger.warning("spaCy not available (%s) — using keyword-only NER", exc)
#             _nlp = False
#     return _nlp if _nlp else None
 
 
# # ── MTN relevance ─────────────────────────────────────────────────────────────
 
# # MTN_KEYWORDS = [
# #     "MTN", "MoMo", "MTN Ghana", "MTN GH", "MTN Group", "mobile money",
# #     "mtn.com.gh", "MTN Nigeria", "Y'ello",
# # ]
# MTN_KEYWORDS = [
#     "MTN Ghana", "MTN GH", "mtn.com.gh","NCA Ghana","National Communications Authority Ghana","Telecom regulation Ghana","SIM Registration Ghana","Telecom Policy Ghana",
#     "Telecommunications Ghana","Telecom operator Ghana","Mobile network operator Ghana","MNO Ghana","Mobile broadband Ghana","Fixed broadband Ghana","FTTH Ghana",
#     "Fiber to the Home Ghana","5G Ghana","4G LTE Ghana","Network expansion Ghana","Network modernization Ghana","Infrastructure sharing Ghana","Tower infrastructure Ghana",
#     "Roaming Ghana","MVNO Ghana","Mobile Virtual Network Operator Ghana","eSIM fraud Ghana","Mobile money fraud Ghana","Subscription fraud Ghana","Telecom fraud Ghana",
#     "SIM swap fraud Ghana","Mobile money Ghana","Telecom Ghana","NCA Ghana","National Communications Authority Ghana","Data Protection Commission Ghana","Bank of Ghana",
#     "Cyber Security Authority Ghana","Ministry of Communications Ghana","Ghana telecom market","Mobile money interoperability Ghana","SIM registration Ghana",
#     "Digital Ghana Agenda","Spectrum Ghana","Cybersecurity Ghana","Data Protection Ghana","KYC Ghana","eSIM Ghana","Fraud Ghana","SIM Swap Ghana","AML Ghana",
#     "Consumer Protection Ghana","Regulatory Compliance Ghana","Digital Identity Ghana","Financial Crime Ghana","Telecommunications Regulation Ghana","Network Security Ghana",
#     "Electronic Communications Act 2008 Act 775 Ghana","Data Protection Act 2012 Act 843 Ghana","Cybersecurity Act 2020 Act 1038 Ghana","Telecom regulation Ghana",
#     "Spectrum licensing Ghana","Quality of Service Ghana","National Communications Authority Ghana","Telecommunications law Ghana","Telecommunications policy Ghana",
#     "Telecommunications compliance Ghana","Telecommunications licensing Ghana","Telecommunications cybersecurity Ghana","Telecommunications consumer protection Ghana"
# ]
 
# GHANA_KEYWORDS = [
#     "Ghana", "Accra", "Kumasi", "Cedi", "GHS", "NCA", "Bank of Ghana",
#     "BoG", "AirtelTigo", "Vodafone Ghana", "telecom Ghana",
# ]
 
 
# # def compute_mtn_relevance(text: str) -> float:
# #     """
# #     Returns 0.0–1.0 based on how many MTN/Ghana keywords appear.
# #     Hard minimum 0.1 for any Ghana article (we scrape Ghana-focused sources).
# #     """
# #     text_lower = text.lower()
# #     mtn_hits = sum(1 for kw in MTN_KEYWORDS if kw.lower() in text_lower)
# #     ghana_hits = sum(1 for kw in GHANA_KEYWORDS if kw.lower() in text_lower)
# #     score = min(1.0, (mtn_hits * 0.35) + (ghana_hits * 0.1) + 0.1)
# #     return round(score, 3)
 
# def compute_mtn_relevance(text: str) -> float:
#     """
#     STRICT RULE: Only news with BOTH "MTN" and "GHANA" in the text
#     (in no particular order) will survive. Otherwise returns 0.0.
#     """
#     text_lower = text.lower()
   
#     # Check for mandatory presence of both words
#     has_mtn = "mtn" in text_lower
#     has_ghana = "ghana" in text_lower
   
#     if not (has_mtn and has_ghana):
#         # If either is missing, relevance is 0. Article will be ignored/filtered out.
#         return 0.0
 
#     # If both exist, compute the dynamic score for sorting/prioritization
#     mtn_hits = sum(1 for kw in MTN_KEYWORDS if kw.lower() in text_lower)
#     ghana_hits = sum(1 for kw in GHANA_KEYWORDS if kw.lower() in text_lower)
   
#     # We guarantee a minimum relevance since it passed the strict check
#     score = min(1.0, (mtn_hits * 0.35) + (ghana_hits * 0.1) + 0.3)
#     return round(score, 3)
 
 
 
# # ── Risk taxonomy classification (2-layer MTN Universe - No Numbering) ─────────
 
# TAXONOMY = {
#     "strategic": {
#         "Strategic & Execution": [
#             "portfolio", "strategic execution", "top strategic", "strategic initiatives",
#             "business execution", "corporate goals", "vision 2025", "long-term objectives",
#             "strategic direction", "execution failure"
#         ],
#         "Regulatory & Stakeholders": [
#             "regulatory change", "nca", "communications authority", "legislation", "influence regulation",
#             "government stakeholder", "policy maker", "stakeholders", "regulatory requirements"
#         ],
#         "Products and Innovation": [
#             "innovation", "industry development", "disruptive tech", "new products",
#             "product launch", "market disruption", "telecom services", "digital solutions"
#         ],
#         "M&A, Divestitures and Strategic Partnerships": [
#             "merger", "acquisition", "divestiture", "disposal", "joint venture", "takeover",
#             "strategic partnership", "m&a", "partnership management"
#         ]
#     },
#     "governance": {
#         "Compliance": [
#             "compliance", "non-compliance", "laws", "regulations", "internal policy", "procedures",
#             "audit findings", "regulatory compliance", "policy breach"
#         ],
#         "Internal Control Environment": [
#             "internal control", "mitigate", "remediation", "audit control", "control failure",
#             "process gaps", "control environment"
#         ],
#         "Fraud and Financial Crime": [
#             "fraud", "financial crime", "embezzlement", "bribe", "corruption", "laundering", "aml",
#             "insider threat", "scam"
#         ],
#         "Governance": [
#             "board of directors", "decision-making", "governance structure", "fiduciary duty",
#             "governance failure", "shareholder meeting", "executive management"
#         ],
#         "Social and Ethics": [
#             "ethics", "ethical standards", "social expectation", "environmental expectation",
#             "whistleblower", "code of conduct", "social responsibility", "csr"
#         ]
#     },
#     "financial": {
#         "Financial Markets": [
#             "exchange rate", "volatility", "cedi", "forex", "fx", "dollar", "currency", "devaluation",
#             "depreciation", "appreciation", "currency hedging"
#         ],
#         "Liquidity and Funding": [
#             "liquidity", "short-term", "funding cost", "debt repayment", "credit facility",
#             "capital structure", "obligations", "interest rate", "cash flow"
#         ],
#         "Tax": [
#             "tax", "taxation", "gra", "ghana revenue authority", "transfer pricing", "tax audit",
#             "customs", "vat", "corporate tax"
#         ],
#         "Financial Accounting and Reporting": [
#             "accounting", "reporting error", "inaccuracy", "audit restatement", "ifrs", "financial statements",
#             "accounting standards"
#         ],
#         "Credit Risk": [
#             "credit risk", "counterparty", "default", "bad debt", "receivable", "debt collection",
#             "borrower default"
#         ],
#         "Financial Performance & Returns": [
#             "revenue", "profit", "ebitda", "arpu", "shareholder expectation", "earnings", "dividend",
#             "financial health", "returns"
#         ]
#     },
#     "technology": {
#         "Network": [
#             "network performance", "outage", "downtime", "fibre cut", "4g", "5g", "spectrum",
#             "cell tower", "base station", "signal", "telecom network", "bts"
#         ],
#         "Information Technology": [
#             "information technology", "system failure", "legacy system", "software bug", "billing system",
#             "it infrastructure", "erp", "migration"
#         ],
#         "Information Security": [
#             "information security", "cybersecurity", "cyber attack", "data breach", "hack", "ransomware",
#             "confidentiality", "credentials leak", "phishing"
#         ]
#     },
#     "operational": {
#         "Supply Chain": [
#             "supply chain", "vendor", "supplier", "procurement", "inventory shortage", "logistics",
#             "single-source"
#         ],
#         "Sales and Distribution": [
#             "sales", "distribution", "inventory", "customer onboarding", "sim registration",
#             "agents", "distributor", "dealer"
#         ],
#         "Customer Experience": [
#             "customer experience", "customer satisfaction", "churn", "service level", "cx",
#             "customer care", "nps", "complaints"
#         ],
#         "Continuity Risk": [
#             "business continuity", "disaster recovery", "resilience", "major disruption",
#             "crisis management"
#         ],
#         "Human Capital": [
#             "human capital", "talent retention", "key person", "strike", "labor dispute", "skills",
#             "recruitment", "turnover"
#         ],
#         "Environment": [
#             "carbon footprint", "waste management", "climate change", "flooding", "environmental impact",
#             "green energy", "e-waste"
#         ],
#         "Reputation, Branding and Marketing": [
#             "reputation", "brand damage", "marketing campaign", "pr", "public relations",
#             "negative publicity", "backlash", "controversy"
#         ]
#     },
#     "external": {
#         "Competition": [
#             "competition", "competitor", "vodafone", "telecel", "airteltigo", "market share",
#             "price war", "pricing pressure", "rivalry"
#         ],
#         "Legal": [
#             "legal", "contractual", "litigation", "lawsuit", "court", "arbitration", "dispute",
#             "legal counsel", "damages"
#         ],
#         "Political and Macroeconomy": [
#             "political", "macroeconomic", "gdp", "election", "inflation", "monetary policy",
#             "sovereign rating", "government debt", "npp", "ndc"
#         ]
#     }
# }
 
# CATEGORY_WEIGHTS = {
#     "strategic": 1.2,
#     "financial": 1.1,
#     "technology": 1.1,
#     "operational": 1.0,
#     "governance": 0.9,
#     "external": 0.8,
# }
 
 
# # def classify_risk_category_and_subcategory(text: str) -> tuple[str, str, float, dict]:
# #     """
# #     Classifies risk into one of MTN's 6 categories and 28 subcategories (names without number prefixes).
# #     Returns (category, subcategory, raw_score_0_to_10, keyword_hits_per_subcategory).
# #     """
# #     text_lower = text.lower()
# #     subcat_hits = {}
 
# #     for cat, subcats in TAXONOMY.items():
# #         for subcat, keywords in subcats.items():
# #             count = 0
# #             for kw in keywords:
# #                 pattern = re.compile(r'\b' + re.escape(kw.lower()) + r'\b')
# #                 count += len(pattern.findall(text_lower))
# #             subcat_hits[subcat] = count
 
# #     best_subcat = None
# #     best_subcat_count = 0
# #     for subcat, count in subcat_hits.items():
# #         if count > best_subcat_count:
# #             best_subcat_count = count
# #             best_subcat = subcat
 
# #     if best_subcat_count == 0 or not best_subcat:
# #         return "other", "Other", 1.0, subcat_hits
 
# #     best_cat = "other"
# #     for cat, subcats in TAXONOMY.items():
# #         if best_subcat in subcats:
# #             best_cat = cat
# #             break
 
# #     weight = CATEGORY_WEIGHTS.get(best_cat, 1.0)
# #     raw_score = min(10.0, best_subcat_count * 1.5 * weight)
# #     return best_cat, best_subcat, round(raw_score, 2), subcat_hits
# import math # <-- ADD THIS IMPORT AT THE TOP OF nlp_service.py
 
# def classify_risk_category_and_subcategory(text: str) -> tuple[str, str, float, dict]:
#     """
#     Classifies risk into one of MTN's categories using logarithmic diminishing returns.
#     """
#     text_lower = text.lower()
#     subcat_hits = {}
 
#     for cat, subcats in TAXONOMY.items():
#         for subcat, keywords in subcats.items():
#             count = 0
#             for kw in keywords:
#                 pattern = re.compile(r'\b' + re.escape(kw.lower()) + r'\b')
#                 count += len(pattern.findall(text_lower))
#             subcat_hits[subcat] = count
 
#     best_subcat = None
#     best_subcat_count = 0
#     for subcat, count in subcat_hits.items():
#         if count > best_subcat_count:
#             best_subcat_count = count
#             best_subcat = subcat
 
#     if best_subcat_count == 0 or not best_subcat:
#         return "other", "Other", 1.0, subcat_hits
 
#     best_cat = "other"
#     for cat, subcats in TAXONOMY.items():
#         if best_subcat in subcats:
#             best_cat = cat
#             break
 
#     weight = CATEGORY_WEIGHTS.get(best_cat, 1.0)
   
#     # REAL-WORLD MATH: Logarithmic diminishing returns.
#     # 1 hit = ~2.0, 3 hits = ~4.0, 7 hits = ~6.0. Caps naturally, prevents long-article spam.
#     log_score = math.log2(best_subcat_count + 1) * 2.0
#     raw_score = min(10.0, log_score * weight)
   
#     return best_cat, best_subcat, round(raw_score, 2), subcat_hits
 
# # ── spaCy NER ─────────────────────────────────────────────────────────────────
 
# # def extract_entities(text: str) -> dict:
# #     nlp = _get_nlp()
# #     if nlp:
# #         try:
# #             doc = nlp(text[:5000])
# #             return {
# #                 "orgs":      [ent.text for ent in doc.ents if ent.label_ == "ORG"][:10],
# #                 "money":     [ent.text for ent in doc.ents if ent.label_ == "MONEY"][:10],
# #                 "locations": [ent.text for ent in doc.ents if ent.label_ in ("GPE", "LOC")][:10],
# #                 "persons":   [ent.text for ent in doc.ents if ent.label_ == "PERSON"][:10],
# #             }
# #         except Exception as exc:
# #             logger.warning("spaCy NER failed: %s", exc)
 
# #     text_lower = text.lower()
# #     # orgs = [kw for kw in ["MTN", "NCA", "Bank of Ghana", "Vodafone", "AirtelTigo", "GRA", "IMF"]
# #     orgs = [kw for kw in ["MTN Ghana", "MTN GH"]
# #             if kw.lower() in text_lower]
# #     return {"orgs": orgs, "money": [], "locations": [], "persons": []}
 
# def extract_entities(text: str) -> dict:
#     nlp = _get_nlp()
#     entities = {
#         "orgs": [],
#         "money": [],
#         "locations": [],
#         "persons": []
#     }
 
#     # 1. Let spaCy find dynamic entities if available
#     if nlp:
#         try:
#             doc = nlp(text[:5000])
#             entities["orgs"] = [ent.text for ent in doc.ents if ent.label_ == "ORG"][:10]
#             entities["money"] = [ent.text for ent in doc.ents if ent.label_ == "MONEY"][:10]
#             entities["locations"] = [ent.text for ent in doc.ents if ent.label_ in ("GPE", "LOC")][:10]
#             entities["persons"] = [ent.text for ent in doc.ents if ent.label_ == "PERSON"][:10]
#         except Exception as exc:
#             logger.warning("spaCy NER failed: %s", exc)
 
#     # 2. STRICT RULE: Always ensure "MTN Ghana" is the first Named Entity Organization
#     if "MTN Ghana" not in entities["orgs"]:
#         entities["orgs"].insert(0, "MTN Ghana")
   
#     # 3. Deduplicate lists just in case spaCy also found "MTN Ghana"
#     entities["orgs"] = list(dict.fromkeys(entities["orgs"]))
#     entities["money"] = list(dict.fromkeys(entities["money"]))
#     entities["locations"] = list(dict.fromkeys(entities["locations"]))
#     entities["persons"] = list(dict.fromkeys(entities["persons"]))
 
#     return entities
 
 
 
# # ── HF Zero-shot category classifier ─────────────────────────────────────────
 
# def _hf_zeroshot_category(text: str) -> dict | None:
#     if not HF_TOKEN:
#         return None
#     try:
#         import requests
#         resp = requests.post(
#             _ZEROSHOT_URL,
#             headers={"Authorization": f"Bearer {HF_TOKEN}"},
#             json={
#                 "inputs": text[:800],
#                 "parameters": {"candidate_labels": _CANDIDATE_LABELS, "multi_label": False},
#             },
#             timeout=20,
#         )
#         if resp.status_code != 200:
#             return None
#         data = resp.json()
#         labels = data.get("labels", [])
#         scores = data.get("scores", [])
#         if not labels:
#             return None
#         score_dict = {l: round(s, 4) for l, s in zip(labels, scores)}
#         top_cat = max(score_dict, key=score_dict.get)
#         return {"category": top_cat, "scores": score_dict}
#     except Exception as exc:
#         logger.debug("HF zero-shot failed: %s", exc)
#         return None
 
 
# # ── Main entry point ──────────────────────────────────────────────────────────
 
# # def run_nlp(title: str, body: str) -> dict:
# #     full_text = f"{title} {body}"
# #     mtn_relevance = compute_mtn_relevance(full_text)
# #     kw_category, kw_subcategory, kw_severity, subcat_hits = classify_risk_category_and_subcategory(full_text)
# #     entities = extract_entities(full_text)
 
# #     zs = _hf_zeroshot_category(full_text[:800])
# #     if zs and zs["scores"].get(zs["category"], 0) > 0.80:
# #         category = zs["category"]
# #         valid_subcats = TAXONOMY.get(category, {})
# #         best_sub = "Other"
# #         best_sub_cnt = -1
# #         for sub in valid_subcats:
# #             if subcat_hits.get(sub, 0) > best_sub_cnt:
# #                 best_sub_cnt = subcat_hits[sub]
# #                 best_sub = sub
# #         subcategory = best_sub
       
# #         zs_conf = zs["scores"][category]
# #         severity = round(kw_severity * 0.6 + (zs_conf * 10) * 0.4, 2)
# #         confidence = round(min(1.0, zs_conf * 0.8 + 0.2), 3)
# #     else:
# #         category = kw_category
# #         subcategory = kw_subcategory
# #         severity = kw_severity
# #         best_hits = subcat_hits.get(subcategory, 0)
# #         confidence = min(1.0, best_hits * 0.15 + 0.2)
 
# #     return {
# #         "mtn_relevance": mtn_relevance,
# #         "category": category,
# #         "subcategory": subcategory,
# #         "severity": round(severity, 2),
# #         "confidence": round(confidence, 3),
# #         "entities": entities,
# #         "keyword_hits": subcat_hits,
# #     }
 
# def run_nlp(title: str, body: str) -> dict:
#     full_text = f"{title} {body}"
#     mtn_relevance = compute_mtn_relevance(full_text)
#     kw_category, kw_subcategory, kw_severity, subcat_hits = classify_risk_category_and_subcategory(full_text)
#     entities = extract_entities(full_text)
 
#     zs = _hf_zeroshot_category(full_text[:800])
#     if zs and zs["scores"].get(zs["category"], 0) > 0.80:
#         category = zs["category"]
#         valid_subcats = TAXONOMY.get(category, {})
#         best_sub = "Other"
#         best_sub_cnt = -1
#         for sub in valid_subcats:
#             if subcat_hits.get(sub, 0) > best_sub_cnt:
#                 best_sub_cnt = subcat_hits[sub]
#                 best_sub = sub
#         subcategory = best_sub
       
#         zs_conf = zs["scores"][category]
#         severity = round(kw_severity * 0.5 + (zs_conf * 10) * 0.5, 2)
#         confidence = round(min(1.0, zs_conf * 0.8 + 0.2), 3)
#     else:
#         category = kw_category
#         subcategory = kw_subcategory
#         severity = kw_severity
#         best_hits = subcat_hits.get(subcategory, 0)
#         confidence = min(1.0, best_hits * 0.15 + 0.2)
 
#     # Note: Sentiment is actually computed AFTER this by pipeline_service.py,
#     # but the severity and relevance calculated here are perfect and mathematically sound now.
 
#     return {
#         "mtn_relevance": mtn_relevance,
#         "category": category,
#         "subcategory": subcategory,
#         "severity": round(severity, 2),
#         "confidence": round(confidence, 3),
#         "entities": entities,
#         "keyword_hits": subcat_hits,
#     }
 


from __future__ import annotations
"""
NLP service — spaCy NER + keyword classifier + HF zero-shot category validation.
Supports dynamic MTN 2-layer universe mapping (6 Categories, 28 Clean Subcategories + Other).

RELEVANCE RULE (compute_mtn_relevance)
  1. GHANA FOCUS IS MANDATORY. An article with no Ghana signal scores 0.0 and is dropped.
     (Articles from the 14 trusted Ghana regulator / industry sources are Ghana-focused by definition.)
  2. Direct MTN mention + Ghana focus           → 0.85 – 1.00
  3. Ghana focus + telecom/regulatory topic     → 0.50 – 0.80  (topics come from MTN_KEYWORDS)
  4. Trusted regulator source, no topic match   → TRUSTED_SOURCE_FLOOR (0.50)
  5. Anything else                              → 0.0
"""

import logging
import math
import os
import re
from typing import Optional

try:
    from ..config.trusted_sources import TRUSTED_SOURCE_NAMES
except ImportError:  # pragma: no cover
    from app.config.trusted_sources import TRUSTED_SOURCE_NAMES

logger = logging.getLogger(__name__)

HF_TOKEN = os.environ.get("HF_TOKEN", "")
_ZEROSHOT_URL = "https://router.huggingface.co/hf-inference/models/facebook/bart-large-mnli"
_CANDIDATE_LABELS = ["strategic", "governance", "financial", "technology", "operational", "external"]

# ── spaCy (optional) ──────────────────────────────────────────────────────────

_nlp = None

def _get_nlp():
    global _nlp
    if _nlp is None:
        try:
            import spacy
            _nlp = spacy.load("en_core_web_sm")
            logger.info("spaCy en_core_web_sm loaded")
        except Exception as exc:
            logger.warning("spaCy not available (%s) — using keyword-only NER", exc)
            _nlp = False
    return _nlp if _nlp else None


# ── MTN relevance ─────────────────────────────────────────────────────────────

MTN_KEYWORDS = [
    "MTN Ghana", "MTN GH", "mtn.com.gh", "NCA Ghana", "National Communications Authority Ghana",
    "Telecom regulation Ghana", "SIM Registration Ghana", "Telecom Policy Ghana",
    "Telecommunications Ghana", "Telecom operator Ghana", "Mobile network operator Ghana", "MNO Ghana",
    "Mobile broadband Ghana", "Fixed broadband Ghana", "FTTH Ghana",
    "Fiber to the Home Ghana", "5G Ghana", "4G LTE Ghana", "Network expansion Ghana",
    "Network modernization Ghana", "Infrastructure sharing Ghana", "Tower infrastructure Ghana",
    "Roaming Ghana", "MVNO Ghana", "Mobile Virtual Network Operator Ghana", "eSIM fraud Ghana",
    "Mobile money fraud Ghana", "Subscription fraud Ghana", "Telecom fraud Ghana",
    "SIM swap fraud Ghana", "Mobile money Ghana", "Telecom Ghana", "Data Protection Commission Ghana",
    "Bank of Ghana", "Cyber Security Authority Ghana", "Ministry of Communications Ghana",
    "Ghana telecom market", "Mobile money interoperability Ghana", "SIM registration Ghana",
    "Digital Ghana Agenda", "Spectrum Ghana", "Cybersecurity Ghana", "Data Protection Ghana",
    "KYC Ghana", "eSIM Ghana", "Fraud Ghana", "SIM Swap Ghana", "AML Ghana",
    "Consumer Protection Ghana", "Regulatory Compliance Ghana", "Digital Identity Ghana",
    "Financial Crime Ghana", "Telecommunications Regulation Ghana", "Network Security Ghana",
    "Electronic Communications Act 2008 Act 775 Ghana", "Data Protection Act 2012 Act 843 Ghana",
    "Cybersecurity Act 2020 Act 1038 Ghana", "Spectrum licensing Ghana", "Quality of Service Ghana",
    "Telecommunications law Ghana", "Telecommunications policy Ghana",
    "Telecommunications compliance Ghana", "Telecommunications licensing Ghana",
    "Telecommunications cybersecurity Ghana", "Telecommunications consumer protection Ghana","GhIPSS",
    "Ghana Interbank Payment and Settlement Systems Limited","GhQR","Microsoft","Cyber Security Risk","Physical Security Risk",
    "Enterprise Risk","Business Continuity","Crisis Management","Insurance Risk","Legal and Regulatory Compliance",
    "Internal Controls","Operational Compliance","Data Privacy and Protection","Ethics Management","Money Transfer",
    "FInancial Services","Fintech","Ghana Banks","Huawei",
    "Huawei","Microsoft","Ericsson","Nokia","ZTE","IBM","Oracle","Google","Amazon Web Services (AWS)","Mastercard",
    "Telecommunications","5G","4G LTE","Fibre Optics","Network Infrastructure","Spectrum","Broadband","Network Outages",
    "Tower Infrastructure","IHS Towers","Fintech","Mobile Money","MTN MoMo","MobileMoney LTD","Digital Payments",
    "Mobile Wallet","Financial Inclusion","Digital Banking","Cross-border Remittances","Ant International",
    "National Communications Authority (NCA)","Bank of Ghana (BoG)","Data Protection Commission (DPC)",
    "Cyber Security Authority (CSA)","National Information Technology Agency (NITA)","Ghana Revenue Authority (GRA)",
    "Financial Intelligence Centre (FIC)","Securities and Exchange Commission (SEC)","Ghana Investment Promotion Centre (GIPC)",
    "Ghana Card / National Identification Authority (NIA)","Telecel Ghana","AT Ghana","Airtel Africa","Safaricom",
    "Cybersecurity","Data Privacy","SIM Registration","Mobile Money Fraud","Artificial Intelligence (AI)","Digital Transformation",
    "MTN Group","MTN Ghana","MTN Nigeria","MTN South Africa","Ambition 2030","Strategic Partnerships","Mergers and Acquisitions",
    "Market Competition","Telecom Investments","Digital Infrastructure","Infrastructure Sharing","Data Centres","Cloud Computing",
    "Satellite Internet","Starlink","Telecom Regulation","Regulatory Sanctions","Regulatory Compliance","Data Protection Act",
    "Electronic Communications Act","Significant Market Power","Interconnect Charges","Mobile Money Taxation","Telecom Licensing",
    "Consumer Protection","Network Downtime","Service Disruption","Network Congestion","Submarine Cable","Power Outages","Infrastructure Vandalism",
    "Network Resilience","Service Quality","Network Expansion","Operational Risk","MoMo Fraud","Anti-Money Laundering","Know Your Customer (KYC)",
    "Financial Crime","Digital Lending","Payment Systems","Mobile Money Interoperability","SIM Swap Fraud","Data Breach","Ransomware","Phishing",
    "Identity Theft","Third-Party Risk","Information Security","Business Continuity","MTN Business","MTN Enterprise","MTN Digital","MTN GlobalConnect",
    "Bayobab","Ayoba","Chenosis","Yellow Card","MFS Africa","Onafriq","Zeepay","Hubtel","ExpressPay","Flutterwave","Paystack","Interswitch","Visa","WorldRemit",
    "Remitly","Western Union","GSMA","ITU","ECOWAS","African Union","Ghana Chamber of Telecommunications","Ghana Fintech and Payments Association","Ghana Interbank Payment and Settlement Systems",
    "GhIPSS","Ghana Stock Exchange","South African Reserve Bank","African Development Bank","World Bank","International Monetary Fund","Ghana Statistical Service","Ghana Ministry of Communications",
    "Electronic Transactions Act","Payment Systems and Services Act","Anti-Money Laundering Act","Cybersecurity Act","Data Protection Regulation","Digital Identity Verification","Biometric Authentication",
    "Facial Recognition","eKYC","Customer Due Diligence","Enhanced Due Diligence","Sanctions Screening","Politically Exposed Persons","Transaction Monitoring","Suspicious Transaction Reporting",
    "Mobile Number Portability","SIM Card Cloning","SIM Box Fraud","International Revenue Share Fraud","Telecom Revenue Assurance","Revenue Leakage","Billing Fraud","Subscription Fraud","USSD Fraud",
    "Mobile Money Scams","Agent Banking","MoMo Agents","Merchant Payments","QR Code Payments","Contactless Payments","Open Banking","Banking APIs","API Security","Payment Gateway","Digital Wallet Security",
    "Core Banking Systems","Telecom Infrastructure Investment","Radio Access Network","Open RAN","Network Slicing","Edge Computing","Internet of Things","Machine-to-Machine Communication","Private 5G Networks",
    "Fixed Wireless Access","Satellite Connectivity","Low Earth Orbit Satellites","Subsea Cable Disruption","Cable Theft","Telecom Equipment Theft","Base Transceiver Station","Network Performance Monitoring","Call Drop Rate",
    "Data Speed","Quality of Experience","Customer Churn","Average Revenue Per User","Subscriber Growth","Market Share","Foreign Exchange Risk","Ghana Cedi Depreciation","Inflation","Interest Rate Risk","Energy Costs","Diesel Price","Power Supply Reliability",
    "Banking","Banks","Commercial Banks","Universal Banks","Central Banks","Investment Banks","Development Banks","Digital Banks","Neobanks","Microfinance Banks","Rural Banks","Community Banks","Islamic Banking","Retail Banking","Corporate Banking",
    "Wholesale Banking","Banking Industry","Banking Regulation","Banking Reforms","Banking Crisis","Banking Stability","Banking Supervision","Banking Consolidation","Banking Recapitalisation","Banking Licence","Banking Competition","Banking Technology",
    "Banking Transformation","Banking Infrastructure","Banking Services","Banking Operations","Banking Transactions","Banking Security","Banking Fraud","Banking Cyberattacks","Banking Data Breach","Banking System Failure","Banking Outage",
    "Banking Downtime","Banking System Upgrade","Banking Integration","Banking Automation","Banking Digitalisation","Banking Modernisation","Banking Expansion","Banking Acquisition","Banking Merger","Banking Investment",
    "Banking Partnership","Banking Collaboration","Banking Agreement","Banking Innovation","Banking Product Launch","Banking Service Launch","Banking Platform","Banking Application","Mobile Banking","Internet Banking",
    "Online Banking","Agency Banking","Branchless Banking","Open Finance","Embedded Finance","Banking as a Service","Banking API Integration","Real-Time Payments","Instant Payments","Interbank Transfers","Interbank Settlement",
    "Interbank Clearing","Payment Clearing","Payment Settlement","Payment Processing","Payment Switching","Payment Aggregators","Payment Service Providers","Payment Service Banks","Electronic Funds Transfer","Automated Clearing House",
    "Real-Time Gross Settlement","Central Bank Digital Currency","Digital Currency","Stablecoins","Tokenisation","Blockchain Payments","Distributed Ledger Technology","Bank Liquidity","Liquidity Crisis","Bank Insolvency","Non-Performing Loans",
    "Credit Risk","Loan Defaults","Bank Capital Adequacy","Banking Interest Rates","Banking Fees","Transaction Charges","Banking Tariffs","Deposit Insurance","Deposit Mobilisation","Financial Sector Reforms","Financial Sector Stability",
 
]

# Kept for other modules that import it (Ghana signals; see _GHANA_FOCUS_TERMS below)
GHANA_KEYWORDS = [
    "Ghana", "Accra", "Kumasi", "Cedi", "GHS", "NCA", "Bank of Ghana",
    "BoG", "AirtelTigo", "Vodafone Ghana", "telecom Ghana","Microsoft","MTN Ghana","Huawei Ghana"
]

# ── GLOBAL EXCEPTION ──────────────────────────────────────────────────────────
# World news that matters to MTN Ghana even without a Ghana mention: cybersecurity
# (vendor advisories, breaches, ransomware), Microsoft 365 / Copilot / Azure, AI, cloud,
# and telecom / network news. An article with NO Ghana focus is kept only if it matches
# one of these (whole word / phrase, case-insensitive). Ghana-focused articles are
# scored exactly as before. Add or remove words freely.
GLOBAL_KEYWORDS = [
    # cyber threats & advisories
    "CVE", "vulnerability", "vulnerabilities", "zero-day", "zero day", "exploit", "exploited",
    "actively exploited", "security update", "security advisory", "security patch", "patch tuesday",
    "out-of-band", "remote code execution", "authentication bypass", "privilege escalation",
    "code injection", "ransomware", "malware", "spyware", "infostealer", "backdoor", "botnet",
    "data breach", "data leak", "cyberattack", "cyber attack", "cyber-attack", "cybersecurity",
    "hackers", "hacked", "phishing", "DDoS", "supply chain attack", "threat actor", "APT",
    # vendors in our network / office estate
    "Cisco", "Fortinet", "FortiGate", "FortiOS", "Palo Alto Networks", "PAN-OS", "Juniper",
    "Ivanti", "Citrix", "NetScaler", "VMware", "Ericsson", "Nokia", "Huawei", "ZTE",
    # Microsoft & productivity (Office, Copilot)
    "Microsoft 365", "Office 365", "Copilot", "Azure", "Microsoft Teams", "Microsoft Outlook",
    "Exchange Server", "SharePoint", "Entra ID", "Microsoft Defender", "Intune",
    "Windows 10", "Windows 11", "Windows Server", "MSRC",
    # cloud & AI
    "AWS", "Amazon Web Services", "Google Cloud", "Cloudflare", "cloud outage",
    "artificial intelligence", "generative AI", "GenAI", "OpenAI", "ChatGPT", "AI agent", "AI agents",
    "AI model", "large language model", "LLM", "deepfake", "deepfakes",
    # telecom & networks
    "telecom", "telecoms", "telecommunications", "telco", "mobile operator", "network operator",
    "mobile network", "5G", "6G", "fibre", "fiber", "fibre optic", "submarine cable", "subsea cable",
    "undersea cable", "network outage", "internet outage", "internet disruption", "spectrum",
    "satellite internet", "Starlink", "SIM swap", "eSIM", "GSMA", "Open RAN", "base station",
    "mobile money",
]
GLOBAL_RELEVANCE_BASE = 0.5    # one global keyword = just enough to be kept (threshold is 0.5)
GLOBAL_RELEVANCE_MAX = 0.7     # stays below Ghana topic news (up to 0.8) and MTN news (0.85+)

# Score tuning
TRUSTED_SOURCE_FLOOR = 0.5     # relevance given to a trusted regulator post with no keyword hit


def _word_re(term: str) -> re.Pattern:
    """Whole-word / whole-phrase, case-insensitive match (so 'BoG' never matches 'bogus')."""
    return re.compile(r"(?<![a-z0-9])" + re.escape(term.strip().lower()) + r"(?![a-z0-9])")


def _topic_from_keyword(kw: str) -> str:
    """
    Turn a '<topic> Ghana' keyword into just the topic, because Ghana focus is checked
    separately and the words are rarely adjacent in real text.
      "Telecom regulation Ghana" → "Telecom regulation"      "Ghana telecom market" → "telecom market"
      "Bank of Ghana"            → "Bank of Ghana" (kept whole)
    """
    k = re.sub(r"\s+", " ", kw.strip())
    low = k.lower()
    if low.endswith(" ghana"):
        topic = k[:-6].strip()
        return k if topic.lower().endswith(" of") else topic
    if low.startswith("ghana "):
        return k[6:].strip()
    return k


def _build_topic_patterns() -> list[tuple[str, re.Pattern]]:
    seen: dict[str, re.Pattern] = {}
    for kw in MTN_KEYWORDS:
        topic = _topic_from_keyword(kw)
        low = topic.lower()
        if not topic or low.startswith("mtn"):
            continue                       # MTN mentions are handled by _MTN_RE
        if low not in seen:
            seen[low] = _word_re(topic)
    # longest phrases first so specific matches are counted before generic ones
    return sorted(seen.items(), key=lambda kv: -len(kv[0]))


_TOPIC_PATTERNS = _build_topic_patterns()
_MTN_RE = re.compile(r"(?<![a-z0-9])mtn(?![a-z0-9])")
_GLOBAL_PATTERNS = [_word_re(k) for k in dict.fromkeys(k.lower() for k in GLOBAL_KEYWORDS if k.strip())]


def global_keyword_hits(text_lower: str) -> int:
    """How many GLOBAL_KEYWORDS appear in the (lower-cased) text."""
    return sum(1 for pat in _GLOBAL_PATTERNS if pat.search(text_lower))


def _global_relevance(text_lower: str) -> float:
    """Relevance for world news with no Ghana focus: 0 unless it matches GLOBAL_KEYWORDS."""
    hits = global_keyword_hits(text_lower)
    if not hits:
        return 0.0
    return round(min(GLOBAL_RELEVANCE_MAX, GLOBAL_RELEVANCE_BASE + (hits - 1) * 0.05), 3)

# Strong Ghana signals. Standalone "NCA"/"BoG" are NOT enough on their own
# (the UK National Crime Agency is also "NCA"), so they need telecom/bank context.
_GHANA_FOCUS_TERMS = [
    "ghana", "ghanaian", "accra", "kumasi", "takoradi", "tamale", "cedi", "cedis",
    "ghs", "gh¢", "gh₵", "airteltigo",
]
_GHANA_FOCUS_RE = re.compile(
    r"(?<![a-z0-9])(?:" + "|".join(re.escape(t) for t in _GHANA_FOCUS_TERMS) + r")(?![a-z0-9])"
)
_NCA_RE = re.compile(r"(?<![a-z0-9])nca(?![a-z0-9])")
_NCA_CONTEXT_RE = re.compile(r"communications authority|telecom|spectrum|\bsim\b|licen[cs]e|tower|mobile")
_BOG_RE = re.compile(r"(?<![a-z0-9])bog(?![a-z0-9])")
_BOG_CONTEXT_RE = re.compile(r"cedi|central bank|monetary|policy rate|bank of")


def _is_trusted_source(source_name: Optional[str]) -> bool:
    return bool(source_name) and source_name.strip().lower() in TRUSTED_SOURCE_NAMES


def _has_ghana_focus(text_lower: str) -> bool:
    if _GHANA_FOCUS_RE.search(text_lower):
        return True
    if _NCA_RE.search(text_lower) and _NCA_CONTEXT_RE.search(text_lower):
        return True
    if _BOG_RE.search(text_lower) and _BOG_CONTEXT_RE.search(text_lower):
        return True
    return False


def is_global_article(title: Optional[str], body: Optional[str] = "", source_name: Optional[str] = None) -> bool:
    """
    True for world news kept only through the GLOBAL EXCEPTION (no Ghana focus and not
    from a trusted Ghana source). Used for the "Global" label on the News Feed, alerts and emails.
    Uses the same text as the pipeline: title + body.
    """
    return _is_global_text(f"{title or ''} {body or ''}".lower(), source_name)


def _is_global_text(text_lower: str, source_name: Optional[str] = None) -> bool:
    """No Ghana focus, not a trusted Ghana source, and no MTN mention (MTN news is never 'Global')."""
    return not (_is_trusted_source(source_name) or _has_ghana_focus(text_lower) or _MTN_RE.search(text_lower))


# Words that mark a real threat / incident. Used to rank global stories for the email, so an
# actual vulnerability or outage beats a product announcement that merely names many products.
GLOBAL_RISK_TERMS = [
    "vulnerability", "vulnerabilities", "CVE", "zero-day", "zero day", "exploit", "exploited",
    "actively exploited", "patch", "security update", "out-of-band", "remote code execution",
    "authentication bypass", "privilege escalation", "code injection", "ransomware", "malware",
    "breach", "data leak", "cyberattack", "cyber attack", "attack", "hacked", "hackers", "phishing",
    "DDoS", "outage", "disruption", "down", "cable cut", "fibre cut", "fiber cut", "critical",
]
_GLOBAL_RISK_PATTERNS = [_word_re(k) for k in dict.fromkeys(k.lower() for k in GLOBAL_RISK_TERMS)]


def global_risk_signal(title: Optional[str], body: Optional[str] = "") -> int:
    """
    Threat / incident strength of a global story. Words in the HEADLINE count far more
    (real advisories and incidents say so in the headline; a product post may only
    mention 'attack' somewhere in its body).
    """
    def hits(text: str) -> int:
        low = (text or "").lower()
        return sum(1 for pat in _GLOBAL_RISK_PATTERNS if pat.search(low))
    return min(3, hits(title)) * 10 + min(3, hits(body))


# Global news is always filed under technology, in the closest of these subcategories
GLOBAL_CATEGORY = "technology"
GLOBAL_SUBCATEGORIES = ["Information Security", "Network", "Information Technology"]


def global_tech_subcategory(subcat_hits: dict) -> str:
    """Best-matching technology subcategory for a global article (default: Information Security)."""
    best = max(GLOBAL_SUBCATEGORIES, key=lambda s: subcat_hits.get(s, 0))
    return best if subcat_hits.get(best, 0) > 0 else GLOBAL_SUBCATEGORIES[0]


def compute_mtn_relevance(text: str, source_name: Optional[str] = None) -> float:
    """
    Returns 0.0–1.0. Ghana focus is mandatory (see module docstring).
    source_name lets articles from the 14 trusted Ghana sources count as Ghana-focused.
    """
    text_lower = (text or "").lower()
    trusted = _is_trusted_source(source_name)

    if not (trusted or _has_ghana_focus(text_lower)):
        # GLOBAL EXCEPTION: world cyber / tech / AI / telecom news (see GLOBAL_KEYWORDS)
        return _global_relevance(text_lower)

    has_mtn = bool(_MTN_RE.search(text_lower))
    topic_hits = sum(1 for _, pat in _TOPIC_PATTERNS if pat.search(text_lower))

    if has_mtn:
        return round(min(1.0, 0.85 + topic_hits * 0.03), 3)
    if topic_hits:
        return round(min(0.8, 0.5 + topic_hits * 0.1), 3)
    if trusted:
        return TRUSTED_SOURCE_FLOOR
    return 0.0


# ── Risk taxonomy classification (2-layer MTN Universe - No Numbering) ─────────

TAXONOMY = {
    "strategic": {
        "Strategic & Execution": [
            "portfolio", "strategic execution", "top strategic", "strategic initiatives",
            "business execution", "corporate goals", "vision 2025", "long-term objectives",
            "strategic direction", "execution failure"
        ],
        "Regulatory & Stakeholders": [
            "regulatory change", "nca", "communications authority", "legislation", "influence regulation",
            "government stakeholder", "policy maker", "stakeholders", "regulatory requirements"
        ],
        "Products and Innovation": [
            "innovation", "industry development", "disruptive tech", "new products",
            "product launch", "market disruption", "telecom services", "digital solutions"
        ],
        "M&A, Divestitures and Strategic Partnerships": [
            "merger", "acquisition", "divestiture", "disposal", "joint venture", "takeover",
            "strategic partnership", "m&a", "partnership management"
        ]
    },
    "governance": {
        "Compliance": [
            "compliance", "non-compliance", "laws", "regulations", "internal policy", "procedures",
            "audit findings", "regulatory compliance", "policy breach"
        ],
        "Internal Control Environment": [
            "internal control", "mitigate", "remediation", "audit control", "control failure",
            "process gaps", "control environment"
        ],
        "Fraud and Financial Crime": [
            "fraud", "financial crime", "embezzlement", "bribe", "corruption", "laundering", "aml",
            "insider threat", "scam"
        ],
        "Governance": [
            "board of directors", "decision-making", "governance structure", "fiduciary duty",
            "governance failure", "shareholder meeting", "executive management"
        ],
        "Social and Ethics": [
            "ethics", "ethical standards", "social expectation", "environmental expectation",
            "whistleblower", "code of conduct", "social responsibility", "csr"
        ]
    },
    "financial": {
        "Financial Markets": [
            "exchange rate", "volatility", "cedi", "forex", "fx", "dollar", "currency", "devaluation",
            "depreciation", "appreciation", "currency hedging"
        ],
        "Liquidity and Funding": [
            "liquidity", "short-term", "funding cost", "debt repayment", "credit facility",
            "capital structure", "obligations", "interest rate", "cash flow"
        ],
        "Tax": [
            "tax", "taxation", "gra", "ghana revenue authority", "transfer pricing", "tax audit",
            "customs", "vat", "corporate tax"
        ],
        "Financial Accounting and Reporting": [
            "accounting", "reporting error", "inaccuracy", "audit restatement", "ifrs", "financial statements",
            "accounting standards"
        ],
        "Credit Risk": [
            "credit risk", "counterparty", "default", "bad debt", "receivable", "debt collection",
            "borrower default"
        ],
        "Financial Performance & Returns": [
            "revenue", "profit", "ebitda", "arpu", "shareholder expectation", "earnings", "dividend",
            "financial health", "returns"
        ]
    },
    "technology": {
        "Network": [
            "network performance", "outage", "downtime", "fibre cut", "4g", "5g", "spectrum",
            "cell tower", "base station", "signal", "telecom network", "bts"
        ],
        "Information Technology": [
            "information technology", "system failure", "legacy system", "software bug", "billing system",
            "it infrastructure", "erp", "migration"
        ],
        "Information Security": [
            "information security", "cybersecurity", "cyber attack", "data breach", "hack", "ransomware",
            "confidentiality", "credentials leak", "phishing"
        ]
    },
    "operational": {
        "Supply Chain": [
            "supply chain", "vendor", "supplier", "procurement", "inventory shortage", "logistics",
            "single-source"
        ],
        "Sales and Distribution": [
            "sales", "distribution", "inventory", "customer onboarding", "sim registration",
            "agents", "distributor", "dealer"
        ],
        "Customer Experience": [
            "customer experience", "customer satisfaction", "churn", "service level", "cx",
            "customer care", "nps", "complaints"
        ],
        "Continuity Risk": [
            "business continuity", "disaster recovery", "resilience", "major disruption",
            "crisis management"
        ],
        "Human Capital": [
            "human capital", "talent retention", "key person", "strike", "labor dispute", "skills",
            "recruitment", "turnover"
        ],
        "Environment": [
            "carbon footprint", "waste management", "climate change", "flooding", "environmental impact",
            "green energy", "e-waste"
        ],
        "Reputation, Branding and Marketing": [
            "reputation", "brand damage", "marketing campaign", "pr", "public relations",
            "negative publicity", "backlash", "controversy"
        ]
    },
    "external": {
        "Competition": [
            "competition", "competitor", "vodafone", "telecel", "airteltigo", "market share",
            "price war", "pricing pressure", "rivalry"
        ],
        "Legal": [
            "legal", "contractual", "litigation", "lawsuit", "court", "arbitration", "dispute",
            "legal counsel", "damages"
        ],
        "Political and Macroeconomy": [
            "political", "macroeconomic", "gdp", "election", "inflation", "monetary policy",
            "sovereign rating", "government debt", "npp", "ndc"
        ]
    }
}

CATEGORY_WEIGHTS = {
    "strategic": 1.2,
    "financial": 1.1,
    "technology": 1.1,
    "operational": 1.0,
    "governance": 0.9,
    "external": 0.8,
}


def classify_risk_category_and_subcategory(text: str) -> tuple[str, str, float, dict]:
    """
    Classifies risk into one of MTN's categories using logarithmic diminishing returns.
    """
    text_lower = text.lower()
    subcat_hits = {}

    for cat, subcats in TAXONOMY.items():
        for subcat, keywords in subcats.items():
            count = 0
            for kw in keywords:
                pattern = re.compile(r'\b' + re.escape(kw.lower()) + r'\b')
                count += len(pattern.findall(text_lower))
            subcat_hits[subcat] = count

    best_subcat = None
    best_subcat_count = 0
    for subcat, count in subcat_hits.items():
        if count > best_subcat_count:
            best_subcat_count = count
            best_subcat = subcat

    if best_subcat_count == 0 or not best_subcat:
        return "other", "Other", 1.0, subcat_hits

    best_cat = "other"
    for cat, subcats in TAXONOMY.items():
        if best_subcat in subcats:
            best_cat = cat
            break

    weight = CATEGORY_WEIGHTS.get(best_cat, 1.0)

    # Logarithmic diminishing returns.
    # 1 hit = ~2.0, 3 hits = ~4.0, 7 hits = ~6.0. Caps naturally, prevents long-article spam.
    log_score = math.log2(best_subcat_count + 1) * 2.0
    raw_score = min(10.0, log_score * weight)

    return best_cat, best_subcat, round(raw_score, 2), subcat_hits


# ── spaCy NER ─────────────────────────────────────────────────────────────────

def extract_entities(text: str) -> dict:
    nlp = _get_nlp()
    entities = {
        "orgs": [],
        "money": [],
        "locations": [],
        "persons": []
    }

    # 1. Let spaCy find dynamic entities if available
    if nlp:
        try:
            doc = nlp(text[:5000])
            entities["orgs"] = [ent.text for ent in doc.ents if ent.label_ == "ORG"][:10]
            entities["money"] = [ent.text for ent in doc.ents if ent.label_ == "MONEY"][:10]
            entities["locations"] = [ent.text for ent in doc.ents if ent.label_ in ("GPE", "LOC")][:10]
            entities["persons"] = [ent.text for ent in doc.ents if ent.label_ == "PERSON"][:10]
        except Exception as exc:
            logger.warning("spaCy NER failed: %s", exc)

    # 2. Always ensure "MTN Ghana" is the first Named Entity Organization
    if "MTN Ghana" not in entities["orgs"]:
        entities["orgs"].insert(0, "MTN Ghana")

    # 3. Deduplicate lists just in case spaCy also found "MTN Ghana"
    entities["orgs"] = list(dict.fromkeys(entities["orgs"]))
    entities["money"] = list(dict.fromkeys(entities["money"]))
    entities["locations"] = list(dict.fromkeys(entities["locations"]))
    entities["persons"] = list(dict.fromkeys(entities["persons"]))

    return entities


# ── HF Zero-shot category classifier ─────────────────────────────────────────

def _hf_zeroshot_category(text: str) -> dict | None:
    if not HF_TOKEN:
        return None
    try:
        import requests
        resp = requests.post(
            _ZEROSHOT_URL,
            headers={"Authorization": f"Bearer {HF_TOKEN}"},
            json={
                "inputs": text[:800],
                "parameters": {"candidate_labels": _CANDIDATE_LABELS, "multi_label": False},
            },
            timeout=20,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        labels = data.get("labels", [])
        scores = data.get("scores", [])
        if not labels:
            return None
        score_dict = {l: round(s, 4) for l, s in zip(labels, scores)}
        top_cat = max(score_dict, key=score_dict.get)
        return {"category": top_cat, "scores": score_dict}
    except Exception as exc:
        logger.debug("HF zero-shot failed: %s", exc)
        return None


# ── Main entry point ──────────────────────────────────────────────────────────

def run_nlp(title: str, body: str, source_name: Optional[str] = None) -> dict:
    full_text = f"{title} {body}"
    mtn_relevance = compute_mtn_relevance(full_text, source_name)
    kw_category, kw_subcategory, kw_severity, subcat_hits = classify_risk_category_and_subcategory(full_text)
    entities = extract_entities(full_text)

    zs = _hf_zeroshot_category(full_text[:800])
    if zs and zs["scores"].get(zs["category"], 0) > 0.80:
        category = zs["category"]
        valid_subcats = TAXONOMY.get(category, {})
        best_sub = "Other"
        best_sub_cnt = -1
        for sub in valid_subcats:
            if subcat_hits.get(sub, 0) > best_sub_cnt:
                best_sub_cnt = subcat_hits[sub]
                best_sub = sub
        subcategory = best_sub

        zs_conf = zs["scores"][category]
        severity = round(kw_severity * 0.5 + (zs_conf * 10) * 0.5, 2)
        confidence = round(min(1.0, zs_conf * 0.8 + 0.2), 3)
    else:
        category = kw_category
        subcategory = kw_subcategory
        severity = kw_severity
        best_hits = subcat_hits.get(subcategory, 0)
        confidence = min(1.0, best_hits * 0.15 + 0.2)

    # GLOBAL news (world cyber / tech / AI / telecom, no Ghana angle) is always technology
    if mtn_relevance > 0 and _is_global_text(full_text.lower(), source_name):
        category = GLOBAL_CATEGORY
        subcategory = global_tech_subcategory(subcat_hits)

    # Note: Sentiment is computed AFTER this by pipeline_service.py.

    return {
        "mtn_relevance": mtn_relevance,
        "category": category,
        "subcategory": subcategory,
        "severity": round(severity, 2),
        "confidence": round(confidence, 3),
        "entities": entities,
        "keyword_hits": subcat_hits,
    }
