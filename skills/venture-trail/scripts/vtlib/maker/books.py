"""Read a book by chapter: EPUB and text with nothing to install, PDF when pdftotext is there. Also checks that a quote is really in it.

The way of splitting, by chapter or else every 30,000 characters, comes from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  File: skills/read-book/SKILL.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: written as code; quotes are looked up instead of trusted.
"""
import difflib
from html.parser import HTMLParser
from pathlib import Path
import posixpath
import re
import unicodedata
from urllib.parse import unquote
import xml.etree.ElementTree as ET
import zipfile

from . import program
from .media import run
from ..values import require

PART = 30_000
BLOCK = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "br", "tr", "blockquote", "section", "article", "figcaption", "dt", "dd", "pre", "hr", "title"}


class _Text(HTMLParser):
    """Plain text and the first heading of a page."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.head, self.heading = [], 0, None, ""

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.skip += 1
        if tag in BLOCK:
            self.out.append("\n")
        if tag in ("h1", "h2", "h3") and not self.heading.strip():
            self.head = tag

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.skip = max(0, self.skip-1)
        if tag in BLOCK:
            self.out.append("\n")
        if tag == self.head:
            self.head = None

    def handle_data(self, data):
        if not self.skip:
            self.out.append(re.sub(r"\s+", " ", data))
            if self.head:
                self.heading += data


def strip(page):
    reader = _Text()
    reader.feed(page)
    reader.close()
    text = "\n".join(" ".join(l.split()) for l in "".join(reader.out).split("\n"))
    return re.sub(r"\n{2,}", "\n\n", text).strip(), " ".join(reader.heading.split())


def xml(raw, name):
    require(b"<!ENTITY" not in raw, f"{name} defines its own entities, which is not safe to read")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as error:
        raise ValueError(f"{name} in this book is damaged: {error}") from None


def tags(root, name):
    return [e for e in root.iter() if isinstance(e.tag, str) and e.tag.rsplit("}", 1)[-1] == name]


def epub(path):
    """(title, author, [(chapter, text)]) of an EPUB."""
    try:
        box = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise ValueError(f"{path.name} is not a readable EPUB file") from None
    with box:
        inside = {i.filename: i for i in box.infolist()}
        require(sum(i.file_size for i in inside.values()) < 500_000_000 and len(inside) < 20_000, "This book is too large when unpacked")

        def get(name):
            require(name in inside, f"{name} is missing from this book")
            require(inside[name].file_size < 30_000_000, f"{name} is too large")
            return box.read(name)
        if "META-INF/encryption.xml" in inside:
            locked = [e.get("URI", "") for e in tags(xml(get("META-INF/encryption.xml"), "encryption.xml"), "CipherReference")]
            require(all(re.search(r"\.(?:otf|ttf|woff2?)$", u, re.I) for u in locked), "This book is copy protected and cannot be read here. Use a copy without protection that you may read")
        package = next((e.get("full-path") for e in tags(xml(get("META-INF/container.xml"), "container.xml"), "rootfile")), None)
        require(package, "This file does not say where the book is")
        book, base = xml(get(package), package), posixpath.dirname(package)
        full = lambda href: posixpath.normpath(posixpath.join(base, unquote(href.split("#")[0])))  # noqa: E731
        items = {e.get("id"): e for e in tags(book, "item")}
        named = {}
        for e in items.values():
            where = full(e.get("href", ""))
            if where in inside and ("nav" in (e.get("properties") or "").split() or e.get("media-type") == "application/x-dtbncx+xml"):
                here = posixpath.dirname(where)
                raw = get(where).decode("utf-8", "replace")
                links = re.findall(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", raw, re.S) or [(m[1], m[0]) for m in re.findall(r"<text>(.*?)</text>.*?<content\b[^>]*src=[\"']([^\"']+)", raw, re.S)]
                for href, label in links:
                    named.setdefault(posixpath.normpath(posixpath.join(here, unquote(href.split("#")[0]))), strip(label)[0].replace("\n", " "))
        out = []
        for ref in tags(book, "itemref"):
            item = items.get(ref.get("idref"))
            where = full(item.get("href", "")) if item is not None else None
            if where not in inside or ref.get("linear") == "no" or "nav" in (item.get("properties") or "").split():
                continue
            text, heading = strip(get(where).decode("utf-8", "replace"))
            if not text:
                continue
            name = named.get(where) or heading
            if not name and out and named:
                out[-1] = (out[-1][0], out[-1][1]+"\n\n"+text)  # A page the contents list skips belongs to the chapter before.
            else:
                out.append((name or f"Part {len(out)+1}", text))
        first = lambda tag: next((" ".join((e.text or "").split()) for e in tags(book, tag) if e.text), None)  # noqa: E731
        require(out, "There is no text in this book. It may be made of pictures")
        return first("title") or path.stem, first("creator"), out


def split(text):
    """Chapters by their headings, or parts of equal length when there are none."""
    head = r"^(?:#{1,2}[ \t]+\S.*|(?:chapter|part|book|kapitel|chapitre|cap[i\u00ed]tulo)[ \t]+(?:\d+|[ivxlc]+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b[^\n]{0,80}|(?:prologue|epilogue|introduction|preface|foreword|afterword)[ \t]*)$"
    marks = [m for m in re.finditer(head, text, re.M | re.I)]
    out = []
    for m, after in zip(marks, [*marks[1:], None]):
        body = text[m.end():after.start() if after else len(text)].strip()
        if len(body) > 200:  # The table of contents repeats the headings with nothing between them.
            out.append((m[0].lstrip("# ").strip(), body))
    if len(out) >= 2:
        before = text[:marks[0].start()].strip()
        return ([("Before the first chapter", before)] if len(before) > 200 else [])+out
    out, at = [], 0
    while at < len(text):
        cut = len(text) if at+PART >= len(text) else max(text.rfind("\n\n", at+PART//2, at+PART), text.rfind(". ", at+PART//2, at+PART)+1, 0) or at+PART
        out.append((f"Part {len(out)+1}", text[at:cut].strip()))
        at = cut
    return [p for p in out if p[1]]


def read(path):
    path = Path(path)
    require(path.is_file(), f"There is no file {path}")
    require(path.stat().st_size < 200_000_000, f"{path.name} is too large")
    kind = path.suffix.lower()
    if kind == ".epub":
        return epub(path)
    if kind == ".pdf":
        text = run([program("pdftotext", "read a PDF (it is part of poppler)"), "-layout", "-enc", "UTF-8", str(path.resolve()), "-"], 120, "pdftotext").replace("\f", "\n")
        require(len(text.split()) > 50, f"{path.name} has almost no text. It is probably a scan, which needs text recognition first")
        return path.stem, None, split(text)
    require(kind in (".txt", ".md", ".markdown"), "Give an .epub, .txt, .md or .pdf file")
    text = path.read_text(encoding="utf-8-sig", errors="strict").replace("\r\n", "\n")
    require(text.strip(), f"{path.name} is empty")
    return path.stem, None, split(text)


def flat(text):
    """Text for comparing: one kind of quote and dash, no line breaks, no case."""
    text = unicodedata.normalize("NFKC", text).translate({0x2018: "'", 0x2019: "'", 0x201c: '"', 0x201d: '"', 0x2013: "-", 0x2014: "-", 0xad: None})
    return " ".join(text.casefold().split())


def quote(chapters, words):
    """Where a quote stands, or the closest passage when the words are not there."""
    want = flat(words).strip(" .\"'")
    require(len(want.split()) >= 3, "Give at least three words of the quote")
    for name, text in chapters:
        if want in flat(text):
            return dict(found=True, chapter=name, near=None, likeness=1.0)
    best, many = (0, None, None), len(want.split())
    for name, text in chapters:
        have = flat(text).split()
        bag = set(want.split())
        for i in range(0, max(1, len(have)-many+1), max(1, many//4)):
            piece = have[i:i+many]
            if len(bag & set(piece)) >= len(bag)*0.5:
                score = difflib.SequenceMatcher(None, want, " ".join(piece), autojunk=False).ratio()
                if score > best[0]:
                    best = (score, name, " ".join(piece))
    return dict(found=False, chapter=best[1], near=best[2], likeness=round(best[0], 2))
