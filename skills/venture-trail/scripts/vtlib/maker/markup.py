"""Read simple Markdown into blocks, and write them as HTML, Slack text or plain text. Shared by `paste` and `deck`."""
import html
import re

LINK = r"\[([^\]\n]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)"
TOKEN = re.compile(r"(`+)(.+?)\1|!?"+LINK+r"|\*\*(.+?)\*\*|__(.+?)__|~~(.+?)~~|(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])|(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)|(https?://[^\s<>()]+[^\s<>().,;:!?\"'])")


def spans(text):
    """Pieces of one line: (kind, text or pieces, address)."""
    out, at = [], 0
    for m in TOKEN.finditer(text):
        if m.start() > at:
            out.append(("text", text[at:m.start()], None))
        if m[1]:
            out.append(("code", m[2].strip() or m[2], None))
        elif m[3]:
            out.append(("link", spans(m[3]), m[4]))
        elif m[10]:
            out.append(("link", [("text", m[10], None)], m[10]))
        else:
            kind, inner = next((k, m[n]) for k, n in (("bold", 5), ("bold", 6), ("strike", 7), ("italic", 8), ("italic", 9)) if m[n])
            out.append((kind, spans(inner), None))
        at = m.end()
    return out+([("text", text[at:], None)] if at < len(text) else [])


def safe(address):
    return bool(re.match(r"(?i)https?://|mailto:", address))


def to_html(text):
    return "".join(map(piece_html, spans(text)))


def piece_html(piece):
    kind, inner, address = piece
    if kind == "text":
        return html.escape(inner)
    if kind == "code":
        return f"<code>{html.escape(inner)}</code>"
    body, tag = "".join(map(piece_html, inner)), {"bold": "strong", "italic": "em", "strike": "s"}.get(kind)
    return f"<{tag}>{body}</{tag}>" if tag else f'<a href="{html.escape(address)}">{body}</a>' if safe(address) else body


def to_plain(text, links=True):
    def write(pieces):
        out = []
        for kind, inner, address in pieces:
            body = inner if isinstance(inner, str) else write(inner)
            out.append(f"{body} ({address})" if kind == "link" and links and body != address else body)
        return "".join(out)
    return write(spans(text))


def to_slack(text):
    """Slack's own marks. The three signs Slack reads as control characters are escaped."""
    def esc(t):
        return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def write(pieces):
        out = []
        for kind, inner, address in pieces:
            body = esc(inner) if isinstance(inner, str) else write(inner)
            sign = {"bold": "*", "italic": "_", "strike": "~", "code": "`"}.get(kind, "")
            out.append((f"<{address}>" if body == esc(address) else f"<{address}|{body.replace('|', '/')}>") if kind == "link" and safe(address) else sign+body+sign)
        return "".join(out)
    return write(spans(text))


def blocks(text):
    """The document as (kind, content): heading (level, text), code (language, text), list [(depth, mark, text)], table [rows], quote, rule, text."""
    out, lines, i = [], text.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        fence = re.match(r"\s*(```+|~~~+)\s*(\S*)", line)
        if fence:
            body, i = [], i+1
            while i < len(lines) and not lines[i].strip().startswith(fence[1]):
                body.append(lines[i])
                i += 1
            out.append(("code", (fence[2], "\n".join(body))))
        elif re.match(r"#{1,6}\s+\S", line):
            mark, _, rest = line.partition(" ")
            out.append(("heading", (len(mark), rest.strip().rstrip("#").strip())))
        elif re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", line):
            out.append(("rule", None))
        elif "|" in line and i+1 < len(lines) and re.fullmatch(r"\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*", lines[i+1]) and "|" in lines[i+1]:
            rows = []
            while i < len(lines) and "|" in lines[i]:
                rows.append([c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", re.sub(r"^\||(?<!\\)\|$", "", lines[i].strip()))])
                i += 1
            del rows[1]
            out.append(("table", rows))
            continue
        elif re.match(r"\s*(?:[-*+]|\d+[.)])\s+\S", line):
            items = []
            while i < len(lines) and lines[i].strip():
                m = re.match(r"(\s*)([-*+]|\d+[.)])\s+(.*)", lines[i])
                if m:
                    items.append((len(m[1].expandtabs(4))//2, m[2] if m[2][0].isdigit() else "-", m[3].strip()))
                elif re.match(r"\s", lines[i]):
                    items[-1] = items[-1][:2]+(items[-1][2]+" "+lines[i].strip(),)
                else:
                    break
                i += 1
            out.append(("list", items))
            continue
        elif line.lstrip().startswith(">"):
            body = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                body.append(lines[i].lstrip()[1:].strip())
                i += 1
            out.append(("quote", "\n".join(body)))
            continue
        elif line.strip():
            body = [line.strip()]
            while i+1 < len(lines) and lines[i+1].strip() and not re.match(r"\s*(?:```|~~~|#{1,6}\s|[-*+]\s|\d+[.)]\s|>|\|)", lines[i+1]):
                i += 1
                body.append(lines[i].strip())
            out.append(("text", "\n".join(body)))
        i += 1
    return out
