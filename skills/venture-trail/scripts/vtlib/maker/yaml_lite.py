"""Read the part of YAML that workflow files and note headers use. Not a full YAML reader: anything else is refused, never guessed."""
import re

KEY = re.compile(r"""^("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s#\[\]{}&*!|>'"%@`-][^#]*?|-[^\s#:][^#:]*?)\s*:(?:\s+(.*))?$""")


def comment_off(line):
    """The line without its comment. A # inside quotes stays."""
    quote = None
    for i, c in enumerate(line):
        if quote:
            quote = None if c == quote else quote
        elif c in "\"'" and (i == 0 or line[i-1] in " [{,:-("):
            quote = c
        elif c == "#" and (i == 0 or line[i-1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def split(text):
    """Split a flow list at its own commas."""
    out, depth, quote, start = [], 0, None, 0
    for i, c in enumerate(text):
        if quote:
            quote = None if c == quote else quote
        elif c in "\"'":
            quote = c
        elif c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
        elif c == "," and not depth:
            out.append(text[start:i])
            start = i+1
    return [p.strip() for p in out+[text[start:]] if p.strip()]


def scalar(text):
    text = text.strip()
    if text[:1] == "[" and text[-1:] == "]":
        return [scalar(p) for p in split(text[1:-1])]
    if text[:1] == "{" and text[-1:] == "}":
        pairs = [KEY.match(p) for p in split(text[1:-1])]
        if not all(pairs):
            raise ValueError(f"Cannot read {text[:60]!r}")
        return {scalar(m[1]): scalar(m[2] or "") for m in pairs}
    if text[:1] in "[{":
        raise ValueError("A list or map in brackets that spans lines cannot be read")
    if text[:1] == '"' and text[-1:] == '"' and len(text) > 1:
        return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), text[1:-1])
    if text[:1] == "'" and text[-1:] == "'" and len(text) > 1:
        return text[1:-1].replace("''", "'")
    if text[:1] in "&*!":
        raise ValueError(f"Anchors and tags cannot be read: {text[:40]!r}")
    return {"true": True, "false": False, "null": None, "~": None, "": None}.get(text, int(text) if re.fullmatch(r"-?(?:0|[1-9]\d*)", text) else text)


def read(text):
    """The document as maps, lists and values. Raises ValueError on anything it does not know."""
    lines = [l.rstrip("\r") for l in text.split("\n")]
    for l in lines:
        if re.match(r" *\t", l):
            raise ValueError("Tabs are not allowed for indentation")
    at = [0]

    def peek():
        while at[0] < len(lines):
            line = comment_off(lines[at[0]])
            if line.strip() and line.strip() != "---":
                return len(line)-len(line.lstrip()), line.strip()
            at[0] += 1
        return None

    def block(indent, mark):
        """A | or > text: every line indented deeper than its key."""
        out = []
        while at[0] < len(lines) and (not lines[at[0]].strip() or len(lines[at[0]])-len(lines[at[0]].lstrip()) > indent):
            out.append(lines[at[0]])
            at[0] += 1
        deep = min((len(l)-len(l.lstrip()) for l in out if l.strip()), default=0)
        out = [l[deep:] for l in out]
        while out and not out[-1].strip():
            out.pop()
        return ("\n" if mark[0] == "|" else " ").join(out)+("" if "-" in mark else "\n")

    def value(rest, indent, in_map):
        if rest and re.fullmatch(r"[|>][+-]?\d?", rest):
            return block(indent, rest)
        if rest:
            return scalar(rest)
        then = peek()
        if then and (then[0] > indent or in_map and then[0] == indent and re.match(r"-(\s|$)", then[1])):
            return node(then[0])
        return None

    def node(indent):
        first = peek()[1]
        out = [] if re.match(r"-(\s|$)", first) else {}
        while True:
            here = peek()
            if not here or here[0] < indent:
                return out
            if here[0] > indent:
                raise ValueError(f"Line {at[0]+1} is indented in a way that cannot be read")
            line = here[1]
            if isinstance(out, list):
                if not re.match(r"-(\s|$)", line):
                    return out
                rest = line[1:].strip()
                if rest and KEY.match(rest) and rest[0] not in "[{":
                    lines[at[0]] = " "*(indent+len(line)-len(line[1:].lstrip()))+rest
                    out.append(node(indent+len(line)-len(line[1:].lstrip())))
                else:
                    at[0] += 1
                    out.append(value(rest, indent, False))
            else:
                found = KEY.match(line)
                if not found:
                    raise ValueError(f"Line {at[0]+1} cannot be read: {line[:60]!r}")
                at[0] += 1
                key = scalar(found[1])
                if key in out:
                    raise ValueError(f"{key!r} is written twice")
                out[key] = value((found[2] or "").strip(), indent, True)

    start = peek()
    if not start:
        return {}
    found = node(start[0])
    if peek():
        raise ValueError(f"Line {at[0]+1} cannot be read")
    return found
