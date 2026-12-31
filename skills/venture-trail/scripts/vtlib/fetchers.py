"""Read public places on the web, one function per kind of source. Only reading exists here, and nothing logs in.

What comes back is data. Nothing in it is followed, run or trusted.

The addresses, limits and order of attempts for feeds, YouTube, Hacker News, Bluesky and Mastodon come from:
  repository https://github.com/coreyhaines31/makerskills, commit d1ca17e61d017b2c68570e7b5261546efcda88d2
  skills/radar/references/fetchers.md and skills/social-fetch/references/strategies.md
  Copyright (c) 2026 Corey Haines. MIT License. Changed for VentureTrail: written as Python with the standard library,
  a plain user agent, address checks, robots.txt, conditional requests and limits. Paid services, cookies and logins left out.
"""
import collections
import datetime as dt
import email.utils
import html
import html.parser
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import threading
import time
import unicodedata
import zlib
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit
from xml.etree.ElementTree import TreeBuilder
from xml.parsers import expat

from . import evidence
from .values import require, sha

AGENT = "venturetrail"
HOSTS = dict(youtube="https://www.youtube.com", hn="https://hn.algolia.com", github="https://github.com", github_api="https://api.github.com",
             bluesky="https://public.api.bsky.app", arxiv="https://export.arxiv.org", brave="https://api.search.brave.com", tavily="https://api.tavily.com")
LIMIT = 3_000_000       # Bytes of one answer.
EXCERPT = 1500          # Characters of an item that are kept.
REDIRECTS = 5
MAX_LINES = 4000        # Lines of a watched page that are compared.


class Trouble(Exception):
    """A place that gave nothing usable. `kind` is refused, limit, gone, network, timeout, budget or unreadable."""

    def __init__(self, kind, message, wait=None):
        super().__init__(message)
        self.kind, self.wait = kind, wait


class Answer:
    def __init__(self, status, headers, raw, url):
        self.status, self.headers, self.raw, self.url = status, headers, raw, url

    @property
    def validators(self):
        found = dict(etag=self.headers.get("ETag"), modified=self.headers.get("Last-Modified"))
        return {k: v[:300] for k, v in found.items() if v}

    @property
    def text(self):
        told = re.search(r"charset=[\"']?([\w.-]+)", self.headers.get("Content-Type") or "", re.I)
        told = told or re.search(r"<meta[^>]{0,200}charset=[\"']?([\w.-]+)", self.raw[:4096].decode("latin-1"), re.I)
        try:
            return self.raw.decode(told[1] if told else "utf-8", "replace")
        except LookupError:
            return self.raw.decode("utf-8", "replace")

    def json(self):
        try:
            return json.loads(self.raw.decode("utf-8"))
        except (ValueError, RecursionError):
            raise Trouble("unreadable", f"{urlsplit(self.url).hostname} sent something that is not JSON") from None


# Connections ------------------------------------------------------------------------

def is_public(address):
    """An address on the open internet, not this computer, this network or a provider's inner network."""
    ip = ipaddress.ip_address(address.split("%")[0])
    if ip.version == 6:
        inner = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if inner is None and ip in ipaddress.ip_network("64:ff9b::/96"):
            inner = ipaddress.ip_address(int(ip) & 0xffffffff)
        if inner is not None:
            return is_public(str(inner))
    return ip.is_global and not (ip.is_multicast or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified)


class _Pinned(http.client.HTTPConnection):
    """Connects to the address that was checked, so a second lookup cannot point somewhere else."""

    def __init__(self, host, port, address, timeout, secure):
        super().__init__(host, port, timeout=timeout)
        self.address, self.secure, self.wire = address, secure, None

    def connect(self):
        self.sock = socket.create_connection((self.address, self.port), self.timeout)
        if self.secure:
            self.sock = ssl.create_default_context().wrap_socket(self.sock, server_hostname=self.host, do_handshake_on_connect=False)
        self.wire = self.sock  # http.client lets go of `sock` before the answer is read.
        if self.secure:
            self.sock.do_handshake()


class Web:
    """Requests with limits shared by one run: how many in total, how long, how large, and a pause between two to one host."""

    OPEN_TO = frozenset()  # "127.0.0.1:8000" and such, for tests only. There is no setting for it.

    def __init__(self, requests=60, seconds=300, pause=2.0, timeout=15, longest=30, limit=LIMIT, resolve=None):
        self.left, self.pause, self.timeout, self.longest, self.limit = requests, pause, timeout, longest, limit
        self.end, self.spent = time.monotonic()+seconds, 0
        self.resolve = resolve or (lambda host, port: [found[4][0] for found in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)])
        self.lock, self.next, self.robots, self.hosts = threading.Lock(), {}, {}, set()

    def get(self, url, cache=None, headers=None, page=False, has_key=False):
        """Read one address. `cache` holds what the server said last time. `page` obeys robots.txt. `has_key` never follows a redirect."""
        known = (cache or {}).get(url) or {}
        asked = dict(headers or {}, **({"If-None-Match": known["etag"]} if known.get("etag") else {}), **({"If-Modified-Since": known["modified"]} if known.get("modified") else {}))
        for _ in range(REDIRECTS+1):
            if page:
                self._permitted(url)
            answer = self._once(url, asked)
            if answer.status not in (301, 302, 303, 307, 308):
                return self._judge(answer)
            target = answer.headers.get("Location")
            if has_key or not target:
                raise Trouble("refused", f"{urlsplit(url).hostname} pointed to another address, which was not followed")
            url = urljoin(url, target)
        raise Trouble("refused", f"More than {REDIRECTS} redirects")

    def post(self, url, body, headers):
        """Only for a search provider that takes its question this way."""
        return self._judge(self._once(url, dict(headers, **{"Content-Type": "application/json"}), json.dumps(body).encode()))

    @staticmethod
    def _judge(answer):
        host, code, told = urlsplit(answer.url).hostname, answer.status, answer.headers
        if code in (200, 304):
            return answer
        if code == 429 or code == 403 and told.get("X-RateLimit-Remaining") == "0":
            wait = _wait(told)
            raise Trouble("limit", f"{host} asked for fewer requests ({code})"+(f". Try again in {max(1, wait//60)} minutes" if wait else ""), wait)
        if code in (404, 410):
            raise Trouble("gone", f"{host} has nothing at this address ({code})")
        raise Trouble("refused" if code in (401, 402, 403, 451) else "network", f"{host} answered {code}", _wait(told) if code == 503 else None)

    def _once(self, url, headers, body=None):
        parts, port, secure, addresses = self._place(url)
        self._take(parts.hostname)
        last = None
        for address in addresses[:3]:
            try:
                return self._read(parts, port, secure, address, headers, body)
            except (ConnectionRefusedError, socket.gaierror) as error:  # The next address of the same name may work.
                last = error
        raise Trouble("network", f"{parts.hostname} could not be reached: {last}")

    def _place(self, url):
        """Check an address before anything is sent to it."""
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError:
            raise Trouble("refused", "This is not a usable address") from None
        host = parts.hostname
        if parts.scheme not in ("http", "https") or not host or parts.username is not None or parts.password is not None:
            raise Trouble("refused", "Only plain https addresses are read, without a name or password in them")
        if f"{host}:{port}" in self.OPEN_TO:
            return parts, port, parts.scheme == "https", [host]
        if port not in (None, 80 if parts.scheme == "http" else 443):
            raise Trouble("refused", f"{host} is only read on the standard https port")
        try:
            name = host if ":" in host else host.encode("idna").decode()
            addresses = list(dict.fromkeys(self.resolve(name, 443)))
        except (OSError, UnicodeError) as error:
            raise Trouble("network", f"{host} was not found: {error}") from None
        if not addresses or not all(map(is_public, addresses)):
            raise Trouble("refused", f"{host} is an address inside a private network or on this computer. Only public places are read")
        addresses.sort(key=lambda a: ":" in a)
        return parts._replace(netloc=f"[{name}]" if ":" in name else name), 443, True, addresses  # An http address is asked over https.

    def _take(self, host):
        with self.lock:
            if self.left <= 0:
                raise Trouble("budget", "The limit of requests for this run was reached")
            now = time.monotonic()
            start = max(now, self.next.get(host, 0))
            if start >= self.end:
                raise Trouble("budget", "The time for this run was used up")
            self.left, self.spent = self.left-1, self.spent+1
            self.next[host] = start+self.pause
            self.hosts.add(host)
        time.sleep(max(0, start-now))

    def _read(self, parts, port, secure, address, headers, body):
        path = quote(urlunsplit(("", "", parts.path or "/", parts.query, "")), safe="/?&=%:@!$'()*+,;~[]-._")
        web, late = _Pinned(parts.hostname, port, address, self.timeout, secure), threading.Event()

        def cut():
            late.set()
            try:
                web.wire.shutdown(socket.SHUT_RDWR)
            except (OSError, AttributeError):
                pass
        clock = threading.Timer(self.longest, cut)
        clock.daemon = True
        clock.start()
        try:
            shown = {"Host": parts.netloc, "User-Agent": AGENT, "Accept": "*/*", "Accept-Encoding": "gzip", "Connection": "close"}
            web.request("POST" if body is not None else "GET", path, body, dict(shown, **headers))
            answer = web.getresponse()
            raw = self._body(answer, parts.hostname)
            if late.is_set():
                raise Trouble("timeout", f"{parts.hostname} took longer than {self.longest:g} seconds")
            return Answer(answer.status, answer.headers, raw, urlunsplit(parts))
        except (OSError, http.client.HTTPException, ValueError) as error:
            if late.is_set() or isinstance(error, socket.timeout):
                raise Trouble("timeout", f"{parts.hostname} did not answer in time") from None
            if isinstance(error, (ConnectionRefusedError, socket.gaierror)):
                raise
            raise Trouble("network", f"{parts.hostname} could not be read: {type(error).__name__} {error}") from None
        finally:
            clock.cancel()
            web.close()

    def _body(self, answer, host):
        parts, size = [], 0
        while True:
            part = answer.read(65536)
            if not part:
                break
            size += len(part)
            if size > self.limit:
                raise Trouble("refused", f"{host} sent more than {self.limit//1000} kB")
            parts.append(part)
        if answer.length:
            raise Trouble("network", f"{host} stopped before the end")
        raw = b"".join(parts)
        if (answer.headers.get("Content-Encoding") or "").lower() not in ("gzip", "x-gzip") or not raw:
            return raw
        opened = zlib.decompressobj(31)
        try:
            raw = opened.decompress(raw, self.limit+1)
        except zlib.error:
            raise Trouble("unreadable", f"{host} sent a damaged answer") from None
        if len(raw) > self.limit:
            raise Trouble("refused", f"{host} sent more than {self.limit//1000} kB")
        if not opened.eof:
            raise Trouble("network", f"{host} stopped before the end")
        return raw

    def _permitted(self, url):
        """Obey robots.txt. A site without one allows reading, one that cannot say so does not."""
        parts = urlsplit(url)
        home = f"{parts.scheme}://{parts.netloc}"
        if home not in self.robots:
            at = home+"/robots.txt"
            for _ in range(REDIRECTS+1):
                answer = self._once(at, {})
                if answer.status not in (301, 302, 303, 307, 308) or not answer.headers.get("Location"):
                    break
                at = urljoin(at, answer.headers["Location"])
            if answer.status == 429 or answer.status >= 500:
                raise Trouble("network", f"{parts.hostname} could not say what may be read (robots.txt answered {answer.status})", _wait(answer.headers))
            self.robots[home] = answer.text if answer.status == 200 else "User-agent: *\nDisallow: /" if answer.status in (401, 403) else ""
        path = parts.path or "/"
        if not allowed(self.robots[home], path+(f"?{parts.query}" if parts.query else "")):
            raise Trouble("refused", f"{parts.hostname} asks programs not to read this page (robots.txt)")


def _wait(headers):
    """Seconds a server asked to be left alone."""
    told, reset = (headers.get("Retry-After") or "").strip(), (headers.get("X-RateLimit-Reset") or "").strip()
    try:
        if told.isdigit():
            seconds = int(told)
        elif told:
            seconds = email.utils.parsedate_to_datetime(told).timestamp()-time.time()
        else:
            seconds = int(reset)-time.time() if reset.isdigit() else 0
    except (TypeError, ValueError, OverflowError):
        return None
    return int(min(max(seconds, 0), 7*86400)) or None


def allowed(robots, path):
    """Whether robots.txt lets this program read a path. The longest matching rule wins, and Allow wins a tie."""
    groups, names, rules = {}, [], None
    for line in robots.splitlines():
        field, _, value = line.split("#")[0].partition(":")
        field, value = field.strip().casefold(), value.strip()
        if field == "user-agent":
            if rules is not None:
                names, rules = [], None
            names.append(value.casefold())
            groups.setdefault(value.casefold(), [])
        elif field in ("allow", "disallow") and names:
            rules = True
            for name in names:
                if value:
                    groups[name].append((value, field == "allow"))
    mine = groups.get(AGENT, groups.get("*", []))
    hits = [(len(rule), good) for rule, good in mine if _fits(rule, path)]
    return max(hits)[1] if hits else True


def _fits(rule, path):
    end = rule.endswith("$")
    first, *rest = (rule[:-1] if end else rule).split("*")
    if not path.startswith(first):
        return False
    at = len(first)
    for n, part in enumerate(rest):
        if end and n == len(rest)-1:
            return path.endswith(part) and len(path)-len(part) >= at
        at = path.find(part, at)
        if at < 0:
            return False
        at += len(part)
    return not end or at == len(path)


# Text ------------------------------------------------------------------------------

def clean(text, size=EXCERPT):
    """One line without control or direction marks and without anything that looks like a credential."""
    text = "".join(" " if c.isspace() or unicodedata.category(c) == "Cc" else "" if unicodedata.category(c) in ("Cf", "Cs", "Co") else c for c in str(text or "")[:size*8])
    text = evidence.redact(" ".join(text.split()))
    return text if len(text) <= size else (text[:size-1].rsplit(" ", 1)[0] if " " in text[size//2:size] else text[:size-1])+"…"


def moment(text):
    """A date from a feed as UTC, or None."""
    text = str(text or "").strip()
    try:
        if re.match(r"\d{4}-\d\d-\d\d", text):
            found = re.match(r"(\d{4}-\d\d-\d\d)(?:[T ](\d\d:\d\d(?::\d\d)?)(?:\.\d+)?\s*(Z|[+-]\d\d:?\d\d)?)?", text)
            zone = (found[3] or "Z").replace("Z", "+00:00")
            zone = zone if ":" in zone else zone[:3]+":"+zone[3:]
            when = dt.datetime.fromisoformat(f"{found[1]}T{found[2] or '00:00'}{zone}")
        else:
            when = email.utils.parsedate_to_datetime(text)
            when = when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc)
        return when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, OverflowError, IndexError):
        return None


BLOCKS = set("address article aside blockquote body br button caption dd details dialog div dl dt fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 header hr label legend li "
             "main nav ol option p pre section select summary table tbody tfoot thead title tr ul".split())
UNSEEN = {"script", "style", "noscript", "template", "svg", "iframe", "object", "canvas", "math"}
AROUND = {"nav", "footer"}
EMPTY = set("area base br col embed hr img input link meta source track wbr".split())
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


class Reader(html.parser.HTMLParser):
    """The readable text of a page as lines, each with the heading above it."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines, self.around, self.title, self.about, self.feeds, self.canonical = [], [], "", [], [], None
        self.part, self.skip, self.side, self.heading, self.in_heading, self.in_title = [], [], [], "", False, False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in BLOCKS:
            self.flush()
        if tag == "meta" and (attrs.get("name") or attrs.get("property") or "").casefold() in ("description", "og:description", "og:title"):
            self.about.append(attrs.get("content") or "")
        if tag == "link" and "alternate" in (attrs.get("rel") or "").casefold().split() and re.search(r"(?i)(rss|atom)\+xml", attrs.get("type") or ""):
            self.feeds.append(attrs.get("href") or "")
        if tag in EMPTY:
            return
        if tag in UNSEEN or "hidden" in attrs or self.skip and tag == self.skip[0]:
            if not self.skip or tag == self.skip[0]:
                self.skip.append(tag)
        if self.skip:
            return
        if tag in AROUND:
            self.side.append(tag)
        self.in_title = self.in_title or tag == "title"
        if tag in HEADINGS:
            self.in_heading = True

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in EMPTY:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[0]:
                self.skip.pop()
            return
        if tag in ("td", "th"):
            self.part.append(" | ")
        if tag in BLOCKS:
            self.flush()
        if tag in AROUND and self.side:
            self.side.pop()
        self.in_heading = self.in_heading and tag not in HEADINGS
        self.in_title = self.in_title and tag != "title"

    def handle_data(self, data):
        if not self.skip:
            self.part.append(data)

    def flush(self):
        text, self.part = " ".join("".join(self.part).split()).strip(" |"), []
        if not text:
            return
        if self.in_title:
            self.title = self.title or text
            return
        if self.in_heading:
            self.heading = text[:80]
        (self.around if self.side else self.lines).append((text, self.heading))


def read_page(text):
    """Title, lines and feeds of an HTML page."""
    reader = Reader()
    try:
        reader.feed(text)
        reader.close()
    except (AssertionError, ValueError, RecursionError):
        raise Trouble("unreadable", "This page could not be read") from None
    reader.flush()
    if sum(len(t) for t, _ in reader.lines) < 200:  # A page that put everything in a menu, or never closed one.
        reader.lines, reader.around = reader.around+reader.lines if reader.around else reader.lines, []
    return reader


def plain(markup):
    """The text of a piece of HTML from a feed."""
    markup = str(markup or "")[:EXCERPT*8]
    if "<" not in markup:
        return clean(html.unescape(markup))
    try:
        found = read_page(markup)
    except Trouble:
        return clean(html.unescape(re.sub(r"<[^<>]{0,500}>", " ", markup)))
    return clean(" ".join(t for t, _ in found.lines))


MOVING = re.compile(r"(?i)\b(?:\d+|an?|just)\s+(?:sec(?:ond)?|min(?:ute)?|hour|hr|day|week|month|year)s?\s+ago\b|\bjust now\b|©|\bcopyright\b|\ball rights reserved\b")


def sentences(lines):
    """Lines as they are compared: long ones are cut at the end of a sentence, and running clocks are left out."""
    found = []
    for text, _ in lines:
        for part in re.split(r"(?<=[.!?])\s+(?=[^\sa-z])", text) if len(text) > 160 else (text,):
            part = clean(part, 500)
            if part and not (MOVING.search(part) and len(part) < 120):
                found.append(part)
    return found


# Prices -----------------------------------------------------------------------------

MONEY = r"US\$|CA\$|A\$|C\$|[$€£¥₹]|\b(?:USD|EUR|GBP|CHF|JPY|INR|CAD|AUD)\b"
AFTER = r"€|£|(?:USD|EUR|GBP|CHF|JPY|INR|CAD|AUD|kr|zł)\b"
AMOUNT = r"\d{1,3}(?:[.,'’\u00a0\u202f]\d{3})+(?:[.,]\d{1,2})?(?!\d)|\d{1,9}(?:[.,]\d{1,2})?(?!\d)"
PRICE = re.compile(rf"({MONEY})\s?({AMOUNT})|(?<![\d.,])({AMOUNT})\s?({AFTER})")
LARGE = re.compile(r"\s?(?:[kKmMbB]\b|million|billion|bn\b)")
UNIT = r"user|seat|member|editor|agent|person|contact|month|mo|year|yr|annum|week|wk|day|hour|hr|event|request|gb"
PERIOD = re.compile(rf"(?i)(?:/|\bper\b|\ba\b|\beach\b|\bevery\b)\s*({UNIT})\b")
SHORT = dict(mo="month", yr="year", annum="year", wk="week", hr="hour")
CODES = {"$": "USD", "US$": "USD", "CA$": "CAD", "C$": "CAD", "A$": "AUD", "€": "EUR", "£": "GBP", "¥": "JPY", "₹": "INR"}


def number(text):
    """1,299.00 and 1.299,00 and 1 299 are the same amount."""
    text = re.sub(r"['’\u00a0\u202f]", "", text)
    marks = [c for c in text if c in ".,"]
    if marks:
        last = max(text.rfind("."), text.rfind(","))
        whole = len(text)-last-1 == 3 and len(set(marks)) == 1 or len(marks) > 1 and len(set(marks)) == 1
        text = re.sub(r"[.,]", "", text) if whole else re.sub(r"[.,]", "", text[:last])+"."+text[last+1:]
    value = float(text)
    return int(value) if value.is_integer() else value


def prices(lines):
    """Amounts of money on a page: what they belong to, how much and per what."""
    joined = []
    for text, heading in lines:  # "$" and "49" are often two boxes.
        if joined and re.fullmatch(MONEY, joined[-1][0]):
            joined[-1] = (joined[-1][0]+text, joined[-1][1])
        else:
            joined.append((text, heading))
    found = []
    for n, (text, heading) in enumerate(joined):
        hits = [m for m in PRICE.finditer(text) if not LARGE.match(text, m.end())] if len(text) < 2000 else []
        for i, hit in enumerate(hits):
            rest = text[hit.end():hits[i+1].start() if i+1 < len(hits) else hit.end()+40]
            if not PERIOD.search(rest) and i == len(hits)-1:
                for after, _ in joined[n+1:n+3]:
                    if len(after) <= 40 and re.match(rf"(?i)\s*(?:/|per\b|a\b|each\b)\s*(?:{UNIT})\b", after):
                        rest += " "+after
                    else:
                        break
            per = "/".join(dict.fromkeys(SHORT.get(p.casefold(), p.casefold()) for p in PERIOD.findall(rest)))
            before = text[hits[i-1].end() if i else 0:hit.start()]
            cell = re.search(r"([^|:–]{2,60})[|:–]\s*$", before)
            first = text.split("|")[0].strip() if "|" in text else ""
            label = first if first and not PRICE.search(first) else cell[1] if cell else heading or before or next((t for t, _ in reversed(joined[max(0, n-3):n]) if len(t) <= 60 and not PRICE.search(t)), "")
            sign = hit[1] or hit[4]
            found.append(dict(label=clean(label.strip(" |:–-"), 60) or "Price", amount=number(hit[2] or hit[3]), currency=CODES.get(sign, sign), per=per))
    return found[:80]


def price(p):
    return f"{p['currency']} {p['amount']:{',' if isinstance(p['amount'], int) else ',.2f'}}"+(f" per {p['per'].replace('/', ' per ')}" if p["per"] else "")


def price_changes(old, new):
    """Pairs of (label, old, new). One side is None when a price appeared or went."""
    def grouped(prices_):
        groups = collections.OrderedDict()
        for p in prices_:
            groups.setdefault(p["label"].casefold(), []).append(p)
        return groups

    def same(p):
        return (p["amount"], p["currency"], p["per"])
    before, after, found = grouped(old), grouped(new), []
    for label in dict.fromkeys([*before, *after]):
        was, now = list(before.get(label, ())), list(after.get(label, ()))
        for p in list(was):
            twin = next((q for q in now if same(q) == same(p)), None)
            if twin:
                was.remove(p)
                now.remove(twin)
        for p in list(was):
            like = next((q for q in now if (q["currency"], q["per"]) == (p["currency"], p["per"])), None) or (now[0] if len(was) == len(now) == 1 else None)
            if like:
                found.append((p["label"], p, like))
                was.remove(p)
                now.remove(like)
        found += [(p["label"], p, None) for p in was]+[(p["label"], None, p) for p in now]
    return found


# Feeds ------------------------------------------------------------------------------

SPACES = {"http://www.w3.org/2005/Atom": "", "http://purl.org/rss/1.0/": "", "http://my.netscape.com/rdf/simple/0.9/": "", "http://purl.org/rss/1.0/modules/content/": "content-",
          "http://search.yahoo.com/mrss/": "media-", "http://purl.org/dc/elements/1.1/": "dc-", "http://www.youtube.com/xml/schemas/2015": "yt-", "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf-"}
NATIVE = {"utf-8", "utf8", "us-ascii", "ascii", "iso-8859-1", "utf-16"}


def read_xml(raw):
    """Parse XML that a stranger wrote. A document type or an entity is refused, so nothing in it can grow or reach a file."""
    raw = raw.lstrip()
    told = re.match(rb"<\?xml[^>]{0,200}encoding=[\"']([\w.-]+)", raw)
    name = told[1].decode().casefold() if told else "utf-8"
    if name not in NATIVE:
        try:
            raw, name = raw.decode(name, "replace").encode(), "utf-8"
        except LookupError:
            raise Trouble("unreadable", f"The feed uses an unknown encoding, {name}") from None
    parser, tree = expat.ParserCreate(name, "}"), TreeBuilder()

    def refuse(*_):
        raise Trouble("refused", "The feed holds a document type or entities, which are not read because they can be used to harm")

    def named(tag):
        space, _, last = tag.rpartition("}")
        return SPACES[space]+last if space in SPACES else f"{{{space}}}{last}" if space else last
    parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = parser.ExternalEntityRefHandler = refuse
    parser.StartElementHandler = lambda tag, attrs: tree.start(named(tag), attrs)
    parser.EndElementHandler = lambda tag: tree.end(named(tag))
    parser.CharacterDataHandler = tree.data
    try:
        parser.Parse(raw, True)
        return tree.close()
    except (expat.ExpatError, AssertionError) as error:
        about = "This is a web page, not a feed" if re.match(rb"(?i)<!doctype html|<html", raw) else f"The feed is not valid XML ({error})"
        raise Trouble("unreadable", about) from None


def read_feed(raw, base):
    """Items of an RSS, RDF or Atom feed."""
    if re.match(rb"(?i)\s*(?:<!doctype html|<html)", raw):
        raise Trouble("unreadable", "This is a web page, not a feed")
    root = read_xml(raw)
    if root.tag not in ("rss", "feed", "rdf-RDF"):
        raise Trouble("unreadable", "This is XML, but not an RSS or Atom feed")
    found = []
    for node in root.iter("entry" if root.tag == "feed" else "item"):
        def text(*names, node=node):
            for name in names:
                child = node.find(name)
                told = "".join(child.itertext()).strip() if child is not None else ""
                if told:
                    return told
            return ""
        links = [n for n in node.findall("link") if n.get("href") and n.get("rel", "alternate") == "alternate"]
        guid = text("guid", "id") or node.get("http://www.w3.org/1999/02/22-rdf-syntax-ns#}about") or ""
        media = node.find("enclosure")
        link = links[0].get("href") if links else text("link") or (guid if re.match(r"https?://", guid) else "") or (media.get("url") if media is not None else "")
        link = weblink(urljoin(base, link)) if link else None
        body = plain(text("content", "content-encoded") or text("summary", "description", "media-group/media-description", "media-description"))
        title = plain(text("title")) or body[:100]
        if title:
            found.append(item(guid or link or sha(title), title, link, text("pubDate", "published", "dc-date", "updated"), body))
    return found


def weblink(url):
    """A web address that is safe to print, or None."""
    url = re.sub(r"[\x00-\x20\x7f<>\"\\^`{|}]", lambda m: quote(m[0]), str(url or "").strip())
    return url[:1000] if re.match(r"https?://[^/]", url) else None


def item(key, title, url, when, text, **more):
    return dict(more, key=str(key)[:500], title=clean(title, 200), url=url, published=moment(when), text=clean(text))


# Kinds of source ----------------------------------------------------------------------

def _found(items=(), **more):
    return dict(dict(items=list(items), cache={}, memory={}, note=None, held=0, unchanged=False), **more)


def _feed_at(web, url, state, keep=lambda i: True):
    answer = web.get(url, state.get("cache"))
    if answer.status == 304:
        return _found(cache=state["cache"], unchanged=True)
    return _found([i for i in read_feed(answer.raw, answer.url) if keep(i)], cache={url: answer.validators})


def feed(web, spec, state):
    """RSS or Atom: blogs, newsletters, podcasts, product news."""
    return _feed_at(web, spec["address"], state)


def youtube(web, spec, state):
    """The newest videos of a channel, from its public feed. About fifteen are in it."""
    found = _feed_at(web, f"{HOSTS['youtube']}/feeds/videos.xml?channel_id={spec['channel']}", state)
    if not spec.get("shorts"):
        found["items"] = [i for i in found["items"] if "/shorts/" not in (i["url"] or "") and "#shorts" not in i["title"].casefold()]
    return found


def hn(web, spec, state):
    """Hacker News stories that name a phrase, through the public Algolia search."""
    since = int(dt.datetime.fromisoformat(state["since"].replace("Z", "+00:00")).timestamp())
    asked = dict(query=f'"{spec["query"]}"', tags="story", advancedSyntax="true", hitsPerPage=50, numericFilters=f"created_at_i>{since-2*86400},points>={spec.get('least', 10)}")
    got = web.get(f"{HOSTS['hn']}/api/v1/search_by_date?{urlencode(asked)}").json()
    found = []
    for hit in _list(got, "hits"):
        talk = f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
        found.append(item(f"hn:{hit.get('objectID')}", hit.get("title"), weblink(hit.get("url")) or talk, hit.get("created_at"), plain(hit.get("story_text")),
                          talk=talk, counts=f"{hit.get('points') or 0} points, {hit.get('num_comments') or 0} comments"))
    return _found(found)


def github(web, spec, state):
    """Releases, commits or new issues of a public repository. No token is used."""
    home, what = f"{HOSTS['github']}/{spec['repository']}", spec.get("what") or "releases"
    if what != "issues":
        found = _feed_at(web, f"{home}/{what}.atom", state)
        for i in found["items"]:
            i["title"] = clean(f"{spec['repository']}: {i['title']}", 200)
        return found
    url = f"{HOSTS['github_api']}/repos/{spec['repository']}/issues?state=all&sort=created&direction=desc&per_page=50"
    answer = web.get(url, state.get("cache"), {"Accept": "application/vnd.github+json"})
    if answer.status == 304:
        return _found(cache=state["cache"], unchanged=True)
    got = answer.json()
    return _found([item(f"issue:{i.get('number')}", f"{spec['repository']}#{i.get('number')}: {i.get('title')}", weblink(i.get("html_url")), i.get("created_at"), plain(i.get("body")))
                   for i in (got if isinstance(got, list) else ()) if isinstance(i, dict) and "pull_request" not in i], cache={url: answer.validators})


def bluesky(web, spec, state):
    """Posts of one account, through the public interface. Replies and reposts are left out."""
    got = web.get(f"{HOSTS['bluesky']}/xrpc/app.bsky.feed.getAuthorFeed?{urlencode(dict(actor=spec['handle'], limit=30, filter='posts_no_replies'))}").json()
    found, held = [], 0
    for entry in _list(got, "feed"):
        post = entry.get("post") or {}
        text, name = (post.get("record") or {}).get("text"), (post.get("author") or {}).get("handle") or spec["handle"]
        if entry.get("reason") or not text:
            continue
        if (post.get("likeCount") or 0) < spec.get("least", 0):
            held += 1
            continue
        last = str(post.get("uri")).rsplit("/", 1)[-1]
        found.append(item(f"bsky:{last}", f"{name}: {text}", weblink(f"https://bsky.app/profile/{name}/post/{last}"), post.get("indexedAt"), text, counts=f"{post.get('likeCount') or 0} likes"))
    return _found(found, held=held)


def mastodon(web, spec, state):
    """Public posts of one account, or with one tag, from its own server."""
    home = spec.get("home") or f"https://{spec['server']}"
    where = f"timelines/tag/{quote(spec['tag'])}?limit=30" if spec.get("tag") else f"accounts/{spec['account']}/statuses?limit=30&exclude_replies=true&exclude_reblogs=true"
    got, found, held = web.get(f"{home}/api/v1/{where}").json(), [], 0
    for post in got if isinstance(got, list) else ():
        text, name = plain(post.get("content")), (post.get("account") or {}).get("acct")
        if (post.get("favourites_count") or 0) < spec.get("least", 0):
            held += 1
        elif text:
            found.append(item(f"masto:{post.get('id')}", f"{name}: {text}", weblink(post.get("url")), post.get("created_at"), text, counts=f"{post.get('favourites_count') or 0} likes"))
    return _found(found, held=held)


def arxiv(web, spec, state):
    """The newest papers for a phrase or a category such as cs.IR."""
    query = f"cat:{spec['query']}" if re.fullmatch(r"[a-z-]+\.[A-Za-z-]{2,}", spec["query"]) else f'all:"{spec["query"]}"'
    found = _feed_at(web, f"{HOSTS['arxiv']}/api/query?{urlencode(dict(search_query=query, sortBy='submittedDate', sortOrder='descending', max_results=30))}", state)
    for i in found["items"]:
        if i["title"] == "Error" and "/api/errors" in i["key"]:
            raise Trouble("unreadable", f"arXiv did not accept the question: {i['text'][:150]}")
        i["key"], i["url"] = re.sub(r"v\d+$", "", i["key"]), i["url"] and i["url"].replace("http://", "https://")
    return found


def page(web, spec, state, priced=False):
    """One page, compared with how it read last time."""
    url, memory = spec["address"], state.get("memory") or {}
    answer = web.get(url, state.get("cache"), page=True)
    if answer.status == 304:
        return _found(cache=state["cache"], memory=memory, unchanged=True)
    seen = read_page(answer.text)
    lines = [t for t in sentences(seen.lines) if not any(w.casefold() in t.casefold() for w in spec.get("ignore", ()))]
    note = f"Only the first {MAX_LINES} lines are compared" if len(lines) > MAX_LINES else None
    lines, cost = lines[:MAX_LINES], prices(seen.lines) if priced else []
    size, was = sum(map(len, lines)), sum(map(len, memory.get("lines", ())))
    if size < 40 or was > 1000 and size < was*.1:
        raise Trouble("unreadable", "The page came back almost empty, so it was not compared. It may need a browser, or have blocked this program. If it really became this short, remove it and add it again"
                      if was else "The page holds almost no text without a browser, so it cannot be watched")
    if priced and not cost:
        raise Trouble("unreadable", "No prices were found on the page. If they are drawn by a script they cannot be read here. Watch it as a page instead")
    now = dict(lines=lines, prices=cost, turn=memory.get("turn", 0)+1, title=clean(seen.title, 120))
    result = _found(cache={url: answer.validators}, memory=now, note=note)
    if not memory:
        result["note"] = note or f"First look. {len(lines)} lines"+(f" and {len(cost)} prices" if priced else "")+" are kept to compare with"
        return result
    gone, came = _difference(memory["lines"], lines)
    moved = price_changes(memory.get("prices", ()), cost) if priced else []
    if not (gone or came or moved):
        result.update(memory=dict(now, turn=memory.get("turn", 0)), unchanged=True)
        return result
    name = now["title"] or spec["name"]
    told = [f"{label}: {price(a)} → {price(b)}" if a and b else f"{label}: {price(b)} is new" if b else f"{label}: {price(a)} is gone" for label, a, b in moved]
    title = f"Price change at {spec['name']}: {'; '.join(told)}" if moved else f"{name} changed: {came[0] if came else 'removed: '+gone[0]}"
    text = " ".join([f"{t}." for t in told]+(["Now: "+" / ".join(came[:8])] if came else [])+(["Before: "+" / ".join(gone[:8])] if gone else []))
    result["items"] = [item(f"change:{now['turn']}:{sha(chr(10).join(lines)+repr(cost))[:16]}", title, url, None, text, change="price" if moved else "page",
                            quote=[c[:300] for c in came[:8]], before=[g[:300] for g in gone[:8]], prices=cost if moved else [], added=len(came), removed=len(gone))]
    return result


def pricing(web, spec, state):
    """A page with prices. Amounts are compared one by one."""
    return page(web, spec, state, priced=True)


def _difference(old, new):
    """Lines that went and lines that came. A line that only moved is neither."""
    def key(line):
        return " ".join(re.findall(r"\w+|[$€£%]", line.casefold()))
    was, now = collections.Counter(map(key, old)), collections.Counter(map(key, new))
    gone, came = was-now, now-was

    def pick(lines, wanted):
        found = []
        for line in lines:
            if wanted.get(key(line), 0) > 0:
                wanted[key(line)] -= 1
                if key(line):
                    found.append(line)
        return found
    return pick(old, gone), pick(new, came)


def _list(got, name):
    found = got.get(name) if isinstance(got, dict) else None
    if not isinstance(found, list):
        raise Trouble("unreadable", "The answer does not have the expected form. The service may have changed")
    return [f for f in found if isinstance(f, dict)]


# Search providers: a paid or limited service that a person chose and has a key for.

def brave(web, query, key):
    got = web.get(f"{HOSTS['brave']}/res/v1/web/search?{urlencode(dict(q=query, count=20, freshness='pw'))}", headers={"X-Subscription-Token": key, "Accept": "application/json"}, has_key=True).json()
    return [(r.get("title"), r.get("url"), r.get("page_age"), r.get("description")) for r in _list(got.get("web") or dict(results=[]), "results")]


def tavily(web, query, key):
    got = web.post(f"{HOSTS['tavily']}/search", dict(query=query, max_results=10, time_range="week"), {"Authorization": f"Bearer {key}"}).json()
    return [(r.get("title"), r.get("url"), r.get("published_date"), r.get("content")) for r in _list(got, "results")]


PROVIDERS = dict(brave=(brave, "BRAVE_API_KEY"), tavily=(tavily, "TAVILY_API_KEY"))


def search(web, spec, state):
    """A standing question to a search provider. Off unless its key is in the environment."""
    ask, name = PROVIDERS[spec["provider"]]
    key = os.environ.get(name, "").strip()
    if not key:
        raise Trouble("refused", f"{name} is not set in the environment, so {spec['provider']} is off. VentureTrail does not store keys")
    return _found([item(f"url:{sha(url)[:20]}", title, weblink(url), when, plain(text)) for title, url, when, text in ask(web, spec["query"], key) if weblink(url) and title])


KINDS = dict(feed=feed, youtube=youtube, hn=hn, github=github, bluesky=bluesky, mastodon=mastodon, arxiv=arxiv, page=page, pricing=pricing, search=search)
PLACES = dict(feed="an RSS or Atom address, or a site that has one", youtube="@channel or a channel address", hn="words to look for on Hacker News", github="owner/name",
              bluesky="@name.bsky.social", mastodon="@name@server or #tag@server", arxiv="words, or a category such as cs.IR", page="a page to watch for changes", pricing="a page with prices",
              search="words for a search provider")
CLOSED = {"x.com": "X", "twitter.com": "X", "linkedin.com": "LinkedIn", "instagram.com": "Instagram", "facebook.com": "Facebook", "tiktok.com": "TikTok", "threads.net": "Threads", "threads.com": "Threads"}


def settle(web, kind, target, **options):
    """Turn what a person typed into what is needed to read it. May ask the place itself, for example for the feed of a site."""
    target, spec = target.strip(), {k: v for k, v in options.items() if v not in (None, [], ())}
    require(target, f"Name what to watch: {PLACES[kind]}")
    if re.match(r"https?://", target):
        host = re.sub(r"^www\.", "", urlsplit(target).hostname or "")
        require(host.split(".", 1)[-1] != "reddit.com" and host != "reddit.com", "Reddit does not allow programs to read it (its robots.txt says so), so it cannot be watched")
        require(host not in CLOSED, f"{CLOSED.get(host)} cannot be read without signing in, and VentureTrail signs in nowhere. Watch a feed, a page or a Bluesky or Mastodon account instead")
    if kind in ("feed", "page", "pricing"):
        target = target if "://" in target else "https://"+target
        require(weblink(target), f"Give {PLACES[kind]}")
        return dict(spec, address=find_feed(web, target) if kind == "feed" else target)
    if kind == "youtube":
        found = re.search(r"\b(UC[\w-]{22})\b", target)
        name = re.fullmatch(r"(?:https?://(?:www\.|m\.)?youtube\.com/)?((?:@|c/|user/)[\w.%-]+)(?:/\w*)?/?", target)
        require(found or name, f"Give {PLACES[kind]}")
        if not found:
            shown = web.get(f"{HOSTS['youtube']}/{name[1]}", page=True).text
            found = re.search(r"channel_id=(UC[\w-]{22})", shown) or re.search(r'"externalId":"(UC[\w-]{22})"', shown)
            require(found, "YouTube did not show the number of this channel. Give the address that has /channel/UC in it")
        return dict(spec, channel=found[1])
    if kind == "github":
        found = re.fullmatch(r"(?:https?://github\.com/)?([\w.-]+/[\w.-]+?)(?:\.git)?(?:/.*)?", target)
        require(found and ".." not in target, "Name the repository as owner/name")
        return dict(spec, repository=found[1])
    if kind == "bluesky":
        found = re.fullmatch(r"(?:https?://bsky\.app/profile/)?@?([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)/?", target)
        require(found, f"Give {PLACES[kind]}")
        return dict(spec, handle=found[1])
    if kind == "mastodon":
        found = re.fullmatch(r"([@#])([\w.]+)@([\w.:-]+)", target) or re.fullmatch(r"https?://([\w.:-]+)/(@|tags/)([\w.]+)/?", target)
        require(found, f"Give {PLACES[kind]}")
        sign, name, server = found.groups() if target[0] in "@#" else (found[2][0], found[3], found[1])
        spec.update(server=server, home=("http://" if server in web.OPEN_TO else "https://")+server)
        if sign in "#t":
            return dict(spec, tag=name)
        got = web.get(f"{spec['home']}/api/v1/accounts/lookup?acct={quote(name)}").json()
        require(isinstance(got, dict) and str(got.get("id", "")).isalnum(), f"{server} knows no account {name}")
        return dict(spec, account=str(got["id"]))
    if kind == "search":
        require(spec.get("provider") in PROVIDERS, f"Name the search provider with --provider: {' or '.join(PROVIDERS)}. It needs its own key and may cost money")
        require(os.environ.get(PROVIDERS[spec["provider"]][1], "").strip(), f"Set {PROVIDERS[spec['provider']][1]} in the environment first. VentureTrail does not store keys")
    return dict(spec, query=clean(target.replace('"', " "), 200))


def find_feed(web, address):
    """The feed at an address, or the one its page names, or one at the usual places."""
    answer = web.get(address)
    try:
        read_feed(answer.raw, answer.url)
        return address
    except Trouble as error:
        if error.kind == "refused" or not re.search(rb"(?i)<html|<head|<!doctype html", answer.raw[:5000]):
            raise
    named = [urljoin(answer.url, f) for f in read_page(answer.text).feeds if f]
    for place in named[:2]+[urljoin(answer.url, p) for p in ("/feed", "/rss.xml", "/feed.xml", "/atom.xml", "/index.xml")]:
        try:
            read_feed(web.get(place).raw, place)
            return place
        except Trouble as error:
            if error.kind in ("budget", "limit"):
                raise
    raise Trouble("unreadable", "This site names no feed and none is at the usual places. Give the address of the feed, or watch it as a page")


# Checking a quote ------------------------------------------------------------------------

def readable(web, url):
    """All the text at an address, for looking up a quote. Bluesky pages are empty without a browser, so its public interface is asked."""
    post = re.fullmatch(r"https://bsky\.app/profile/([\w.:-]+)/post/(\w+)", url)
    if post:
        who = post[1] if post[1].startswith("did:") else web.get(f"{HOSTS['bluesky']}/xrpc/com.atproto.identity.resolveHandle?handle={post[1]}").json().get("did")
        posts = _list(web.get(f"{HOSTS['bluesky']}/xrpc/app.bsky.feed.getPosts?uris=at://{who}/app.bsky.feed.post/{post[2]}").json(), "posts")
        if not posts:
            raise Trouble("gone", "The post is no longer there")
        return (posts[0].get("record") or {}).get("text") or ""
    answer = web.get(url, page=True)
    if "html" not in (answer.headers.get("Content-Type") or "html") and re.match(r"(?i)application/(?:pdf|octet)|image/|video/|audio/", answer.headers.get("Content-Type") or ""):
        raise Trouble("unreadable", "The address holds a file, not a page with text")
    found = read_page(answer.text)
    return "\n".join([found.title, *found.about, *(t for t, _ in found.lines), *(t for t, _ in found.around)])


def canonical(url):
    """One spelling for addresses that lead to the same page. Only used to compare."""
    if not url:
        return ""
    parts = urlsplit(url)
    host, path = re.sub(r"^(?:www|m|amp)\.", "", (parts.hostname or "").casefold()), re.sub(r"/(?:index\.html?)?$", "", parts.path)
    asked = [(k, v) for k, v in parse_qsl(parts.query) if not re.match(r"(?i)(?:utm_|mc_|pk_|hsa_|_hs)|(?:fbclid|gclid|dclid|msclkid|yclid|igshid|ref|ref_src|ref_url|source|src|si|feature|cmpid|ncid|cid|campaign|trk|share)$", k)]
    if host == "youtu.be":
        host, path, asked = "youtube.com", "/watch", [("v", path.strip("/"))]
    return f"{host}{path}"+(f"?{urlencode(sorted(asked))}" if asked else "")
