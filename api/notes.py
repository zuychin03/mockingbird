"""Role notes read from a file (V1.3 D16): the text goes into the plan page's notes box, where the
user checks it before saving.

PDF through pypdf; .docx through `zipfile` and `xml.etree`, since python-docx needs lxml, a
compiled wheel. A .doc file or a PDF with no text layer is refused with a sentence saying what to
do instead. This lives in `api/` so `app/` stays standard library (`test_nfr`).
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import PurePath
from xml.etree import ElementTree

from app import review

MAX_BYTES = 10 * 1024 * 1024
# A .docx is a zip; this caps what its document part may inflate to.
MAX_XML_BYTES = 30 * 1024 * 1024
MAX_PAGES = 40
TEXT = {".txt", ".md", ".markdown"}
KINDS = "a PDF, a Word .docx, or a .txt or .md file"

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_HEADING = re.compile(r"^heading\s*([1-6])$", re.I)


def extract(name: str, data: bytes) -> str:
    """The file's text, tidied, or ValueError with a sentence for the page."""
    ext = PurePath(name or "").suffix.lower()
    if not data:
        raise ValueError("that file is empty")
    if len(data) > MAX_BYTES:
        raise ValueError("that file is %.1f MB; the limit is %d MB"
                         % (len(data) / 1024 / 1024, MAX_BYTES // 1024 // 1024))
    if ext == ".doc":
        raise ValueError("an old Word .doc file can't be read. Save it as .docx in Word, or copy "
                         "the text in")
    if ext == ".pdf":
        text = _pdf(data)
    elif ext == ".docx":
        text = _docx(data)
    elif ext in TEXT:
        text = _plain(data)
    else:
        raise ValueError("%s files can't be read. Add %s, or copy the text in"
                         % (ext or "Those", KINDS))
    return tidy(text)


def tidy(text: str) -> str:
    text = review.plain_letters(text)
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _plain(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    # Notepad's older default on Windows.
    try:
        return data.decode("cp1252")
    except UnicodeDecodeError:
        raise ValueError("that file isn't readable text. Save it as UTF-8, or copy the text in") from None


def _pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ValueError("this copy of Mockingbird can't read PDFs: the pypdf package is "
                         "missing. Copy the text in instead") from None

    try:
        reader = PdfReader(io.BytesIO(data))
        locked = reader.is_encrypted and not reader.decrypt("")
        count = 0 if locked else len(reader.pages)
        pages = ([page.extract_text() or "" for page in reader.pages]
                 if 0 < count <= MAX_PAGES else [])
    # pypdf raises many kinds of error on a damaged or unusual file, its own and the builtins.
    except Exception as e:
        raise ValueError("that PDF couldn't be read. Copy the text in instead") from e
    if locked:
        raise ValueError("that PDF is password-protected. Copy the text in, or save a copy "
                         "without the password")
    if count > MAX_PAGES:
        raise ValueError("that PDF has %d pages, and role notes are at most 1,000 words. Add the "
                         "pages about the job, or copy the text in" % count)
    text = "\n\n".join(pdf_lists(pdf_headings(p.strip())) for p in pages)
    if not text.strip():
        raise ValueError("that PDF has no text in it, only images, so it looks like a scan. "
                         "Copy the text in, or add the file the scan was made from")
    return text


_BULLET = re.compile(r"^[-*\u2022\u2013\d]")
# A line ending in one of these runs on to the next: "Kafka and Terraform on" / "AWS.".
_JOINING = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on", "or",
            "our", "the", "their", "to", "with", "your"}


def _heading_like(line: str) -> bool:
    words = line.split()
    return (0 < len(words) <= 6 and len(line) <= 50 and line[0].isupper()
            and line[-1] not in ".,;:!?" and ":" not in line and not _BULLET.match(line)
            and not any(c.isdigit() for c in line))


def _open_line(line: str, width: int) -> bool:
    """A line that could be a list item: capitalised, unpunctuated at the end, not ending in a
    joining word, and short of a full wrapped line."""
    return (bool(line) and (line[0].isupper() or line[0].isdigit()) and line[-1] not in ".,;:!?"
            and line.split()[-1].lower() not in _JOINING
            and (width < 60 or len(line) < 0.85 * width)      # no paragraph on the page to measure
            and not line.startswith(("#", "- ")))


def pdf_lists(text: str) -> str:
    """A PDF's unbulleted list lines marked "- ", so each is read as its own sentence. Without
    the marks a Benefits list was one sentence: asked about the learning budget, the interviewer
    read out every benefit and the table under them (live check, 13/12). A line is an item when
    it could be one and the next line starts a new one, unless the next is a short finished
    line such as "Engineering.", which ends a sentence wrapped in a narrow column. The last line
    of a run of items is one too."""
    lines = text.split("\n")
    width = max((len(x.strip()) for x in lines), default=0)
    marked: list[bool] = []
    for i, raw in enumerate(lines):
        line = raw.strip()
        after = lines[i + 1].strip() if i + 1 < len(lines) else ""
        ends_wrap = after[-1:] in (".", "!", "?") and len(after.split()) <= 3
        starts_item = bool(after) and (after[0].isupper() or after[0].isdigit())
        last_of_run = bool(marked and marked[-1]) and not after
        marked.append(_open_line(line, width) and ((starts_item and not ends_wrap) or last_of_run))
    return "\n".join("- " + raw.strip() if m else raw for raw, m in zip(lines, marked))


def pdf_headings(text: str) -> str:
    """A PDF's text with its heading lines marked as Markdown headings.

    A PDF does not say which lines are headings, so "Learning budget" ran into the paragraph
    under it and the interviewer read it aloud as one sentence. A heading here is a short line
    with no closing punctuation, colon or digit (a table row or an address has digits), well
    under the page's longest line (a sentence wrapped onto the next line runs near the full
    width), between two lines that do not look like headings, the second starting with a
    capital. A run of short lines, such as a list of skills, is left alone. Measured on an
    Edge-printed job pack on 13/12: 8 of 9 headings found; the miss sat above a table's header
    row. The text goes into the notes box to be checked
    before it is saved, so a wrong guess costs an edit."""
    lines = text.split("\n")
    width = max((len(x.strip()) for x in lines), default=0)
    out: list[str] = []
    for i, raw in enumerate(lines):
        line = raw.strip()
        before = lines[i - 1].strip() if i else ""
        after = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if (_heading_like(line) and len(line) <= 0.6 * width and not _heading_like(before)
                and after and after[0].isupper() and not _heading_like(after)):
            if out and out[-1]:
                out.append("")
            out += ["## " + line, ""]
        else:
            out.append(raw)
    return "\n".join(out)


def _docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > MAX_XML_BYTES:
                raise ValueError("that Word file is too large to read")
            root = ElementTree.fromstring(z.read(info))
    except ValueError:
        raise
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, OSError) as e:
        raise ValueError("that Word file couldn't be read. Open it in Word and save it as .docx "
                         "again, or copy the text in") from e
    body = root.find(_W + "body")
    out: list[str] = []
    for child in [] if body is None else list(body):
        if child.tag == _W + "p":
            block = _paragraph(child)
        elif child.tag == _W + "tbl":
            block = _table(child)
        else:
            continue
        if not block:
            continue
        # A list stays one block, one item to a line.
        if out and block.startswith("- ") and out[-1].split("\n")[-1].startswith("- "):
            out[-1] += "\n" + block
        else:
            out.append(block)
    return "\n\n".join(out)


def _runs(el) -> str:
    parts: list[str] = []
    for node in el.iter():
        if node.tag == _W + "t" and node.text:
            parts.append(node.text)
        elif node.tag == _W + "tab":
            parts.append("\t")
        elif node.tag in (_W + "br", _W + "cr"):
            parts.append("\n")
    return "".join(parts).strip()


def _paragraph(p) -> str:
    """Headings keep their level as Markdown, since the notes reader splits on headings and a
    `[cannot answer]` heading is how a section is marked."""
    text = _runs(p)
    if not text:
        return ""
    ppr = p.find(_W + "pPr")
    style = ppr.find(_W + "pStyle") if ppr is not None else None
    name = (style.get(_W + "val") or "") if style is not None else ""
    if name.lower() == "title":
        return "# " + text
    m = _HEADING.match(name)
    if m:
        return "#" * int(m.group(1)) + " " + text
    if ppr is not None and ppr.find(_W + "numPr") is not None:
        return "- " + text
    return text


def _table(tbl) -> str:
    rows = []
    for tr in tbl.findall(_W + "tr"):
        cells = [_runs(tc).replace("\n", " ") for tc in tr.findall(_W + "tc")]
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows)
