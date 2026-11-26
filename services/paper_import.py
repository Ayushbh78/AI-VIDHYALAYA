"""Read an old question paper (PDF) and its answer key, and cut them into exam questions WITHOUT changing the questions.

No AI is used here. The text of every question and option is copied from the PDF exactly as it was extracted (only line
breaks are joined). Everything the parser is unsure about is listed in `needs_review` so the student can check it.
"""
import re
from collections import Counter

MAX_PAGES = 150
HEADING = re.compile(r"\([A-Z]{2,3}\)\s*$|^(section|part)\s+[A-Z0-9]+\b|^general aptitude|^technical section", re.I)
OPT_NUMBER = re.compile(r"^\s*\(([1-4])\)\s*(.*)$")
OPT_LETTER = re.compile(r"^\s*\(?([A-Da-d])[\)\.]\s*(.*)$")
START_N = re.compile(r"^\s*(\d{1,3})\s*[\.\)]\s+(\S.*)$")
START_Q = re.compile(r"^\s*(?:Q\.?|Question)\s*(\d{1,3})\s*[\.\):\-–]?\s*(.*)$", re.I)
MARK_RE = re.compile(r"Q\.?\s*(\d{1,3})\s*(?:[-–—]|to)\s*Q\.?\s*(\d{1,3})\s*(?:carry|carries|:|-|–)?\s*(ONE|TWO|THREE|FOUR|FIVE|\d+(?:\.\d+)?)\s*marks?", re.I)
WORDS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}


class PaperImportError(Exception):
    pass


# ============================================================ reading the PDF

def read_pdf_pages(stream):
    """Text of every page. Raises PaperImportError for a scanned (picture-only) or unreadable PDF."""
    from pypdf import PdfReader
    try:
        reader = PdfReader(stream)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:  # noqa: BLE001
                raise PaperImportError("This PDF is password protected. Remove the password and upload it again.")
        pages = []
        for page in reader.pages[:MAX_PAGES]:
            try:
                pages.append(page.extract_text() or "")
            except Exception:  # noqa: BLE001  one bad page must not stop the whole paper
                pages.append("")
    except PaperImportError:
        raise
    except Exception:  # noqa: BLE001
        raise PaperImportError("This file could not be read as a PDF.")
    if sum(len(p.strip()) for p in pages) < 150:
        raise PaperImportError("No text could be read. This looks like a scanned PDF (photos of pages). "
                               "Upload a PDF with selectable text, for example the one downloaded from the exam website.")
    return pages


def _norm(line):
    return re.sub(r"\d+", "#", line.strip().lower())


def _looks_like_content(line):
    """Option lines and question numbers are never page furniture, even when they repeat on every page."""
    return bool(OPT_LETTER.match(line) or OPT_NUMBER.match(line) or START_Q.match(line) or START_N.match(line) or MARK_RE.search(line))


def clean_lines(pages):
    """[(page_number, line)] without page headers and footers (a short line near the top or bottom of the page that repeats
    on most pages, and page numbers such as "DA 3/16")."""
    split = [[ln.strip() for ln in p.splitlines() if ln.strip()] for p in pages]
    counts = Counter()
    for lines in split:
        edge = lines[:3] + lines[-3:]
        for n in {_norm(x) for x in edge if len(x) <= 70 and not _looks_like_content(x)}:
            counts[n] += 1
    limit = max(2, int(len(pages) * 0.4))
    out = []
    for no, lines in enumerate(split, start=1):
        edge_idx = set(range(min(3, len(lines)))) | set(range(max(0, len(lines) - 3), len(lines)))
        for i, line in enumerate(lines):
            if len(pages) >= 3 and i in edge_idx and len(line) <= 70 and not _looks_like_content(line) and counts[_norm(line)] >= limit:
                continue
            if re.fullmatch(r"(page\s*)?\d{1,3}\s*(/|of)\s*\d{1,3}|[A-Z]{1,4}\s+\d{1,3}\s*/\s*\d{1,3}", line, re.I):
                continue
            out.append((no, line))
    return out


# ============================================================ cutting out the questions

INLINE_LETTER = re.compile(r"\(([A-D])\)")
FIGURE = re.compile(r"\b(figure|fig\.|diagram|graph|plot|image|picture|chart|shown (?:below|above)|following table)\b", re.I)
MSQ_WORDS = re.compile(r"one or more|more than one|\bMSQ\b|multiple correct|one or more than one", re.I)


def _longest_run(lines, rx):
    """Candidates that count 1, 2, 3 ... in order (one number may be missing). Takes the longest such run, so numbered
    instruction lists before the paper are skipped."""
    hits = [(i, int(m.group(1)), m.group(2)) for i, ln in enumerate(lines) for m in [rx.match(ln[1])] if m]
    best = []
    for s, (i, n, rest) in enumerate(hits):
        if n != 1:
            continue
        run, expected = [(i, 1, rest)], 2
        for j, num, r in hits[s + 1:]:
            if num == expected or num == expected + 1:
                run.append((j, num, r))
                expected = num + 1
        if len(run) > len(best):
            best = run
    return best


def _best_sequence(positions, order):
    """positions = [(index, key, text)]; the last chain whose keys follow `order` (A,B,C,D). Returns the 4 entries or None."""
    for a in range(len(positions) - 1, -1, -1):
        if positions[a][1] != order[0]:
            continue
        chain, want = [positions[a]], 1
        for p in positions[a + 1:]:
            if want < len(order) and p[1] == order[want]:
                chain.append(p)
                want += 1
        if len(chain) == len(order):
            return chain
    return None


def _join(parts):
    return re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()


def split_question(lines):
    """lines = list of text lines of one question (number already removed). Returns (stem, [options])."""
    for rx, order in ((OPT_LETTER, "ABCD"), (OPT_NUMBER, "1234")):
        pos = [(i, m.group(1).upper(), m.group(2)) for i, ln in enumerate(lines) for m in [rx.match(ln)] if m]
        chain = _best_sequence(pos, order)
        if chain:
            first = chain[0][0]
            opts = []
            for k, (i, _, rest) in enumerate(chain):
                end = chain[k + 1][0] if k + 1 < len(chain) else len(lines)
                opts.append(_join([rest] + lines[i + 1:end]))
            return _join(lines[:first]), opts
    text = " ".join(lines)
    marks = [(m.start(), m.end(), m.group(1)) for m in INLINE_LETTER.finditer(text)]
    chain = _best_sequence([(s, k, e) for s, e, k in marks], "ABCD")
    if chain:
        bounds = [(s, e) for s, _, e in chain]
        opts = [_join([text[bounds[k][1]:bounds[k + 1][0] if k + 1 < len(bounds) else len(text)]]) for k in range(4)]
        return _join([text[:bounds[0][0]]]), opts
    return _join(lines), []


def parse_paper(pages, exam_id="custom"):
    """-> {"questions": [...], "warnings": [...], "marks_ranges": [...]}. Question text is verbatim."""
    lines = clean_lines(pages)
    stop = len(lines)
    for i, (_, ln) in enumerate(lines):
        if re.search(r"END OF (THE )?(QUESTION PAPER|PAPER)|SPACE FOR ROUGH WORK", ln, re.I):
            if i > 5:
                stop = min(stop, i)
                break
    lines = lines[:stop]
    ranges, kept = [], []
    for page, ln in lines:                           # "Q.11 - Q.35 carry ONE mark each" lines give the marks
        m = MARK_RE.search(ln)
        if m:
            raw = m.group(3).upper()
            marks = WORDS.get(raw) or float(raw)
            ranges.append((int(m.group(1)), int(m.group(2)), int(marks) if float(marks).is_integer() else marks))
            for _ in range(2):                       # section titles just above the marker are not part of the last question
                if kept and HEADING.search(kept[-1][1]) and not _looks_like_content(kept[-1][1]):
                    kept.pop()
        else:
            kept.append((page, ln))
    lines = kept
    run_q, run_n = _longest_run(lines, START_Q), _longest_run(lines, START_N)
    run = run_q if len(run_q) >= len(run_n) else run_n
    if len(run) < 2:
        raise PaperImportError("Could not find numbered questions (Q.1, Q.2 ... or 1., 2. ...) in this PDF. "
                               "Check that it is a question paper with selectable text.")
    all_text = " ".join(ln for _, ln in lines[:80]).lower()
    gate_like = exam_id == "gate" or "general aptitude" in all_text
    warnings, questions = [], []
    for k, (idx, num, rest) in enumerate(run):
        end = run[k + 1][0] if k + 1 < len(run) else len(lines)
        body = ([rest] if rest.strip() else []) + [ln for _, ln in lines[idx + 1:end]]
        stem, options = split_question(body)
        marks = next((m for a, b, m in ranges if a <= num <= b), None)
        reasons = []
        if len(options) == 4 and not MSQ_WORDS.search(stem):
            kind = "mcq"
        elif len(options) == 4:
            kind = "msq"
        elif not options:
            kind = "nat"
        else:
            kind = "mcq"
            reasons.append(f"Found {len(options)} options (this exam hall supports 4). Check the original PDF.")
        if not stem or len(stem) < 8:
            reasons.append("The question text looks empty or very short.")
        if marks is None:
            reasons.append("Marks were not found in the paper: check them.")
        if FIGURE.search(stem):
            reasons.append("May contain a figure, graph or table that could not be copied. Open the original PDF page.")
        questions.append({"no": num, "id": f"q{num}", "section": "General Aptitude" if gate_like and num <= 10 else ("Technical Section" if gate_like else "Questions"),
                          "subject": "", "topic": "", "type": kind, "marks": marks if marks is not None else 1, "neg": 0.0,
                          "text": stem, "options": options if kind != "nat" else None, "answer": None, "explanation": "",
                          "page": lines[idx][0], "has_figure": bool(FIGURE.search(stem)), "skip": len(options) not in (0, 4),
                          "needs_review": reasons, "key_origin": "none", "neg_fixed": False})
    nums = [q["no"] for q in questions]
    missing = [n for n in range(1, nums[-1] + 1) if n not in nums]
    if missing:
        warnings.append("These question numbers were not found and are missing: " + ", ".join(map(str, missing[:20])) + ".")
    return {"questions": questions, "warnings": warnings, "marks_ranges": ranges}


# ============================================================ the answer key

KEY_TABLE = re.compile(r"^\s*(\d{1,3})\s+\d+\s+(MCQ|MSQ|NAT)\s+([A-Z]{1,4})\s+(.+?)\s+(\d+(?:\.\d+)?)\s+(\S+)\s*$", re.I)
LETTERS = re.compile(r"^[A-Da-d](?:\s*[,;&/]?\s*[A-Da-d]){0,3}$")
RANGE = re.compile(r"^-?\d+(?:\.\d+)?(?:\s*(?:to|-|–)\s*-?\d+(?:\.\d+)?)?$", re.I)
PAIR = re.compile(r"(?<![\w.])(\d{1,3})\s*[\-–:\.\)=]\s*([A-Da-d](?:\s*[,;&/]\s*[A-Da-d]){0,3}|-?\d+(?:\.\d+)?(?:\s*(?:to|-|–)\s*-?\d+(?:\.\d+)?)?)(?![\w.])")


def parse_key(text):
    """{question number: {"raw": "...", optional "type", "marks", "neg", "section"}} from an answer key given as text."""
    key = {}
    lines = [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    for ln in lines:                                       # official table: Q.No  Session  Type  Section  Key  Marks  Negative
        m = KEY_TABLE.match(ln)
        if m:
            neg = m.group(6)
            try:
                neg_value = float(neg)
            except ValueError:
                neg_value = 0.0
            key[int(m.group(1))] = {"raw": m.group(4).strip(), "type": m.group(2).lower(), "marks": float(m.group(5)),
                                    "neg": neg_value, "section": m.group(3).upper()}
    if len(key) >= 3:
        return key
    key = {}
    for ln in lines:                                       # simple lists: "1 A", "Q.2: C", "11 - 4.5 to 4.6", "1-A 2-C 3-B"
        pairs = list(PAIR.finditer(ln))
        if len(pairs) >= 2:
            for m in pairs:
                key.setdefault(int(m.group(1)), {"raw": m.group(2).strip()})
            continue
        m = re.match(r"^\s*(?:Q\.?\s*|Question\s*)?(\d{1,3})[\s\.\):\-–=]+(\S.*?)\s*$", ln, re.I)
        if m and (LETTERS.match(m.group(2)) or RANGE.match(m.group(2))):
            key.setdefault(int(m.group(1)), {"raw": m.group(2).strip()})
    return key


def answer_from_raw(kind, raw, n_options=4):
    """Convert a key entry to the stored answer: mcq ["B"], msq ["A","C"], nat {"low","high"}. None if it does not fit."""
    raw = str(raw or "").strip()
    if kind in ("mcq", "msq"):
        letters = re.findall(r"[A-Da-d1-4]", raw)
        letters = sorted({("ABCD"[int(x) - 1] if x in "1234" else x.upper()) for x in letters})
        if not letters or (kind == "mcq" and len(letters) != 1) or any(x not in "ABCD"[:max(n_options, 1)] for x in letters):
            return None
        return letters
    m = re.match(r"^(-?\d+(?:\.\d+)?)(?:\s*(?:to|-|–)\s*(-?\d+(?:\.\d+)?))?$", raw, re.I)
    if not m:
        return None
    low = float(m.group(1))
    high = float(m.group(2)) if m.group(2) is not None else low
    return {"low": min(low, high), "high": max(low, high)}


def apply_key(questions, key):
    """Put the key's answers (and, for the official table, type, marks and negative marks) on the questions. Returns a report."""
    matched, bad = 0, []
    for q in questions:
        k = key.get(q["no"])
        if not k:
            continue
        kind = q["type"]
        if k.get("type") in ("mcq", "msq") and q["options"]:
            kind = k["type"]
        elif k.get("type") == "nat" and not q["options"]:
            kind = "nat"
        elif k.get("type") and k["type"] != kind:
            q["needs_review"].append(f"The answer key says {k['type'].upper()} but the paper looks like {kind.upper()}.")
        ans = answer_from_raw(kind, k["raw"], len(q["options"] or []))
        if ans is None:
            bad.append(q["no"])
            q["needs_review"].append("The answer in the key could not be understood: " + k["raw"])
            continue
        q.update(type=kind, answer=ans, key_origin="official" if k.get("type") else "text")
        if k.get("marks"):
            q["marks"] = int(k["marks"]) if float(k["marks"]).is_integer() else k["marks"]
            q["needs_review"] = [r for r in q["needs_review"] if not r.startswith("Marks were not found")]
        if "neg" in k and k.get("type"):
            q["neg"], q["neg_fixed"] = (k["neg"] if kind == "mcq" else 0.0), True
        if k.get("section"):
            q["section"] = "General Aptitude" if k["section"] == "GA" else "Technical Section"
        matched += 1
    return {"matched": matched, "unreadable": bad, "total": len(questions)}
