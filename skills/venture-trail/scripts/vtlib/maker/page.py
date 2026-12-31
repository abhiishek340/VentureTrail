"""Check one HTML page for faults that need no judgement: names, headings, zoom, themes, dead links.

Which faults to look for comes from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  Files: skills/product-manager/references/ui-quality.md, skills/product-manager/references/ui-sweep.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: only what the page's text can prove, as code. How it looks and feels still needs eyes and a browser.
"""
import collections
from html.parser import HTMLParser
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

from ..values import require

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found, self.stack, self.ids, self.css, self.words, self.scripts, self.frames = [], [], collections.Counter(), "", 0, 0, []

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        node = dict(tag=tag, at=self.getpos()[0], a=a, text="", bare="alt" not in a, inside=[n["tag"] for n in self.stack], label=next((n for n in reversed(self.stack) if n["tag"] == "label"), None))
        self.found.append(node)
        self.scripts += tag == "script"
        if a.get("id"):
            self.ids[a["id"]] += 1
        if tag == "img" or tag == "svg":
            self.say(a.get("alt") or a.get("aria-label") or "")
        if tag not in VOID:
            self.stack.append(node)

    def say(self, text):
        for n in self.stack:
            n["text"] += text+" "

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack:
            self.stack.pop()

    def handle_endtag(self, tag):
        at = next((i for i in range(len(self.stack)-1, -1, -1) if self.stack[i]["tag"] == tag), None)
        if at is not None:
            del self.stack[at:]

    def handle_data(self, data):
        top = self.stack[-1]["tag"] if self.stack else ""
        if top == "style":
            self.css += data
        elif top != "script":
            self.say(data)
            self.words += len(data.split())


def named(n, page):
    a = n["a"]
    return bool(n["text"].strip() or a.get("aria-label", "").strip() or a.get("title", "").strip() or any(i in page.ids for i in a.get("aria-labelledby", "").split()))


def check(text, name="page"):
    """Findings as {level, rule, line, what}, and what could not be judged."""
    page, out = _Page(), []
    page.feed(text)
    page.close()

    def say(level, rule, line, what):
        out.append(dict(level=level, rule=rule, line=line, what=what))
    every = lambda *tags: [n for n in page.found if n["tag"] in tags]  # noqa: E731
    html_, metas = every("html"), {n["a"].get("name", "").lower(): n["a"].get("content", "") for n in every("meta")}
    if not (html_ and html_[0]["a"].get("lang", "").strip()):
        say("high", "language", 1, "The page does not say its language (<html lang>), so it may be read out in the wrong one")
    titles = [n for n in every("title") if "svg" not in n["inside"]]
    if not titles or not titles[0]["text"].strip():
        say("high", "title", 1, "The page has no title")
    view = metas.get("viewport")
    if view is None:
        say("high", "viewport", 1, "No viewport is set, so phones show the page tiny")
    elif re.search(r"user-scalable\s*=\s*(?:no|0)|maximum-scale\s*=\s*(?:1(?:\.0*)?|0[\d.]*)\s*(?:,|$)", view):
        say("high", "zoom", 1, "The page forbids zooming")
    heads = every("h1", "h2", "h3", "h4", "h5", "h6")
    ones = [n for n in heads if n["tag"] == "h1"]
    drawn = page.scripts and page.words < 40
    if len(ones) != 1 and not drawn:
        say("medium", "main heading", ones[1]["at"] if ones else 1, f"{len(ones)} main headings (h1). There should be one")
    for a, b in zip(heads, heads[1:]):
        if int(b["tag"][1])-int(a["tag"][1]) > 1:
            say("low", "heading order", b["at"], f"{b['tag']} follows {a['tag']}. A level is skipped")
    for n in every("img"):
        if n["bare"] and n["a"].get("role") not in ("presentation", "none") and n["a"].get("aria-hidden") != "true":
            say("high", "picture", n["at"], f"A picture has no description: {n['a'].get('src', '')[:60]}. Use alt=\"\" if it is only decoration")
    fors = {n["a"].get("for") for n in every("label")}
    for n in every("input", "select", "textarea"):
        kind = n["a"].get("type", "text").lower()
        if kind in ("hidden", "submit", "button", "reset", "image"):
            continue
        if not (n["a"].get("id") in fors and n["a"].get("id") or n["label"] or n["a"].get("aria-label", "").strip() or any(i in page.ids for i in n["a"].get("aria-labelledby", "").split())):
            say("high", "field name", n["at"], f"A field has no label ({n['a'].get('name') or kind}). Grey text inside it is not one" if n["a"].get("placeholder") else f"A field has no label ({n['a'].get('name') or kind})")
    for n in every("button", "a"):
        if n["tag"] == "a" and "href" not in n["a"]:
            continue
        if not named(n, page):
            say("high", "no name", n["at"], f"A {'button' if n['tag'] == 'button' else 'link'} has no name, so a screen reader cannot say what it does")
        elif n["tag"] == "a" and re.fullmatch(r"(?i)\W*(?:click here|here|read more|more|link|learn more)\W*", n["text"]):
            say("low", "vague link", n["at"], f"\"{n['text'].strip()}\" does not say where it leads")
    for n in every("a"):
        goal = n["a"].get("href")
        if goal is not None and (goal.strip() in ("", "#") or goal.lower().startswith("javascript:")):
            say("medium", "dead link", n["at"], f"\"{n['text'].strip()[:40]}\" leads nowhere. If it does something, make it a button")
        elif goal and re.match(r"#[^/!]", goal) and urllib.parse.unquote(goal[1:]) not in page.ids and goal != "#top" and goal[1:] not in {m["a"].get("name") for m in every("a")}:
            say("medium", "dead link", n["at"], f"{goal} is not on this page")
        if n["a"].get("target") == "_blank" and "noopener" not in n["a"].get("rel", "") and "noreferrer" not in n["a"].get("rel", "") and re.match(r"https?:", goal or ""):
            say("low", "new window", n["at"], f"{goal[:60]} opens a new window without rel=\"noopener\"")
    for n in page.found:
        if n["tag"] in ("div", "span", "li", "td", "p") and "onclick" in n["a"] and not (n["a"].get("role") and n["a"].get("tabindex")):
            say("high", "mouse only", n["at"], f"A {n['tag']} reacts to clicks but not to the keyboard. Use a button")
        if re.fullmatch(r"[1-9]\d*", n["a"].get("tabindex", "")):
            say("medium", "tab order", n["at"], "tabindex above 0 makes the keyboard jump around")
        if "autoplay" in n["a"] and "muted" not in n["a"]:
            say("medium", "sound", n["at"], "This starts with sound by itself")
    out += [dict(level="medium", rule="double id", line=1, what=f"The id {i!r} is used {n} times") for i, n in page.ids.items() if n > 1]
    if not every("main") and not any(n["a"].get("role") == "main" for n in page.found):
        say("low", "main part", 1, "No <main>, so readers cannot skip the menu")
    css = page.css+" ".join(n["a"].get("style", "") for n in page.found)
    outside = [n for n in every("link") if "stylesheet" in n["a"].get("rel", "")]
    if page.css:
        dark, scheme = "prefers-color-scheme" in css, "color-scheme" in metas or re.search(r"(?<!-)color-scheme\s*:", css)
        if dark and not scheme:
            say("low", "themes", 1, "There is a dark theme but no color-scheme, so fields and scroll bars stay light")
        if re.search(r"outline\s*:\s*(?:none|0)\b", css) and ":focus-visible" not in css:
            say("high", "focus", 1, "The style removes the mark around the focused element and gives no other")
        if re.search(r"(?:animation|transition)\s*:", css) and "prefers-reduced-motion" not in css:
            say("low", "motion", 1, "Things move, also for people who asked their system for less motion")
        colours = {c.lower() for c in re.findall(r"#[0-9a-fA-F]{3,8}\b", re.sub(r"--[\w-]+\s*:[^;}]*", "", css))}
        if len(colours) > 12:
            say("low", "colours", 1, f"{len(colours)} different colours are written straight into the style. Name them once as variables")
    unjudged = ["How it looks, contrast, timing and whether the buttons work need a browser"]
    if drawn:
        unjudged.insert(0, "This page is drawn by a script, so its text holds almost nothing to check. Save the finished page from the browser and check that file")
    if outside:
        unjudged.append(f"{len(outside)} style sheets in other files were not read")
    return dict(page=name, words=page.words, findings=sorted(out, key=lambda f: (("high", "medium", "low").index(f["level"]), f["line"])), not_judged=unjudged)


def read(where, opener=None):
    """HTML from a file or an address."""
    if not re.match(r"(?i)https?://", where):
        path = Path(where)
        require(path.is_file(), f"There is no file {where}")
        require(path.stat().st_size < 10_000_000, f"{path.name} is too large")
        return path.read_text(encoding="utf-8", errors="replace")
    try:
        with (opener or urllib.request.build_opener()).open(urllib.request.Request(where, headers={"User-Agent": "venturetrail", "Accept": "text/html"}), timeout=20) as answer:
            require("html" in (answer.headers.get("Content-Type") or "html"), f"{where} is not a web page")
            raw = answer.read(10_000_001)
            require(len(raw) <= 10_000_000, "This page is too large")
            return raw.decode(answer.headers.get_content_charset() or "utf-8", "replace")
    except urllib.error.HTTPError as error:
        raise ValueError(f"{where} answered {error.code}") from None
    except OSError as error:
        raise ValueError(f"{where} could not be reached: {error}") from None
