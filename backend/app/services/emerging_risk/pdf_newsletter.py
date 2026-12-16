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
    BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, NextPageTemplate, PageBreak, PageTemplate,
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
LINK = colors.HexColor("#0A58CA")
LINK_HEX = "#0A58CA"
LINK_SOFT = colors.HexColor("#E8F1FD")
TRIGGER_RED = colors.HexColor("#D93025")
TRIGGER_SOFT = colors.HexColor("#FFF1F0")

# one accent colour per risk area, so each section is easy to tell apart
AREA_COLORS = {
    "ER1": colors.HexColor("#6D28D9"),   # elections - violet
    "ER2": colors.HexColor("#0F766E"),   # cybersecurity - teal
    "ER3": colors.HexColor("#DB2777"),   # GenAI - pink
    "ER4": colors.HexColor("#1D4ED8"),   # cloud - blue
    "ER5": colors.HexColor("#EA580C"),   # digital UX - orange
    "ER6": colors.HexColor("#15803D"),   # talent - green
    "ER7": colors.HexColor("#A16207"),   # e-Cedi - amber
    "ER8": colors.HexColor("#475569"),   # China-USA - slate
}


def _area_color(risk_id: str):
    return AREA_COLORS.get((risk_id or "").upper(), MUTED)


def _tint(col, amount: float = 0.9):
    """Mix a colour with white (amount 0..1 = share of white) for soft backgrounds."""
    return colors.Color(col.red + (1 - col.red) * amount, col.green + (1 - col.green) * amount,
                        col.blue + (1 - col.blue) * amount)


def _hex(col) -> str:
    return "#%02X%02X%02X" % (round(col.red * 255), round(col.green * 255), round(col.blue * 255))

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
        s = (s.replace("↑", "^").replace("↓", "v").replace("⇔", "<>").replace("●", "*").replace("→", "->")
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




class LinkButton(Flowable):
    """A clearly clickable blue button that opens the full article."""

    def __init__(self, url: str, text: str = "Read the full article", size: float = 8.5):
        super().__init__()
        self.url = url or ""
        arrow = "  →" if _TTF else "  ->"
        self.text = text + arrow
        self.size = size
        self.pad = 8
        self.width = pdfmetrics.stringWidth(self.text, FONT_BOLD, size) + 2 * self.pad
        self.height = size + 9

    def wrap(self, *_):
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.setFillColor(LINK_SOFT)
        c.setStrokeColor(LINK)
        c.setLineWidth(0.9)
        c.roundRect(0, 0, self.width, self.height, 4, stroke=1, fill=1)
        c.setFillColor(LINK)
        c.setFont(FONT_BOLD, self.size)
        c.drawString(self.pad, 4.6, self.text)
        if self.url:
            c.linkURL(self.url, (0, 0, self.width, self.height), relative=1, thickness=0)


class NumberDot(Flowable):
    """Black circle with a yellow number (recommended-action list)."""

    def __init__(self, n: int, d: float = 13):
        super().__init__()
        self.n, self.width, self.height = n, d, d

    def wrap(self, *_):
        return self.width, self.height

    def draw(self):
        c = self.canv
        r = self.width / 2
        c.setFillColor(MTN_BLACK)
        c.circle(r, r, r, stroke=0, fill=1)
        c.setFillColor(MTN_YELLOW)
        c.setFont(FONT_BOLD, 7.5)
        c.drawCentredString(r, r - 2.6, str(self.n))


class AreaBars(Flowable):
    """Page-1 chart: one coloured bar per risk area (stories this period), trigger count in red."""

    ROW = 6.6 * mm

    def __init__(self, dashboard: list[dict], width: float):
        super().__init__()
        self.rows, self.width = dashboard, width
        self.height = self.ROW * len(dashboard) + 2

    def wrap(self, *_):
        return self.width, self.height

    def draw(self):
        c = self.canv
        label_w, count_w = 52 * mm, 34 * mm
        bar_x = label_w
        bar_max = self.width - label_w - count_w
        top = max((r["article_count"] for r in self.rows), default=0) or 1
        for i, r in enumerate(self.rows):
            y = self.height - (i + 1) * self.ROW
            col = _area_color(r["id"])
            if i % 2 == 0:
                c.setFillColor(ZEBRA)
                c.rect(0, y, self.width, self.ROW, stroke=0, fill=1)
            c.setFillColor(col)
            c.roundRect(2, y + 1.3 * mm, 9.5 * mm, self.ROW - 2.6 * mm, 3, stroke=0, fill=1)
            c.setFillColor(colors.white)
            c.setFont(FONT_BOLD, 7)
            c.drawCentredString(2 + 4.75 * mm, y + self.ROW / 2 - 2.4, r["id"])
            c.setFillColor(INK)
            c.setFont(FONT, 8.2)
            c.drawString(14 * mm, y + self.ROW / 2 - 2.8, r["short_label"][:30])
            c.setFillColor(_tint(col, 0.85))
            c.roundRect(bar_x, y + 1.6 * mm, bar_max, self.ROW - 3.2 * mm, 2, stroke=0, fill=1)
            n = r["article_count"]
            if n:
                c.setFillColor(col)
                c.roundRect(bar_x, y + 1.6 * mm, max(bar_max * n / top, 3 * mm), self.ROW - 3.2 * mm, 2, stroke=0, fill=1)
            c.setFillColor(INK)
            c.setFont(FONT_BOLD, 8.2)
            txt = f"{n} stor{'y' if n == 1 else 'ies'}"
            c.drawString(bar_x + bar_max + 3 * mm, y + self.ROW / 2 - 2.8, txt)
            if r["trigger_count"]:
                x = bar_x + bar_max + 3 * mm + pdfmetrics.stringWidth(txt, FONT_BOLD, 8.2) + 2.5 * mm
                c.setFillColor(TRIGGER_RED)
                c.circle(x + 2 * mm, y + self.ROW / 2, 2 * mm, stroke=0, fill=1)
                c.setFillColor(colors.white)
                c.setFont(FONT_BOLD, 6.5)
                c.drawCentredString(x + 2 * mm, y + self.ROW / 2 - 2.2, str(r["trigger_count"]))


# ── Styles ────────────────────────────────────────────────────────────────────

def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("base", fontName=FONT, fontSize=9, leading=12.6, textColor=INK, alignment=TA_LEFT)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=7.8, leading=10.6, textColor=MUTED),
        "h1": ParagraphStyle("h1", parent=base, fontName=FONT_BOLD, fontSize=15, leading=18, textColor=MTN_BLACK),
        "h1_sub": ParagraphStyle("h1_sub", parent=base, fontSize=8.3, leading=11, textColor=MUTED),
        "h1_num": ParagraphStyle("h1_num", parent=base, fontName=FONT_BOLD, fontSize=15, leading=18,
                                 textColor=MTN_BLACK, alignment=1),
        "area": ParagraphStyle("area", parent=base, fontName=FONT_BOLD, fontSize=12, leading=15, textColor=colors.white),
        "area_id": ParagraphStyle("area_id", parent=base, fontName=FONT_BOLD, fontSize=15, leading=18,
                                  textColor=colors.white, alignment=1),
        "area_sub": ParagraphStyle("area_sub", parent=base, fontSize=7.8, leading=10.5, textColor=colors.HexColor("#D9D9D9")),
        "title": ParagraphStyle("title", parent=base, fontName=FONT_BOLD, fontSize=11.5, leading=14.5, textColor=MTN_BLACK),
        "label": ParagraphStyle("label", parent=base, fontName=FONT_BOLD, fontSize=7.6, leading=10, textColor=MUTED,
                                spaceAfter=2),
        "summary": ParagraphStyle("summary", parent=base, fontSize=10.4, leading=15.5),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.2, leading=10.8),
        "cell_b": ParagraphStyle("cell_b", parent=base, fontName=FONT_BOLD, fontSize=8.2, leading=10.8),
        "th": ParagraphStyle("th", parent=base, fontName=FONT_BOLD, fontSize=7.6, leading=9.6, textColor=MTN_YELLOW),
        "stat_n": ParagraphStyle("stat_n", parent=base, fontName=FONT_BOLD, fontSize=24, leading=27, textColor=MTN_BLACK),
        "stat_l": ParagraphStyle("stat_l", parent=base, fontName=FONT_BOLD, fontSize=7.8, leading=10, textColor=INK),
        "right": ParagraphStyle("right", parent=base, fontSize=7.8, leading=10, textColor=MUTED, alignment=2),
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
        # decorative yellow rings (top right)
        c.setStrokeColor(MTN_YELLOW)
        for r, w in ((44 * mm, 2.2), (34 * mm, 1.2), (24 * mm, 0.7)):
            c.setLineWidth(w)
            c.circle(PAGE_W - 8 * mm, PAGE_H + 2 * mm, r, stroke=1, fill=0)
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
        c.rect(0, PAGE_H - 9.8 * mm, PAGE_W, 0.8 * mm, stroke=0, fill=1)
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
    c.setFillColor(LINK)
    c.drawCentredString(PAGE_W / 2, 8 * mm, "Click the blue buttons to read the full articles")
    c.setFillColor(MUTED)
    c.drawRightString(PAGE_W - MARGIN, 8 * mm, f"Page {doc.page}")
    c.restoreState()


# ── Sections ──────────────────────────────────────────────────────────────────

def _section(num: int, title: str, subtitle: str, st: dict, width: float) -> Table:
    """Numbered section heading: yellow number tile + title + one-line 'what this tells you'."""
    t = Table([[Paragraph(str(num), st["h1_num"]),
                [Paragraph(_safe(title), st["h1"]), Paragraph(_safe(subtitle), st["h1_sub"])]]],
              colWidths=[11 * mm, width - 11 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), MTN_YELLOW),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (1, 0), (1, 0), 1, MTN_BLACK),
        ("LEFTPADDING", (1, 0), (1, 0), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def _with_heading(heading: Table, first) -> list:
    """Never leave a heading alone at the bottom of a page."""
    return [CondPageBreak(45 * mm), Spacer(1, 5 * mm), KeepTogether([heading, Spacer(1, 4 * mm), first])]


def _key_figures(report: dict, st: dict, width: float) -> Table:
    dash = report["dashboard"]
    figures = [
        (report["articleCount"], "relevant stories", MTN_YELLOW),
        (report["triggerCount"], "trigger events", TRIGGER_RED),
        (sum(1 for r in dash if r["article_count"]), f"of {len(dash)} risk areas active", colors.HexColor("#1D4ED8")),
        (sum(1 for r in dash if r["signal_trend"] in ("upward", "new")), "areas rising / new", colors.HexColor("#EA580C")),
    ]
    gap = 3 * mm
    tile_w = (width - 3 * gap) / 4
    cells, widths, style = [], [], [("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                                   ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]
    for i, (n, label, col) in enumerate(figures):
        col_i = len(cells)
        cells.append([Paragraph(str(n), st["stat_n"]), Paragraph(_safe(label), st["stat_l"])])
        widths.append(tile_w)
        style += [("BACKGROUND", (col_i, 0), (col_i, 0), _tint(col, 0.85)),
                  ("LINEABOVE", (col_i, 0), (col_i, 0), 3, col)]
        if i < len(figures) - 1:
            cells.append("")
            widths.append(gap)
            style.append(("LEFTPADDING", (col_i + 1, 0), (col_i + 1, 0), 0))
    t = Table([cells], colWidths=widths)
    t.setStyle(TableStyle(style))
    return t


def _info_box(html: str, st: dict, width: float, bg=LINK_SOFT, bar=LINK) -> Table:
    t = Table([[Paragraph(html, st["cell"])]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("LINEBEFORE", (0, 0), (0, -1), 3, bar),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return t


def _summary_box(text: str, st: dict, width: float) -> Table:
    t = Table([[[Paragraph("THE PERIOD AT A GLANCE", st["label"]), Paragraph(_safe(text), st["summary"])]]],
              colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), MTN_YELLOW_SOFT),
        ("LINEBEFORE", (0, 0), (0, -1), 5, MTN_YELLOW),
        ("LEFTPADDING", (0, 0), (-1, -1), 14), ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]))
    return t


def _dashboard(report: dict, st: dict, width: float) -> Table:
    head = ["ID", "Emerging risk area", "Baseline\nrating", "Baseline\nvelocity", "News signal\n(this period)",
            "Suggested\nvelocity", "Stories", "Triggers"]
    rows = [[Paragraph(_safe(h).replace("\n", "<br/>"), st["th"]) for h in head]]
    for r in report["dashboard"]:
        sugg = r["suggested_velocity"] or "–"
        sugg_style = st["cell_b"] if r["suggested_velocity"] and r["suggested_velocity"] != r["baseline_velocity"] else st["cell"]
        rows.append([
            Chip(r["id"], _area_color(r["id"])),
            Paragraph(f"<b>{_safe(r['short_label'])}</b><br/><font size=6.8 color='#5F6670'>{_safe(r['name'])}</font>", st["cell"]),
            _rating_chip(r["baseline_rating"]),
            Paragraph(_safe(r["baseline_velocity"]), st["cell"]),
            TrendMark(r["signal_trend"]),
            Paragraph(_safe(sugg), sugg_style),
            Paragraph(f"<b>{r['article_count']}</b> <font size=6.8 color='#5F6670'>(prev {r['previous_article_count']})</font>", st["cell"]),
            Chip(str(r["trigger_count"]), TRIGGER_RED) if r["trigger_count"] else Paragraph("0", st["cell"]),
        ])
    widths = [13 * mm, None, 17 * mm, 16 * mm, 24 * mm, 17 * mm, 17 * mm, 14 * mm]
    widths[1] = width - sum(w for w in widths if w)
    t = Table(rows, colWidths=widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), MTN_BLACK),
        ("LINEBELOW", (0, 0), (-1, 0), 2, MTN_YELLOW),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 5.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    for i in range(1, len(rows)):
        if i % 2 == 0:
            style.append(("BACKGROUND", (0, i), (-1, i), ZEBRA))
    t.setStyle(TableStyle(style))
    return t


def _risk_chip(a: dict) -> Chip:
    return Chip(a["riskLabel"], _area_color(a["riskId"]))


def _source_line(a: dict) -> str:
    return _safe(f"{a['source'] or 'Unknown source'}  ·  {_fmt_date(a['publishedAt'])}")


def _trigger_cards(report: dict, st: dict, width: float) -> list:
    out = []
    inner = width - 22
    for a in report["triggerEvents"]:
        top = Table([[Inline([Chip("TRIGGER EVENT", TRIGGER_RED), _risk_chip(a)]),
                      Paragraph(_source_line(a), st["right"])]], colWidths=[inner * 0.62, inner * 0.38])
        top.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        body = [
            top, Spacer(1, 5),
            Paragraph(f"<font color='#D93025'><b>Warning sign:</b></font> <b>{_safe(a['trigger'] or '')}</b>", st["base"]),
            Spacer(1, 2),
            Paragraph(f"<link href='{_safe(a['url'])}'>{_safe(a['title'])}</link>", st["title"]),
            Spacer(1, 5),
            LinkButton(a["url"]),
        ]
        t = Table([[body]], colWidths=[width])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), TRIGGER_SOFT),
            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#F2B8B5")),
            ("LINEBEFORE", (0, 0), (0, -1), 4, TRIGGER_RED),
            ("LEFTPADDING", (0, 0), (-1, -1), 11), ("RIGHTPADDING", (0, 0), (-1, -1), 11),
            ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ]))
        out.append(t)
    return out


def _area_header(group: dict, st: dict, width: float) -> Table:
    r = group["area"]
    col = _area_color(r["id"])
    mid = [Paragraph(_safe(r["name"]), st["area"]),
           Paragraph(_safe(f"Key concerns: {r['key_concerns']}"), st["area_sub"])]
    right = [Inline([_rating_chip(r["baseline_rating"]), Chip(f"Velocity: {r['baseline_velocity']}", MTN_YELLOW, MTN_BLACK)]),
             Spacer(1, 4),
             Paragraph(_safe(f"{r['article_count']} stor{'y' if r['article_count'] == 1 else 'ies'} · "
                             f"{r['trigger_count']} trigger(s) · signal: {TREND_TEXT[r['signal_trend']]}"), st["area_sub"])]
    t = Table([[Paragraph(_safe(r["id"]), st["area_id"]), mid, right]],
              colWidths=[19 * mm, width - 19 * mm - 60 * mm, 60 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), col),
        ("BACKGROUND", (1, 0), (-1, 0), MTN_BLACK),
        ("LINEBELOW", (0, 0), (-1, -1), 3, col),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))
    return t


def _plain(t: Table, extra: Optional[list] = None) -> Table:
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")] + (extra or [])))
    return t


def _article_card(a: dict, st: dict, width: float) -> Table:
    """
    One story, in clearly separated bands:
      header (chips + date) | title + blue 'Read the full article' button |
      What happened  /  What it could mean for MTN Ghana | Implications | What we should do | Also reported by
    The card is one table with several rows, so a long card can continue on the next page.
    """
    col = _area_color(a["riskId"])
    col_hex = _hex(col)
    pad = 12
    inner = width - 2 * pad

    chips = [_risk_chip(a), Chip(f"Relevance {a['relevance']}/100", colors.HexColor("#EEEEEE"), INK, bold=False)]
    if a["isTriggerEvent"]:
        chips.insert(0, Chip("TRIGGER EVENT", TRIGGER_RED))
    header = _plain(Table([[Inline(chips), Paragraph(_safe(_fmt_date(a["publishedAt"])), st["right"])]],
                          colWidths=[inner * 0.7, inner * 0.3]), [("VALIGN", (0, 0), (-1, -1), "MIDDLE")])

    title = [Paragraph(f"<link href='{_safe(a['url'])}'>{_safe(a['title'])}</link>", st["title"])]
    if a["isTriggerEvent"] and a.get("trigger"):
        title += [Spacer(1, 3), Paragraph(f"<font color='#D93025'><b>Warning sign:</b></font> {_safe(a['trigger'])}", st["cell"])]
    button = LinkButton(a["url"])
    title += [Spacer(1, 5), _plain(Table(
        [[Paragraph(f"Source: <b>{_safe(a['source'] or 'Unknown source')}</b>", st["small"]), button]],
        colWidths=[inner - button.width - 2, button.width + 2]), [("VALIGN", (0, 0), (-1, -1), "MIDDLE")])]

    half = (inner - 4 * mm) / 2
    two_col = _plain(Table([[
        [Paragraph(f"<font color='{col_hex}'>WHAT HAPPENED</font>", st["label"]), Paragraph(_safe(a["summary"]), st["base"])],
        "",
        [Paragraph(f"<font color='{col_hex}'>WHAT IT COULD MEAN FOR MTN GHANA</font>", st["label"]),
         Paragraph(_safe(a["scenario"]), st["base"])],
    ]], colWidths=[half, 4 * mm, half]), [
        ("BACKGROUND", (2, 0), (2, 0), _tint(col, 0.92)),
        ("LEFTPADDING", (2, 0), (2, 0), 8), ("RIGHTPADDING", (2, 0), (2, 0), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (2, 0), (2, 0), 7),
    ])

    imp_rows = [[Chip(imp["type"].upper(), IMPLICATION_COLORS.get(imp["type"], MUTED)), Paragraph(_safe(imp["text"]), st["base"])]
                for imp in a["implications"]]
    implications = [Paragraph(f"<font color='{col_hex}'>IMPLICATIONS</font>", st["label"])]
    if imp_rows:
        implications.append(_plain(Table(imp_rows, colWidths=[27 * mm, inner - 27 * mm]),
                                   [("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("TOPPADDING", (0, 0), (0, -1), 1)]))

    act_rows = [[NumberDot(i), Paragraph(_safe(act), st["base"])] for i, act in enumerate(a["actions"], 1)]
    actions = Table([[Paragraph("WHAT WE SHOULD DO", st["label"]), ""]] + act_rows,
                    colWidths=[9 * mm, inner - 9 * mm - 2])
    actions.setStyle(TableStyle([
        ("SPAN", (0, 0), (1, 0)),
        ("BACKGROUND", (0, 0), (-1, -1), MTN_YELLOW_SOFT),
        ("LINEBEFORE", (0, 0), (0, -1), 3, MTN_YELLOW),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, 0), 6), ("BOTTOMPADDING", (0, -1), (-1, -1), 6),
    ]))

    rows = [[header], [title], [two_col], [implications], [actions]]
    others = a.get("alsoReportedBy") or []
    if others:
        links = ", ".join(f"<link href='{_safe(o['url'])}'><font color='{LINK_HEX}'><u>{_safe(o['source'] or 'link')}</u></font></link>"
                          for o in others[:12])
        more = f" and {len(others) - 12} more" if len(others) > 12 else ""
        rows.append([Paragraph(f"<b>Same story also reported by ({len(others)}):</b> {links}{more}", st["small"])])

    # header + title repeat if a long card continues on the next page
    t = Table(rows, colWidths=[width], repeatRows=2)
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.7, LINE),
        ("LINEBEFORE", (0, 0), (0, -1), 4, TRIGGER_RED if a["isTriggerEvent"] else col),
        ("BACKGROUND", (0, 0), (-1, 0), TRIGGER_SOFT if a["isTriggerEvent"] else _tint(col, 0.88)),
        ("LINEBELOW", (0, 1), (-1, 1), 0.5, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), pad), ("RIGHTPADDING", (0, 0), (-1, -1), pad),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, 0), 5), ("BOTTOMPADDING", (0, 0), (-1, 0), 5),
        ("TOPPADDING", (0, 1), (-1, 1), 8), ("BOTTOMPADDING", (0, 1), (-1, 1), 9),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
    ]))
    return t


def _key_terms(report: dict, st: dict, width: float) -> Table:
    rows = [[Paragraph("<b>Term</b>", st["th"]), Paragraph("<b>What it means</b>", st["th"])]]
    for item in report.get("keyTerms") or []:
        rows.append([Paragraph(f"<b>{_safe(item['term'])}</b>", st["cell"]), Paragraph(_safe(item["definition"]), st["cell"])])
    t = Table(rows, colWidths=[44 * mm, width - 44 * mm], repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), MTN_BLACK),
        ("LINEBELOW", (0, 0), (-1, 0), 2, MTN_YELLOW),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.5, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
    ]
    style += [("BACKGROUND", (0, i), (-1, i), ZEBRA) for i in range(2, len(rows), 2)]
    t.setStyle(TableStyle(style))
    return t


def _legends(report: dict, page_url: str, st: dict, width: float) -> list:
    vel = report.get("velocityLegend") or {}
    out = []
    if page_url:
        out += [_info_box(f"<b>View all signals online:</b> <link href='{_safe(page_url)}'><font color='{LINK_HEX}'>"
                          f"<u>{_safe(page_url)}</u></font></link>", st, width), Spacer(1, 3 * mm)]
    out += [Paragraph("<b>Velocity:</b> " + _safe("; ".join(f"{k} = {v}" for k, v in vel.items())), st["small"]),
            Spacer(1, 1.5 * mm),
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

    # section list (numbers follow what is actually in this issue)
    sections = ["Executive summary", "Risk dashboard"]
    if report["triggerEvents"]:
        sections.append("Trigger events")
    if report["groups"]:
        sections.append("Signals by risk area")
    sections.append("Key terms")
    num = {name: i for i, name in enumerate(sections, 1)}

    story: list = [NextPageTemplate("later"), _key_figures(report, st, width), Spacer(1, 3 * mm)]
    contents = "  ·  ".join(f"<b>{i}</b> {_safe(name)}" for name, i in num.items())
    story.append(_info_box(
        f"<b>In this issue:</b> {contents}<br/>"
        "<b>New to this newsletter?</b> Every story is labelled with one of our 8 emerging risk areas (ER1–ER8), each "
        "with its own colour. Terms such as <i>baseline rating</i>, <i>velocity</i>, <i>signal trend</i> and "
        "<i>trigger event</i> are explained under <b>Key terms</b> at the end. "
        f"<font color='{LINK_HEX}'><b>Blue buttons</b></font> open the full article.", st, width))

    story += _with_heading(_section(num["Executive summary"], "Executive summary",
                                    "The period in under a minute", st, width),
                           _summary_box(report["executiveSummary"], st, width))
    story += [Spacer(1, 5 * mm), KeepTogether([
        Paragraph("STORIES BY RISK AREA THIS PERIOD  <font color='#D93025'>(red dot = trigger events)</font>", st["label"]),
        Spacer(1, 1.5 * mm), AreaBars(report["dashboard"], width)])]
    story += _with_heading(_section(num["Risk dashboard"], "Risk dashboard",
                                    "This period's news signal next to the official risk-register baseline", st, width),
                           _dashboard(report, st, width))

    if report["triggerEvents"]:
        cards = _trigger_cards(report, st, width)
        story += _with_heading(_section(num["Trigger events"], f"Trigger events ({len(cards)})",
                                        "News that matched a pre-defined warning sign - review these first", st, width),
                               cards[0])
        for card in cards[1:]:
            story += [Spacer(1, 3 * mm), KeepTogether([card])]

    if report["groups"]:
        story.append(PageBreak())
        story.append(KeepTogether([_section(num["Signals by risk area"], "Signals by risk area",
                                            "Every relevant story this period, grouped by emerging risk area", st, width)]))
        for g in report["groups"]:
            cards = [_article_card(a, st, width) for a in g["articles"]]
            story += [CondPageBreak(70 * mm), Spacer(1, 6 * mm),
                      KeepTogether([_area_header(g, st, width), Spacer(1, 3 * mm), cards[0]])]
            for card in cards[1:]:
                # start a card only if a good part of it fits; otherwise begin it on a new page
                story += [Spacer(1, 4 * mm), CondPageBreak(110 * mm), card]

    story += [PageBreak()] if report["groups"] else []
    story += [KeepTogether([_section(num["Key terms"], "Key terms - how to read this newsletter",
                                     "Plain-language definitions of the labels used above", st, width),
                            Spacer(1, 4 * mm)]),
              _key_terms(report, st, width), Spacer(1, 5 * mm)]
    story += _legends(report, page_url, st, width)
    doc.build(story)
    return path
