"""Make text ready to share: find secrets and private data, tidy terminal output, and write it the way each place expects.

The patterns and the notes about each place come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  Files: skills/paste/references/secret-patterns.md, skills/paste/references/destinations.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: tables turned into code, more patterns, private data, escaping. Nothing is ever uploaded.
"""
import collections
import html
import math
import re

from . import markup
from .. import evidence
from ..values import require

SECRET = {
    "AWS access key": r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "GitHub token": r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})",
    "Anthropic key": r"\bsk-ant-[A-Za-z0-9_-]{20,}",
    "OpenAI key": r"\bsk-(?!ant-)[A-Za-z0-9_-]{20,}",
    "Stripe key": r"\b(?:(?:sk|rk)_(?:live|test)|pk_live)_[A-Za-z0-9]{16,}",  # A pk_test key is made to be public.
    "Stripe webhook secret": r"\bwhsec_[A-Za-z0-9+/=]{20,}",
    "Slack token": r"\bxox[abeprs]-[A-Za-z0-9-]{10,}",
    "Slack webhook": r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+",
    "Discord bot token": r"\b[MN][A-Za-z0-9]{23,25}\.[\w-]{6}\.[\w-]{27,}",
    "Discord webhook": r"https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+",
    "Bearer token": r"(?i)\bbearer\s+[A-Za-z0-9_.~+/=-]{20,}",
    "JWT": r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",
    "private key": r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----[\s\S]*?(?:-----END (?:[A-Z0-9]+ )*PRIVATE KEY-----|\Z)",
    "address with a password": r"\b[a-z][a-z0-9+.-]*://[^/\s:@]*:[^/\s@]+@[^\s\"'<>]+",
    "Notion key": r"\b(?:secret_[A-Za-z0-9]{43}|ntn_[A-Za-z0-9]{40,})",
    "Linear key": r"\blin_api_[A-Za-z0-9]{40,}",
    "Vercel token": r"\bvrcl_[A-Za-z0-9_-]{20,}",
    "Google key": r"\bAIza[A-Za-z0-9_-]{35}",
    "npm token": r"\bnpm_[A-Za-z0-9]{36}\b",
    "password": evidence.SECRETS["password"],
}
NEAR = re.compile(r"(?i)key|token|secret|passw|\bapi\b|auth|credential")
FINE = re.compile(r"(?i)\b(?:commit|sha\d*|integrity|checksum|digest|fingerprint|etag|revision)\b|sha(?:256|384|512)-")
PRIVATE = {
    "e-mail address": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b",
    "payment card": r"(?<![\d.-])(?:\d[ -]?){12,18}\d(?![\d.-])",
    "bank account (IBAN)": r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b",
    "US social security number": r"\b(?!000|666|9)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b",
    "phone number": r"(?<![\w.+-])(?:\+\d{1,3}[ .-]?)(?:\(?\d{1,4}\)?[ .-]?){2,5}\d{2,4}(?!\w)|(?<![\w.-])\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?![\w-])",
    "home folder name": r"(?:/Users/|/home/|C:\\Users\\)(?!shared\b|you\b|name\b|runner\b)[^/\\\s\"']+",
    "private network address": r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
}
SAMPLE = re.compile(r"(?i)@(?:[\w-]+\.)*(?:example\.(?:com|org|net)|[\w-]+\.(?:test|invalid|example)|localhost)\b|^(?:git|noreply)@")
# Longest text a place takes, and the length above which people stop reading.
PLACES = {"plain": (None, None), "markdown": (None, None), "github": (65_536, None), "notion": (None, None), "slack": (40_000, 4_000), "email": (None, None), "email-html": (None, None),
          "html": (None, None), "x": (280, 280), "linkedin": (3_000, 400)}


def surprise(text):
    """Bits per character. Random keys come out high, words low."""
    many = collections.Counter(text)
    return -sum(n/len(text)*math.log2(n/len(text)) for n in many.values())


def luhn(digits):
    total = 0
    for i, c in enumerate(reversed(digits)):
        n = int(c)*(1+i % 2)
        total += n-9 if n > 9 else n
    return total % 10 == 0


def iban_ok(text):
    text = text.replace(" ", "")
    return 15 <= len(text) <= 34 and int("".join(str(int(c, 36)) for c in text[4:]+text[:4])) % 97 == 1


def mask(value):
    value = value.replace("\n", " ")
    return f"{value[:4]}...{value[-4:]}" if len(value) > 15 else value[:2]+"..."


def find(text):
    """Everything that should not leave by accident, in order. `level` is secret, maybe or private."""
    out = []

    def note(level, kind, start, end):
        if not any(start < f["end"] and end > f["start"] for f in out):
            out.append(dict(level=level, kind=kind, line=text.count("\n", 0, start)+1, shown=mask(text[start:end]), start=start, end=end))

    for kind, pattern in SECRET.items():
        for m in re.finditer(pattern, text):
            note("secret", kind, *m.span())
    for m in re.finditer(r"[A-Za-z0-9+/_=-]{20,}", text):
        value, line = m[0], text[text.rfind("\n", 0, m.start())+1:(text.find("\n", m.end())+1 or len(text)+1)-1]
        before = text[max(0, m.start()-60):m.start()]
        mixed = re.search(r"\d", value) and re.search(r"[a-z]", value) and re.search(r"[A-Z]", value) and surprise(value) > 3.5
        hexed = re.fullmatch(r"[0-9a-f]{32,}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value)
        if NEAR.search(before.rsplit("\n", 1)[-1]) and (mixed or hexed) and not FINE.search(line) and "pk_test_" not in value:
            note("maybe", "long random value", *m.span())
    for kind, pattern in PRIVATE.items():
        for m in re.finditer(pattern, text):
            digits = re.sub(r"\D", "", m[0])
            if kind == "payment card" and not (13 <= len(digits) <= 19 and luhn(digits)) or kind.startswith("bank") and not iban_ok(m[0]) or kind == "e-mail address" and SAMPLE.search(m[0]):
                continue
            note("private", kind, *m.span())
    return sorted(out, key=lambda f: f["start"])


def redact(text, found):
    for f in sorted(found, key=lambda f: -f["start"]):
        text = text[:f["start"]]+("[REDACTED]" if f["level"] != "private" else f"[{f['kind']}]")+text[f["end"]:]
    return text


def tidy(text):
    """Take terminal leftovers out: colours, box lines, prompts, spaces at line ends, long gaps."""
    text = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)", "", text.replace("\r\n", "\n"))
    text = "\n".join(l.rsplit("\r", 1)[-1] for l in text.split("\n"))  # What a progress bar showed last.
    parts = re.split(r"(^```[\s\S]*?^```[^\n]*$)", text, flags=re.M)
    for i in range(0, len(parts), 2):
        t = re.sub(r"^[ \t]*[\u2500-\u257f]+[ \t]*$\n?", "", parts[i], flags=re.M)
        t = re.sub(r"^[ \t]*[\u2502\u2503\u2551] ?|[ \t]*[\u2502\u2503\u2551][ \t]*$", "", t, flags=re.M)
        t = re.sub(r"^(?:\u276f|\u279c|[\w.-]+@[\w.-]+[^\n$#%]{0,60}[$#%]) (?=\S)", "", t, flags=re.M)
        parts[i] = re.sub(r"\n{4,}", "\n\n\n", re.sub(r"[ \t\u00a0]+$", "", t, flags=re.M))
    return "".join(parts).strip("\n")+"\n"


def as_slack(text):
    out = []
    for kind, body in markup.blocks(text):
        if kind == "heading":
            out.append(f"*{markup.to_plain(body[1])}*")
        elif kind == "code":
            out.append("```\n"+body[1].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")+"\n```")
        elif kind == "list":
            out.append("\n".join("    "*d+("\u2022" if m == "-" else m)+" "+markup.to_slack(t) for d, m, t in body))
        elif kind == "table":
            out.append("\n".join("\u2022 "+" - ".join(markup.to_slack(c) for c in row if c) for row in body[1:]))
        elif kind == "quote":
            out.append("\n".join("> "+markup.to_slack(l) for l in body.split("\n")))
        elif kind == "text":
            out.append(markup.to_slack(body))
    return "\n\n".join(out)+"\n"


def as_plain(text, links=True):
    out = []
    for kind, body in markup.blocks(text):
        if kind == "heading":
            out.append(markup.to_plain(body[1], links))
        elif kind == "code":
            out.append(body[1])
        elif kind == "list":
            out.append("\n".join("  "*d+m+" "+markup.to_plain(t, links) for d, m, t in body))
        elif kind == "table":
            rows = [[markup.to_plain(c, links) for c in r] for r in body]
            wide = [max(len(r[i]) if i < len(r) else 0 for r in rows) for i in range(max(map(len, rows)))]
            out.append("\n".join("  ".join(c.ljust(w) for c, w in zip(r, wide)).rstrip() for r in rows))
        elif kind in ("quote", "text"):
            out.append(markup.to_plain(body, links))
    return "\n\n".join(out)+"\n"


def as_html(text, styled=False):
    """HTML for a page, or with the styles written into each tag, because mail programs drop style sheets."""
    look = {"h": "margin:20px 0 8px;font-family:Arial,sans-serif", "p": "margin:0 0 12px;font:15px/1.5 Arial,sans-serif", "ul": "margin:0 0 12px;padding-left:22px;font:15px/1.5 Arial,sans-serif",
            "pre": "background:#f4f4f4;padding:12px;font:13px/1.4 monospace;white-space:pre-wrap", "td": "border:1px solid #ccc;padding:6px 10px;text-align:left;font:14px/1.4 Arial,sans-serif",
            "table": "border-collapse:collapse;margin:0 0 12px", "blockquote": "margin:0 0 12px;padding-left:12px;border-left:3px solid #ccc;font:15px/1.5 Arial,sans-serif"} if styled else {}

    def tag(name, body, key=None):
        style = look.get(key or name)
        return f"<{name}"+(f' style="{style}"' if style else "")+f">{body}</{name}>"

    def nest(items):
        kind, out, depth = "ol" if items[0][1] != "-" else "ul", [], items[0][0]
        i = 0
        while i < len(items):
            inner = i+1
            while inner < len(items) and items[inner][0] > depth:
                inner += 1
            out.append(f"<li>{markup.to_html(items[i][2])}{nest(items[i+1:inner]) if inner > i+1 else ''}</li>")
            i = inner
        return tag(kind, "".join(out), "ul")

    out = []
    for kind, body in markup.blocks(text):
        if kind == "heading":
            out.append(tag(f"h{body[0]}", markup.to_html(body[1]), "h"))
        elif kind == "code":
            out.append(tag("pre", f"<code>{html.escape(body[1])}</code>"))
        elif kind == "list":
            out.append(nest(body))
        elif kind == "table":
            out.append(tag("table", "".join("<tr>"+"".join(tag("th" if n == 0 else "td", markup.to_html(c), "td") for c in row)+"</tr>" for n, row in enumerate(body))))
        elif kind == "quote":
            out.append(tag("blockquote", markup.to_html(body).replace("\n", "<br>")))
        elif kind == "rule":
            out.append("<hr>")
        else:
            out.append(tag("p", markup.to_html(body).replace("\n", "<br>")))
    return "\n".join(out)+"\n"


def looks_like_terminal(text):
    return bool(re.search(r"\x1b\[|^\s*(?:\$|\u276f|\u279c) \S|^Traceback \(most recent|^\s+at \S+ \(.*:\d+:\d+\)|[\u2500-\u257f]{3}", text, re.M)) and "```" not in text


def prepare(text, place="plain", remove=False, allow=()):
    """The finished text, what was found, and notes. Refuses text with secrets unless they are removed or allowed by name."""
    require(place in PLACES, f"There is no place {place!r}. Choose one of: {', '.join(PLACES)}")
    raw_terminal, text = looks_like_terminal(text), tidy(text)
    found = [f for f in find(text) if f["kind"] not in allow]
    stop = [f for f in found if f["level"] != "private"]
    if stop and not remove:
        raise ValueError("Not prepared. This looks secret: "+"; ".join(f"line {f['line']}: {f['kind']} {f['shown']}" for f in stop[:10])+". Take it out, add --redact, or allow it with --allow \"KIND\"")
    if remove:
        text = redact(text, found)
    notes, links = [], []
    if place == "slack":
        out = f"```\n{text.strip()}\n```\n" if raw_terminal else as_slack(text)
    elif place in ("github", "notion", "markdown"):
        out = f"```\n{text.strip()}\n```\n" if raw_terminal and place != "markdown" else text
        if place == "github" and re.search(r"(?<![\w`])@[A-Za-z0-9-]+", re.sub(r"`[^`]*`", "", out)):
            notes.append("A bare @name sends that person a message on GitHub")
    elif place in ("html", "email-html"):
        out = as_html(f"```\n{text}```\n" if raw_terminal else text, styled=place == "email-html")
    elif place in ("x", "linkedin"):
        links = list(dict.fromkeys(re.findall(r"https?://[^\s<>()]+[^\s<>().,;:!?\"']", text)))
        out = as_plain(text, links=False)
        for link in links:
            out = out.replace(link, "")
        out = re.sub(r"[ \t]{2,}", " ", re.sub(r"[ \t]+$", "", out, flags=re.M)).strip()+"\n"
        if links:
            notes.append("Links were taken out of the text. Put them in the first reply: "+" ".join(links))
    else:
        out = text if raw_terminal else as_plain(text)
    most, comfort = PLACES[place]
    size = len(out.strip())
    if most and size > most:
        notes.append(f"{size} characters. {place} takes {most}, so shorten it by {size-most}")
    elif comfort and size > comfort:
        notes.append(f"{size} characters. Above {comfort} most people stop reading on {place}")
    return dict(place=place, text=out, found=[{k: v for k, v in f.items() if k not in ("start", "end")} for f in found], removed=remove and bool(found), links=links, length=size, notes=notes)
