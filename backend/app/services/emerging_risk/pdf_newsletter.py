"""
MTN-themed PDF newsletter for Emerging Risks (reportlab).

render_newsletter_pdf(report, path, issue_number, generated_at) writes the PDF.

Layout
  Cover band (black + MTN yellow) - title, issue, period
  Key figures (articles, trigger events, active areas, rising signals)
  1. Executive summary
  2. Risk dashboard   (baseline rating / velocity next to the news-based signal)
  3. Trigger events   (if any)
  4. Articles grouped by risk area  (badge, title link, scenario, implications, actions)
  5. Link to the Emerging Risk page + legends
"""
from __future__ import annotations

import os
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, NextPageTemplate, PageTemplate,
    Paragraph, Spacer, Table, TableStyle,
)

# ── MTN palette ───────────────────────────────────────────────────────────────
MTN_YELLOW = colors.HexColor("#FFCC00")
MTN_YELLOW_SOFT = colors.HexColor("#FFF6CC")
MTN_BLACK = colors.HexColor("#111111")
INK = colors.HexColor("#1F2328")
MUTED = colors.HexColor("#5F6670")
LINE = colors.HexColor("#E3E3E3")
ZEBRA = colors.HexColor("#FAFAF7")
LINK = colors.HexColor("#0B5CAD")

RATING_COLORS = {
    "critical": (colors.HexColor("#7A0E0E"), colors.white),
    "high": (colors.HexColor("#D93025"), colors.white),
    "medium": (colors.HexColor("#F29900"), MTN_BLACK),
    "low": (colors.HexColor("#1E8E3E"), colors.white),
}
TREND_COLORS = {
    "upward": colors.HexColor("#D93025"),
    "downward": colors.HexColor("#1E8E3E"),
    "no_change": colors.HexColor("#6B7280"),
    "new": MTN_BLACK,
}
TREND_TEXT = {"upward": "Upward", "downward": "Downward", "no_change": "No change", "new": "New"}
IMPLICATION_COLORS = {
    "revenue": colors.HexColor("#B26A00"),
    "operational": colors.HexColor("#1A5FB4"),
    "regulatory": colors.HexColor("#6B3FA0"),
    "reputational": colors.HexColor("#C2185B"),
    "customer": colors.HexColor("#00796B"),
    "security": colors.HexColor("#C62828"),
}

# ── Fonts: Arial (Windows / macOS) when available, else built-in Helvetica ───
_FONT_CANDIDATES = [
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/ariali.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
     "/System/Library/Fonts/Supplemental/Arial Italic.ttf"),
    ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf", "/Library/Fonts/Arial Italic.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"),
]
FONT, FONT_BOLD, FONT_ITALIC = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"
_TTF = False


def _register_fonts() -> None:
    global FONT, FONT_BOLD, FONT_ITALIC, _TTF
    if _TTF:
        return
    for regular, bold, italic in _FONT_CANDIDATES:
        if all(os.path.exists(p) for p in (regular, bold, italic)):
            try:
                pdfmetrics.registerFont(TTFont("ER-Regular", regular))
                pdfmetrics.registerFont(TTFont("ER-Bold", bold))
                pdfmetrics.registerFont(TTFont("ER-Italic", italic))
                pdfmetrics.registerFontFamily("ER", normal="ER-Regular", bold="ER-Bold", italic="ER-Italic",
                                              boldItalic="ER-Bold")
                FONT, FONT_BOLD, FONT_ITALIC, _TTF = "ER-Regular", "ER-Bold", "ER-Italic", True
                return
            except Exception:  # noqa: BLE001 - fall back to Helvetica
                continue


def _safe(text) -> str:
    """Escape for reportlab markup; with Helvetica, map characters it cannot draw."""
    s = str(text or "")
    # AI text often uses typographic hyphens / spaces that Arial cannot draw (shown as boxes)
    s = (s.replace("‐", "-").replace("‑", "-").replace("‒", "-").replace("−", "-")
         .replace(" ", " ").replace(" ", " ").replace("​", ""))
    if not _TTF:
        s = (s.replace("↑", "^").replace("↓", "v").replace("⇔", "<>").replace("●", "*")
             .replace("₵", "GHS ").replace("≥", ">=").replace("≤", "<="))
        s = unicodedata.normalize("NFKC", s).encode("cp1252", errors="replace").decode("cp1252")
    return escape(s)


def _fmt_date(iso: Optional[str]) -> str:
    if not iso:
        return "date unknown"
    try:
        return datetime.fromisoformat(iso).strftime("%d %b %Y")
    except ValueError:
        return iso[:10]


# ── Small drawn elements ──────────────────────────────────────────────────────

class Chip(Flowable):
    """Rounded label, e.g. a rating ('High') or a risk badge ('ER7 · e-Cedi')."""

    def __init__(self, text: str, bg, fg=colors.white, size: float = 7.5, bold: bool = True, pad: float = 4):
        super().__init__()
        self.text, self.bg, self.fg, self.size, self.bold, self.pad = text, bg, fg, size, bold, pad
        self.font = FONT_BOLD if bold else FONT
        self.width = pdfmetrics.stringWidth(text, self.font, size) + 2 * pad
        self.height = size + 5

    def wrap(self, *_):
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.setFillColor(self.bg)
        c.roundRect(0, 0, self.width, self.height, self.height / 2.4, stroke=0, fill=1)
        c.setFillColor(self.fg)
        c.setFont(self.font, self.size)
        c.drawString(self.pad, 3.2, self.text)


class TrendMark(Flowable):
    """Drawn trend symbol (↑ upward, ↓ downward, ⇔ no change, ● new) + label."""

    def __init__(self, trend: str, size: float = 8):
        super().__init__()
        self.trend, self.size = trend, size
        self.label = TREND_TEXT.get(trend, trend)
        self.width = 13 + pdfmetrics.stringWidth(self.label, FONT_BOLD, size)
        self.height = size + 4

    def wrap(self, *_):
        return self.width, self.height

    def draw(self):
        c = self.canv
        col = TREND_COLORS.get(self.trend, MUTED)
        c.setFillColor(col)
        c.setStrokeColor(col)
        mid = self.height / 2
        if self.trend == "upward":
            p = c.beginPath(); p.moveTo(1, mid - 4); p.lineTo(9, mid - 4); p.lineTo(5, mid + 4); p.close()
            c.drawPath(p, stroke=0, fill=1)
        elif self.trend == "downward":
            p = c.beginPath(); p.moveTo(1, mid + 4); p.lineTo(9, mid + 4); p.lineTo(5, mid - 4); p.close()
            c.drawPath(p, stroke=0, fill=1)
        elif self.trend == "new":
            c.circle(5, mid, 3.6, stroke=0, fill=1)
        else:  # no change: double-headed arrow
            c.setLineWidth(1.4)
            c.line(3, mid, 8, mid)
            p = c.beginPath(); p.moveTo(0, mid); p.lineTo(3.5, mid + 3); p.lineTo(3.5, mid - 3); p.close()
            c.drawPath(p, stroke=0, fill=1)
            p = c.beginPath(); p.moveTo(11, mid); p.lineTo(7.5, mid + 3); p.lineTo(7.5, mid - 3); p.close()
            c.drawPath(p, stroke=0, fill=1)
        c.setFillColor(INK)
        c.setFont(FONT_BOLD, self.size)
        c.drawString(13, mid - self.size / 2 + 1, self.label)


class Inline(Flowable):
    """Lay several small flowables side by side (chips on one line)."""

    def __init__(self, items: list, gap: float = 4):
        super().__init__()
        self.items, self.gap = items, gap

    def wrap(self, *_):
        sizes = [i.wrap(0, 0) for i in self.items]
        self.width = sum(w for w, _ in sizes) + self.gap * max(len(sizes) - 1, 0)
        self.height = max((h for _, h in sizes), default=0)
        return self.width, self.height

    def draw(self):
        x = 0
        for item in self.items:
            w, h = item.wrap(0, 0)
            item.drawOn(self.canv, x, (self.height - h) / 2)
            x += w + self.gap


def _rating_chip(rating: str) -> Chip:
    bg, fg = RATING_COLORS.get((rating or "").lower(), (MUTED, colors.white))
    return Chip(rating or "-", bg, fg)


# ── Styles ────────────────────────────────────────────────────────────────────

def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("base", fontName=FONT, fontSize=9, leading=12.5, textColor=INK, alignment=TA_LEFT)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=7.5, leading=10, textColor=MUTED),
        "h1": ParagraphStyle("h1", parent=base, fontName=FONT_BOLD, fontSize=14, leading=18, textColor=MTN_BLACK,
                             spaceBefore=8, spaceAfter=6),
        "area": ParagraphStyle("area", parent=base, fontName=FONT_BOLD, fontSize=11, leading=14, textColor=colors.white),
        "area_sub": ParagraphStyle("area_sub", parent=base, fontSize=7.5, leading=10, textColor=colors.HexColor("#D9D9D9")),
        "title": ParagraphStyle("title", parent=base, fontName=FONT_BOLD, fontSize=10.5, leading=13.5),
        "label": ParagraphStyle("label", parent=base, fontName=FONT_BOLD, fontSize=7.5, leading=10,
                                textColor=MUTED, spaceBefore=4),
        "summary": ParagraphStyle("summary", parent=base, fontSize=10, leading=14.5),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8, leading=10.5),
        "cell_b": ParagraphStyle("cell_b", parent=base, fontName=FONT_BOLD, fontSize=8, leading=10.5),
        "th": ParagraphStyle("th", parent=base, fontName=FONT_BOLD, fontSize=7.5, leading=9.5, textColor=MTN_YELLOW),
        "stat_n": ParagraphStyle("stat_n", parent=base, fontName=FONT_BOLD, fontSize=20, leading=23, textColor=MTN_BLACK),
        "stat_l": ParagraphStyle("stat_l", parent=base, fontSize=7.5, leading=9.5, textColor=MUTED),
    }


# ── Page decoration ───────────────────────────────────────────────────────────

PAGE_W, PAGE_H = A4
MARGIN = 16 * mm
COVER_H = 62 * mm


def _draw_mark(c, x: float, y: float, logo_path: str, org: str) -> None:
    if logo_path and os.path.exists(logo_path):
        try:
            c.drawImage(logo_path, x, y, width=26 * mm, height=16 * mm, preserveAspectRatio=True, mask="auto")
            return
        except Exception:  # noqa: BLE001 - fall back to the text mark
            pass
    c.setFillColor(MTN_YELLOW)
    c.ellipse(x, y, x + 26 * mm, y + 15 * mm, stroke=0, fill=1)
    c.setFillColor(MTN_BLACK)
    c.setFont(FONT_BOLD, 17)
    c.drawCentredString(x + 13 * mm, y + 5.2 * mm, (org.split() or ["MTN"])[0][:4].upper())


def _cover(meta: dict):
    def draw(c, doc):
        c.saveState()
        top = PAGE_H - COVER_H
        c.setFillColor(MTN_BLACK)
        c.rect(0, top, PAGE_W, COVER_H, stroke=0, fill=1)
        c.setFillColor(MTN_YELLOW)
        c.rect(0, top - 3 * mm, PAGE_W, 3 * mm, stroke=0, fill=1)
        _draw_mark(c, MARGIN, PAGE_H - 26 * mm, meta["logo_path"], meta["org"])
        c.setFillColor(MTN_YELLOW)
        c.setFont(FONT_BOLD, 9)
        c.drawString(MARGIN + 31 * mm, PAGE_H - 15 * mm, f"{meta['org'].upper()} · ENTERPRISE RISK MANAGEMENT")
        c.setFillColor(colors.white)
        c.setFont(FONT, 8.5)
        c.drawString(MARGIN + 31 * mm, PAGE_H - 20.5 * mm, "Emerging risk newsletter")
        c.setFont(FONT_BOLD, 30)
        c.drawString(MARGIN, top + 20 * mm, meta["title"])
        c.setFont(FONT, 11)
        c.setFillColor(colors.HexColor("#D9D9D9"))
        c.drawString(MARGIN, top + 11 * mm, f"Issue {meta['issue']}  ·  {meta['period']}")
        c.setFillColor(MTN_YELLOW)
        c.setFont(FONT_BOLD, 9)
        c.drawRightString(PAGE_W - MARGIN, top + 11 * mm, f"Published {meta['published']}")
        c.restoreState()
        _footer(c, doc, meta)
    return draw


def _later(meta: dict):
    def draw(c, doc):
        c.saveState()
        c.setFillColor(MTN_YELLOW)
        c.rect(0, PAGE_H - 9 * mm, PAGE_W, 9 * mm, stroke=0, fill=1)
        c.setFillColor(MTN_BLACK)
        c.setFont(FONT_BOLD, 8)
        c.drawString(MARGIN, PAGE_H - 5.8 * mm, f"{meta['org']} · {meta['title']}")
        c.setFont(FONT, 8)
        c.drawRightString(PAGE_W - MARGIN, PAGE_H - 5.8 * mm, f"Issue {meta['issue']} · {meta['period']}")
        c.restoreState()
        _footer(c, doc, meta)
    return draw


def _footer(c, doc, meta: dict) -> None:
    c.saveState()
    c.setStrokeColor(LINE)
    c.setLineWidth(0.6)
    c.line(MARGIN, 12 * mm, PAGE_W - MARGIN, 12 * mm)
    c.setFillColor(MUTED)
    c.setFont(FONT, 7)
    c.drawString(MARGIN, 8 * mm, meta["classification"])
    c.drawRightString(PAGE_W - MARGIN, 8 * mm, f"Page {doc.page}")
    c.restoreState()


# ── Sections ──────────────────────────────────────────────────────────────────

def _section(title: str, st: dict) -> list:
    bar = Table([[""]], colWidths=[18 * mm], rowHeights=[1.6 * mm],
                style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), MTN_YELLOW)]))
    bar.hAlign = "LEFT"
    return [CondPageBreak(40 * mm), Spacer(1, 4 * mm), bar, Spacer(1, 1.5 * mm), Paragraph(_safe(title), st["h1"])]


def _key_figures(report: dict, st: dict, width: float) -> Table:
    dash = report["dashboard"]
    figures = [
        (report["articleCount"], "relevant articles"),
        (report["triggerCount"], "trigger events"),
        (sum(1 for r in dash if r["article_count"]), f"of {len(dash)} risk areas active"),
        (sum(1 for r in dash if r["signal_trend"] in ("upward", "new")), "areas with rising / new signal"),
    ]
    # each cell holds a list of two flowables (number + label)
    cells = [[Paragraph(str(n), st["stat_n"]), Paragraph(_safe(lbl), st["stat_l"])] for n, lbl in figures]
    t = Table([cells], colWidths=[width / 4] * 4)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.6, LINE),
        ("LINEAFTER", (0, 0), (-2, -1), 0.6, LINE),
        ("LINEABOVE", (0, 0), (-1, 0), 2.2, MTN_YELLOW),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
    ]))
    return t


def _summary_box(text: str, st: dict, width: float) -> Table:
    t = Table([[Paragraph(_safe(text), st["summary"])]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), MTN_YELLOW_SOFT),
        ("LINEBEFORE", (0, 0), (0, -1), 4, MTN_BLACK),
        ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    return t


def _dashboard(report: dict, st: dict, width: float) -> Table:
    head = ["ID", "Emerging risk area", "Baseline\nrating", "Baseline\nvelocity", "News signal\n(this period)",
            "Suggested\nvelocity", "Articles", "Triggers"]
    rows = [[Paragraph(_safe(h).replace("\n", "<br/>"), st["th"]) for h in head]]
    for r in report["dashboard"]:
        sugg = r["suggested_velocity"] or "–"
        sugg_style = st["cell_b"] if r["suggested_velocity"] and r["suggested_velocity"] != r["baseline_velocity"] else st["cell"]
        rows.append([
            Paragraph(_safe(r["id"]), st["cell_b"]),
            Paragraph(f"<b>{_safe(r['short_label'])}</b><br/><font size=6.8 color='#5F6670'>{_safe(r['name'])}</font>", st["cell"]),
            _rating_chip(r["baseline_rating"]),
            Paragraph(_safe(r["baseline_velocity"]), st["cell"]),
            TrendMark(r["signal_trend"]),
            Paragraph(_safe(sugg), sugg_style),
            Paragraph(f"{r['article_count']} <font size=6.8 color='#5F6670'>(prev {r['previous_article_count']})</font>", st["cell"]),
            Paragraph(f"<b>{r['trigger_count']}</b>" if r["trigger_count"] else "0", st["cell"]),
        ])
    widths = [10 * mm, None, 17 * mm, 16 * mm, 24 * mm, 17 * mm, 18 * mm, 14 * mm]
    fixed = sum(w for w in widths if w)
    widths[1] = width - fixed
    t = Table(rows, colWidths=widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), MTN_BLACK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    for i in range(1, len(rows)):
        if i % 2 == 0:
            style.append(("BACKGROUND", (0, i), (-1, i), ZEBRA))
        if report["dashboard"][i - 1]["trigger_count"]:
            style.append(("LINEBEFORE", (0, i), (0, i), 3, colors.HexColor("#D93025")))
    t.setStyle(TableStyle(style))
    return t


def _trigger_cards(report: dict, st: dict, width: float) -> list:
    out = []
    for a in report["triggerEvents"]:
        body = [
            Inline([Chip("TRIGGER EVENT", colors.HexColor("#D93025")), Chip(a["riskLabel"], MTN_BLACK, MTN_YELLOW)]),
            Spacer(1, 3),
            Paragraph(f"<b>{_safe(a['trigger'] or '')}</b>", st["base"]),
            Paragraph(f"<link href='{_safe(a['url'])}' color='#0B5CAD'>{_safe(a['title'])}</link>", st["base"]),
            Paragraph(_safe(f"{a['source'] or 'Unknown source'} · {_fmt_date(a['publishedAt'])}"), st["small"]),
        ]
        t = Table([[body]], colWidths=[width])
        t.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#F2B8B5")),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF5F4")),
            ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#D93025")),
            ("LEFTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))
        out += [KeepTogether([t]), Spacer(1, 2.5 * mm)]
    return out


def _area_header(group: dict, st: dict, width: float) -> Table:
    r = group["area"]
    left = [Paragraph(_safe(f"{r['id']}  ·  {r['name']}"), st["area"]),
            Paragraph(_safe(f"Key concerns: {r['key_concerns']}"), st["area_sub"])]
    right = [Inline([_rating_chip(r["baseline_rating"]), Chip(f"Velocity: {r['baseline_velocity']}", MTN_YELLOW, MTN_BLACK)]),
             Spacer(1, 3),
             Paragraph(_safe(f"{r['article_count']} article(s) · {r['trigger_count']} trigger(s) · signal: {TREND_TEXT[r['signal_trend']]}"),
                       st["area_sub"])]
    t = Table([[left, right]], colWidths=[width - 62 * mm, 62 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), MTN_BLACK),
        ("LINEBELOW", (0, 0), (-1, -1), 2.2, MTN_YELLOW),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return t


def _article_card(a: dict, st: dict, width: float) -> Table:
    chips = [Chip(a["riskLabel"], MTN_BLACK, MTN_YELLOW)]
    if a["isTriggerEvent"]:
        chips.insert(0, Chip("TRIGGER EVENT", colors.HexColor("#D93025")))
    chips.append(Chip(f"Relevance {a['relevance']}", colors.HexColor("#EEEEEE"), INK, bold=False))
    body = [
        Inline(chips),
        Spacer(1, 4),
        Paragraph(f"<link href='{_safe(a['url'])}' color='#111111'>{_safe(a['title'])}</link>", st["title"]),
        Paragraph(_safe(f"{a['source'] or 'Unknown source'} · {_fmt_date(a['publishedAt'])}"), st["small"]),
    ]
    if a["isTriggerEvent"] and a.get("trigger"):
        body.append(Paragraph(f"<font color='#D93025'><b>Trigger:</b></font> {_safe(a['trigger'])}", st["cell"]))
    body += [
        Paragraph("SUMMARY", st["label"]), Paragraph(_safe(a["summary"]), st["base"]),
        Paragraph("RISK SCENARIO FOR MTN GHANA", st["label"]), Paragraph(_safe(a["scenario"]), st["base"]),
        Paragraph("IMPLICATIONS", st["label"]),
    ]
    for imp in a["implications"]:
        col = IMPLICATION_COLORS.get(imp["type"], MUTED).hexval().replace("0x", "#")
        body.append(Paragraph(f"<font color='{col}'><b>{_safe(imp['type'].upper())}</b></font>  {_safe(imp['text'])}",
                              st["base"]))
    body.append(Paragraph("RECOMMENDED ACTIONS", st["label"]))
    for i, act in enumerate(a["actions"], 1):
        body.append(Paragraph(f"<b>{i}.</b>  {_safe(act)}", st["base"]))
    others = a.get("alsoReportedBy") or []
    if others:
        links = ", ".join(f"<link href='{_safe(o['url'])}' color='#0B5CAD'>{_safe(o['source'] or 'link')}</link>"
                          for o in others[:12])
        more = f" and {len(others) - 12} more" if len(others) > 12 else ""
        body.append(Paragraph(f"<b>Also reported by ({len(others)}):</b> {links}{more}", st["small"]))
    t = Table([[body]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, LINE),
        ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#D93025") if a["isTriggerEvent"] else MTN_YELLOW),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))
    return t


def _key_terms(report: dict, st: dict, width: float) -> Table:
    rows = [[Paragraph("<b>Term</b>", st["th"]), Paragraph("<b>What it means</b>", st["th"])]]
    for item in report.get("keyTerms") or []:
        rows.append([Paragraph(f"<b>{_safe(item['term'])}</b>", st["cell"]), Paragraph(_safe(item["definition"]), st["cell"])])
    t = Table(rows, colWidths=[42 * mm, width - 42 * mm], repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), MTN_BLACK),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]
    style += [("BACKGROUND", (0, i), (-1, i), ZEBRA) for i in range(2, len(rows), 2)]
    t.setStyle(TableStyle(style))
    return t


def _legends(report: dict, page_url: str, st: dict) -> list:
    vel = report.get("velocityLegend") or {}
    out = [Spacer(1, 3 * mm),
           Paragraph(f"<b>View all signals online:</b> <link href='{_safe(page_url)}' color='#0B5CAD'>{_safe(page_url)}</link>",
                     st["base"]),
           Spacer(1, 2 * mm),
           Paragraph("<b>Velocity:</b> " + _safe("; ".join(f"{k} = {v}" for k, v in vel.items())), st["small"]),
           Paragraph(_safe("Signal trend compares this period with the previous period of the same length "
                           "(Upward / No change / Downward; New = no signals in the previous period). "
                           "Baseline ratings come from the risk register and are only changed by the risk team; "
                           "the news signal is guidance for that review."), st["small"])]
    return out


# ── Entry point ───────────────────────────────────────────────────────────────

def render_newsletter_pdf(
    report: dict,
    path: Path,
    issue_number: int,
    generated_at: datetime,
    *,
    org: str = "MTN Ghana",
    title: str = "Emerging Risks",
    doc_title: str = "",
    classification: str = "Internal - Enterprise Risk Management",
    page_url: str = "",
    logo_path: str = "",
) -> Path:
    _register_fonts()
    st = _styles()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    meta = {
        "org": org, "title": title, "issue": issue_number, "period": report["period"]["label"],
        "published": generated_at.strftime("%d %b %Y"), "classification": classification,
        "logo_path": logo_path,
    }
    width = PAGE_W - 2 * MARGIN
    doc = BaseDocTemplate(str(path), pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                          topMargin=16 * mm, bottomMargin=18 * mm,
                          title=doc_title or f"{title} – {meta['published']}", author=f"{org} Enterprise Risk Management",
                          subject="Emerging risk newsletter")
    cover_frame = Frame(MARGIN, 18 * mm, width, PAGE_H - COVER_H - 8 * mm - 18 * mm, id="cover")
    body_frame = Frame(MARGIN, 18 * mm, width, PAGE_H - 16 * mm - 18 * mm, id="body")
    doc.addPageTemplates([
        PageTemplate(id="cover", frames=[cover_frame], onPage=_cover(meta)),
        PageTemplate(id="later", frames=[body_frame], onPage=_later(meta)),
    ])

    story: list = [NextPageTemplate("later"), _key_figures(report, st, width), Spacer(1, 2 * mm)]
    story.append(Paragraph(
        "<b>New to this newsletter?</b> Each article is labelled with one of our 8 emerging risk areas "
        "(ER1–ER8). Terms such as <i>baseline rating</i>, <i>velocity</i>, <i>signal trend</i> and "
        "<i>trigger event</i> are explained in the <b>Key terms</b> section at the end.", st["small"]))
    story.append(Spacer(1, 2 * mm))
    story += _section("1. Executive summary", st)
    story.append(_summary_box(report["executiveSummary"], st, width))
    story += _section("2. Risk dashboard", st)
    story.append(_dashboard(report, st, width))

    n = 3
    if report["triggerEvents"]:
        story += _section(f"{n}. Trigger events ({len(report['triggerEvents'])})", st)
        story += _trigger_cards(report, st, width)
        n += 1

    if report["groups"]:
        story += _section(f"{n}. Signals by risk area", st)
        for g in report["groups"]:
            cards = [_article_card(a, st, width) for a in g["articles"]]
            story.append(KeepTogether([_area_header(g, st, width), Spacer(1, 2.5 * mm), cards[0]]))
            for card in cards[1:]:
                story += [Spacer(1, 2.5 * mm), card]
            story.append(Spacer(1, 5 * mm))
        n += 1

    story += _section(f"{n}. Key terms – how to read this newsletter", st)
    story.append(_key_terms(report, st, width))
    n += 1

    story += _section(f"{n}. More information", st)
    story += _legends(report, page_url, st)
    doc.build(story)
    return path
