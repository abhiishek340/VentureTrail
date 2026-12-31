"""Slides from a Markdown outline: one HTML file that needs nothing else, checks before you present, and a PDF through an installed Chrome.

The limits for full slides, the list of empty phrases and the page shell come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  Files: skills/slide-deck/references/narrative-and-voice.md, skills/slide-deck/references/export.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: no React, Playwright or upload; slides are real text.

The outline: `# ` starts the title or a section slide, `## ` a slide. Inside a slide, `Eyebrow: `, `Source: ` and `Notes:` lines,
`|||` between columns, and pictures as ![what it shows](file.png).
"""
import base64
import html
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from . import HERE, yaml_lite
from .paste import as_html
from ..values import require

FULL = {"talk": dict(bullets=3, sentences=2, words=45, rows=5), "read": dict(bullets=6, sentences=5, words=110, rows=9)}
EMPTY = ("dive deep", "dive in", "deep dive", "deep-dive", "leverage", "unlock", "supercharge", "turbocharge", "game-changing", "game changer", "paradigm shift", "next-level", "synergy", "synergies", "ecosystem", "holistic",
         "robust", "scalable", "future-proof", "empower", "empowering", "enabling", "transforming", "journey", "best-in-class", "world-class", "cutting-edge", "in today's fast-paced world", "now more than ever", "in an era of")
CLAIM = re.compile(r"\d[\d.,]*\s?%|[$\u20ac\u00a3]\s?\d[\d.,]*\s?(?:[kmb]\b|million|billion)?|\b\d[\d.,]*\s?(?:x|times|million|billion|percent)\b|\b\d{1,3}(?:,\d{3})+\b", re.I)
KINDS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
CHROME = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")


def parse(text):
    """The outline as (facts, slides)."""
    facts, head = {}, re.match(r"---\n(.*?)\n---\n", text, re.S)
    if head:
        facts, text = yaml_lite.read(head[1]), text[head.end():]
        require(isinstance(facts, dict), "The lines between --- at the top are written as name: value")
    require(facts.get("density", "talk") in FULL, "density is talk (you speak) or read (people read alone)")
    slides, fenced, in_notes = [], False, False
    for n, line in enumerate(text.split("\n"), 1):
        fenced ^= bool(re.match(r"\s*(?:```|~~~)", line)) and not in_notes
        start = None if fenced else re.match(r"(##?)\s+(\S.*)", line)
        if start:
            slides.append(dict(level=len(start[1]), title=start[2].strip(), eyebrow="", source="", body=[], notes=[], line=n))
            in_notes = False
            continue
        if not slides:
            require(not line.strip(), f"Line {n} comes before the first slide. Start a slide with `# ` or `## `")
            continue
        slide, mark = slides[-1], None if fenced else re.match(r"(Eyebrow|Source|Notes):\s*(.*)", line)
        if mark and mark[1] == "Notes":
            in_notes = True
            slide["notes"] += [mark[2]] if mark[2] else []
        elif mark and not in_notes:
            slide[mark[1].lower()] = mark[2].strip()
        else:
            slide["notes" if in_notes else "body"].append(line)
    require(slides, "There are no slides. Start each one with `# ` or `## `")
    for s in slides:
        s["body"], s["notes"] = "\n".join(s["body"]).strip(), "\n".join(s["notes"]).strip()
    facts.setdefault("title", slides[0]["title"])
    return facts, slides


def check(facts, slides):
    """What to fix before presenting, as (slide number, level, sentence)."""
    out, full = [], FULL[facts.get("density", "talk")]
    seen = {}
    for n, s in enumerate(slides, 1):
        prose = re.sub(r"```[\s\S]*?```|!\[[^\]]*\]\([^)]*\)", "", s["body"])
        for part in prose.split("|||"):
            bullets = len(re.findall(r"^\s*(?:[-*+]|\d+[.)])\s+\S", part, re.M))
            if bullets > full["bullets"]:
                out.append((n, "full", f"{bullets} points in one list or column. {full['bullets']} is the most here, so split the slide"))
        plain = "\n".join(l for l in prose.split("\n") if not re.match(r"\s*(?:[-*+]\s|\d+[.)]\s|\||#|>)", l))
        sentences = len(re.findall(r"[.!?](?:\s|$)", plain))
        if sentences > full["sentences"]:
            out.append((n, "full", f"{sentences} sentences of text. {full['sentences']} is the most here. Move the rest to the notes"))
        words = len(re.findall(r"\w+", prose))
        if words > full["words"]:
            out.append((n, "full", f"{words} words. Above {full['words']} the text gets small or hard to follow"))
        rows = len(re.findall(r"^\s*\|", prose, re.M))-1
        if rows > full["rows"]:
            out.append((n, "full", f"A table of {rows} rows. Show the {full['rows']} that matter"))
        if len(s["title"]) > 90:
            out.append((n, "full", "The heading is longer than two lines"))
        claims = CLAIM.findall(s["title"]+"\n"+prose)
        if claims and not s["source"] and not re.search(r"\]\(https?://|https?://", prose):
            out.append((n, "source", f"No source for {', '.join(dict.fromkeys(c.strip() for c in claims[:4]))}. Add a line `Source: ...`, or take the number out"))
        for phrase in EMPTY:
            if re.search(rf"\b{re.escape(phrase)}(?:s|d|ing)?\b", (s["title"]+" "+prose).lower()):
                out.append((n, "words", f"\"{phrase}\" says nothing. Write what happens"))
        for alt, file in re.findall(r"!\[([^\]]*)\]\(([^)]*)\)", s["body"]):
            if not alt.strip():
                out.append((n, "picture", f"{file} has no description for people who cannot see it"))
        if n == 1 and re.match(r".{0,40}\b(?:is|are) (?:a|an|the)\b", s["title"]):
            out.append((n, "words", "The deck opens with a definition. Open with the point"))
        if facts.get("density", "talk") == "talk" and not s["notes"]:
            out.append((n, "notes", "No speaker notes"))
        key = s["title"].casefold()
        if key in seen:
            out.append((n, "words", f"Same heading as slide {seen[key]}"))
        seen.setdefault(key, n)
    if type(facts.get("minutes")) is int and not facts["minutes"]*0.5 <= len(slides) <= facts["minutes"]*2:
        out.append((0, "length", f"{len(slides)} slides for {facts['minutes']} minutes. Usual is one a minute, give or take half"))
    return [dict(slide=n, kind=k, text=t) for n, k, t in out]


def picture(home, alt, file):
    path = (home/file).resolve()
    require(home.resolve() in path.parents, f"The picture {file} is outside the folder of the outline")
    require(path.suffix.lower() in KINDS, f"{file}: use png, jpg, gif or webp")
    require(path.is_file(), f"There is no picture {file}")
    require(path.stat().st_size <= 5_000_000, f"{file} is larger than 5 MB")
    return f'<p><img alt="{html.escape(alt)}" src="data:{KINDS[path.suffix.lower()]};base64,{base64.b64encode(path.read_bytes()).decode()}"></p>'


def body_html(text, home):
    out = []
    for piece in re.split(r"^\s*(!\[[^\]]*\]\([^)\s]+\))\s*$", text, flags=re.M):
        image = re.fullmatch(r"!\[([^\]]*)\]\(([^)\s]+)\)", piece)
        out.append(picture(home, image[1], image[2]) if image else as_html(piece).strip() if piece.strip() else "")
    return "\n".join(x for x in out if x)


def render(facts, slides, home="."):
    """The whole deck as one HTML page."""
    home, out = Path(home), []
    for n, s in enumerate(slides, 1):
        level = 1 if n == 1 else 2
        columns = re.split(r"^\s*\|\|\|\s*$", s["body"], flags=re.M)
        inner = [body_html(c, home) for c in columns]
        parts = [f'<p class="eyebrow">{html.escape(s["eyebrow"])}</p>' if s["eyebrow"] else "", f"<h{level}>{html.escape(s['title'])}</h{level}>",
                 '<div class="columns">'+"".join(f"<div>{c}</div>" for c in inner)+"</div>" if len(inner) > 1 else inner[0],
                 f'<p class="source">Source: {html.escape(s["source"])}</p>' if s["source"] else "", f'<div class="notes">{html.escape(s["notes"])}</div>' if s["notes"] else ""]
        out.append(f'<section class="slide" aria-label="Slide {n} of {len(slides)}">\n'+"\n".join(p for p in parts if p)+"\n</section>")
    page = (HERE/"deck.html").read_text(encoding="utf-8")
    fill = {"@LANG@": html.escape(str(facts.get("lang") or "en")), "@TITLE@": html.escape(str(facts["title"])), "@SLIDES@": "\n".join(out)}
    return re.sub("|".join(fill), lambda m: fill[m[0]], page)


def chrome():
    found = next((p for p in CHROME if Path(p).is_file()), None) or next(filter(None, map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"))), None)
    require(found, "A PDF needs Chrome, Chromium or Edge on this computer. Without one, open the HTML file in your browser and print it to a PDF")
    return found


def pdf(page, target, program=None, wait=60):
    """Print the page to a PDF with a Chrome of its own, which has an empty profile and is closed again. Returns the number of pages."""
    page, target = Path(page).resolve(), Path(target).resolve()
    folder = Path(tempfile.mkdtemp(prefix="venturetrail-deck-"))
    try:
        made = folder/"deck.pdf"
        with subprocess.Popen([program or chrome(), "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--disable-background-networking", "--disable-sync", f"--user-data-dir={folder}/profile",
                               "--no-pdf-header-footer", f"--print-to-pdf={made}", page.as_uri()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as run:
            until, size = time.monotonic()+wait, -1
            while run.poll() is None and time.monotonic() < until:  # Some versions write the file and never end.
                now = made.stat().st_size if made.exists() else -1
                if now > 0 and now == size and made.read_bytes()[-1024:].rstrip().endswith(b"%%EOF"):
                    break
                size = now
                time.sleep(0.3)
            if run.poll() is None:
                run.terminate()
                try:
                    run.wait(10)
                except subprocess.TimeoutExpired:
                    run.kill()
        raw = made.read_bytes() if made.exists() else b""
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    require(raw.startswith(b"%PDF"), "Chrome did not write a PDF. Open the HTML file and print it from the browser")
    target.write_bytes(raw)
    return len(re.findall(rb"/Type\s*/Page\b", raw))
