"""PDF of an exam paper: the question paper, optionally with the answer key and explanations.

Made on demand from the saved paper (so a paper in the Library can never be lost) with reportlab and the DejaVu fonts
in static/fonts (they cover maths symbols such as ≤ ≥ ∑ π θ).
"""
import io
import re
from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageBreak, PageTemplate, Paragraph, Preformatted,
                                Spacer, Table, TableStyle)

FONT_DIR = Path(__file__).resolve().parent.parent / "static" / "fonts"
_fonts = {}


def _register():
    """Unicode fonts when the files are present, plain Helvetica otherwise."""
    if _fonts:
        return _fonts
    try:
        pdfmetrics.registerFont(TTFont("DV", str(FONT_DIR / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DV-B", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
        pdfmetrics.registerFont(TTFont("DV-M", str(FONT_DIR / "DejaVuSansMono.ttf")))
        pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV", boldItalic="DV-B")
        _fonts.update(normal="DV", bold="DV-B", mono="DV-M")
    except Exception:  # noqa: BLE001  never fail the download because of a font
        _fonts.update(normal="Helvetica", bold="Helvetica-Bold", mono="Courier")
    return _fonts


def _styles():
    f = _register()
    base = dict(fontName=f["normal"], fontSize=10, leading=14, textColor=colors.HexColor("#1b1f33"))
    return {
        "title": ParagraphStyle("title", **dict(base, fontName=f["bold"], fontSize=17, leading=22, alignment=1)),
        "sub": ParagraphStyle("sub", **dict(base, fontSize=10, textColor=colors.HexColor("#555b73"), alignment=1)),
        "h": ParagraphStyle("h", **dict(base, fontName=f["bold"], fontSize=11.5, leading=15, textColor=colors.white,
                                        backColor=colors.HexColor("#1f3a6e"), borderPadding=(4, 6, 4, 6), spaceBefore=10, spaceAfter=8)),
        "q": ParagraphStyle("q", **dict(base, spaceAfter=3)),
        "qhead": ParagraphStyle("qhead", **dict(base, fontName=f["bold"], fontSize=9.5, textColor=colors.HexColor("#1f3a6e"), spaceBefore=7, spaceAfter=2, keepWithNext=1)),
        "opt": ParagraphStyle("opt", **dict(base, leftIndent=24, firstLineIndent=-18, spaceAfter=1.5)),
        "small": ParagraphStyle("small", **dict(base, fontSize=8.5, leading=12, textColor=colors.HexColor("#555b73"))),
        "code": ParagraphStyle("code", **dict(base, fontName=f["mono"], fontSize=8.5, leading=11, backColor=colors.HexColor("#f2f3f8"),
                                              borderPadding=4, leftIndent=6, spaceBefore=3, spaceAfter=5)),
        "cell": ParagraphStyle("cell", **dict(base, fontSize=9, leading=12)),
        "cellb": ParagraphStyle("cellb", **dict(base, fontName=f["bold"], fontSize=9, leading=12)),
        "rule": ParagraphStyle("rule", **dict(base, fontSize=9, leading=12.5, leftIndent=12, firstLineIndent=-9, spaceAfter=1.5)),
        "ans": ParagraphStyle("ans", **dict(base, fontSize=9.5, leading=13, backColor=colors.HexColor("#eef7f0"), borderPadding=3,
                                            spaceBefore=3, spaceAfter=6)),
    }


def _x(text):
    """Escape text for reportlab's mini-HTML."""
    return str(text if text is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _inline(text, mono):
    s = _x(text)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"`([^`]+)`", lambda m: f'<font name="{mono}">{m.group(1)}</font>', s)
    return s.replace("\n", "<br/>")


def _flow(text, st, width):
    """Markdown-ish question text -> flowables: paragraphs, fenced code, pipe tables."""
    f = _register()
    out = []
    parts = re.split(r"```[a-zA-Z0-9]*\n?(.*?)```", str(text or ""), flags=re.S)
    for i, part in enumerate(parts):
        if i % 2 == 1:                                        # fenced code
            code = part.rstrip("\n")
            if code.strip():
                out.append(Preformatted(code, st["code"]))
            continue
        block, lines = [], part.split("\n")
        def flush():
            if block:
                out.append(Paragraph(_inline("\n".join(block).strip(), f["mono"]), st["q"]))
                block.clear()
        k = 0
        while k < len(lines):
            line = lines[k]
            if line.strip().startswith("|") and k + 1 < len(lines) and re.match(r"^\s*\|?[\s:\-|]+\|?\s*$", lines[k + 1]):
                flush()
                rows = []
                while k < len(lines) and lines[k].strip().startswith("|"):
                    if not re.match(r"^\s*\|?[\s:\-|]+\|?\s*$", lines[k]):
                        rows.append([c.strip() for c in lines[k].strip().strip("|").split("|")])
                    k += 1
                cols = max(len(r) for r in rows)
                data = [[Paragraph(_inline(c, f["mono"]), st["cellb"] if ri == 0 else st["cell"]) for c in r + [""] * (cols - len(r))]
                        for ri, r in enumerate(rows)]
                t = Table(data, colWidths=[min(60 * mm, width / cols)] * cols, hAlign="LEFT")
                t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9aa3bd")),
                                       ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef1f9")),
                                       ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
                out += [Spacer(1, 2), t, Spacer(1, 4)]
                continue
            if not line.strip():
                flush()
            else:
                block.append(line)
            k += 1
        flush()
    return out


class _Numbered(rl_canvas.Canvas):
    """Adds 'Page x of y' and the footer to every page."""
    title = ""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            f = _register()
            self.setFont(f["normal"], 8)
            self.setFillColor(colors.HexColor("#6b7390"))
            self.drawString(15 * mm, 9 * mm, f"AI Vidyalaya · {self.title}"[:110])
            self.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Page {self._pageNumber} of {total}")
            super().showPage()
        super().save()


def _mark_text(q):
    neg = float(q.get("neg") or 0)
    marks = q["marks"]
    marks = int(marks) if float(marks).is_integer() else marks
    return f"{q['type'].upper()}  ·  {marks} mark{'s' if marks != 1 else ''}" + (f"  ·  negative {neg:.2f}".replace("0.33", "1/3").replace("0.67", "2/3") if neg else "")


def _answer_text(q):
    a = q["answer"]
    if q["type"] == "nat":
        return str(a["low"]).rstrip("0").rstrip(".") if a["low"] == a["high"] else f"{a['low']:g} to {a['high']:g}"
    return ", ".join(a)


def build_pdf(paper, with_key=False):
    """Returns the PDF as bytes."""
    st, f = _styles(), _register()
    buf = io.BytesIO()
    width = A4[0] - 30 * mm
    title = paper["title"] + (" (with answer key)" if with_key else "")
    doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm, bottomMargin=17 * mm,
                          title=title, author="AI Vidyalaya")
    doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")])])
    story = [Paragraph(_x(paper["title"]), st["title"]),
             Paragraph(_x(f"{paper.get('exam', '')} · {str(paper.get('difficulty', '')).capitalize()} · "
                         f"Duration: {paper['duration_min']} minutes · Maximum marks: {paper['total_marks']:g} · Questions: {len(paper['questions'])}"), st["sub"]),
             Spacer(1, 3), Paragraph(_x(f"Created {datetime.now().strftime('%d %b %Y')} with AI Vidyalaya"), st["sub"]), Spacer(1, 8)]
    rules = ["Attempt all questions. Rough work is done on paper; a calculator is not part of this printed copy."] + list(paper.get("rules") or [])
    box = Table([[Paragraph("<b>General instructions</b>", st["cell"])]] + [[Paragraph("• " + _x(r), st["rule"])] for r in rules], colWidths=[width])
    box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#9aa3bd")), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef1f9")),
                             ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    story += [box, Spacer(1, 4)]
    section = None
    for q in paper["questions"]:
        if q["section"] != section:
            section = q["section"]
            story.append(Paragraph(_x(section), st["h"]))
        block = [Paragraph(f"Q.{q['no']}   <font size=8 color='#6b7390'>[{_x(_mark_text(q))}]</font>", st["qhead"])]
        block += _flow(q["text"], st, width)
        if q["type"] == "msq":
            block.append(Paragraph("<i>(One or more options may be correct.)</i>", st["small"]))
        if q.get("options"):
            for k, o in enumerate(q["options"]):
                block.append(Paragraph(f"<b>({'ABCD'[k]})</b>&nbsp;&nbsp;{_inline(o, f['mono'])}", st["opt"]))
        elif q["type"] == "nat":
            block.append(Paragraph("Answer (numerical value): ______________________", st["small"]))
        story.append(KeepTogether(block) if len(str(q["text"])) < 700 else block[0])
        if len(str(q["text"])) >= 700:
            story += block[1:]
    story.append(Spacer(1, 10))
    story.append(Paragraph("— End of question paper —", st["sub"]))
    if with_key:
        story.append(PageBreak())
        story.append(Paragraph("Answer key", st["h"]))
        head = [Paragraph(h, st["cellb"]) for h in ("Q.", "Type", "Marks", "Answer", "Subject: topic")]
        rows = [head] + [[Paragraph(str(q["no"]), st["cell"]), Paragraph(q["type"].upper(), st["cell"]),
                          Paragraph(f"{q['marks']:g}", st["cell"]), Paragraph(_x(_answer_text(q)), st["cellb"]),
                          Paragraph(_x(f"{q.get('subject', '')}: {q.get('topic', '')}"), st["cell"])] for q in paper["questions"]]
        t = Table(rows, colWidths=[12 * mm, 16 * mm, 16 * mm, 34 * mm, width - 78 * mm], repeatRows=1)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9aa3bd")), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef1f9")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        story += [t, Spacer(1, 6)]
        if (paper.get("uploaded") or {}).get("key_origin") == "ai":
            story.append(Paragraph("This answer key was worked out by AI, not published by the exam body. Check it before relying on it.", st["small"]))
        story.append(Paragraph("Solutions and explanations", st["h"]))
        for q in paper["questions"]:
            if q.get("explanation"):
                story.append(KeepTogether([Paragraph(f"<b>Q.{q['no']}</b>  ·  Answer: <b>{_x(_answer_text(q))}</b>", st["qhead"]),
                                           Paragraph(_inline(q["explanation"], f["mono"]), st["ans"])]))

    class Canvas(_Numbered):
        pass
    Canvas.title = paper["title"]
    doc.build(story, canvasmaker=Canvas)
    return buf.getvalue()


def file_name(paper, with_key=False):
    base = re.sub(r"[^A-Za-z0-9]+", "-", paper["title"]).strip("-")[:70] or "exam-paper"
    return base + ("-with-answer-key" if with_key else "") + ".pdf"
