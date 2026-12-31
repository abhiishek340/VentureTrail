"""Is a domain name taken? Asks the registries through RDAP, the public successor of WHOIS. Never buys, holds or watches anything.

The name patterns, the servers missing from IANA's list and the order of the checks come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  File: skills/domain/SKILL.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: written as code, three plain answers, no scraping of shops.
"""
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import re
import socket
import urllib.error
import urllib.request

from ..values import require

IANA = "https://data.iana.org/rdap/dns.json"
EXTRA = {"io": "https://rdap.identitydigital.services/rdap/", "so": "https://rdap.nic.so/"}  # Not in IANA's list.
BEFORE = ("get", "try", "use", "join", "with", "go", "hey", "the")
AFTER = ("app", "hq", "labs", "ly", "ify")
MOST = 40


class _Https(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, newurl) if newurl.startswith("https://") else None


def fetch(url, opener=None):
    """(status, answer). A status of None means there was no usable answer."""
    ask = urllib.request.Request(url, headers={"Accept": "application/rdap+json, application/json", "User-Agent": "venturetrail"})
    try:
        with (opener or urllib.request.build_opener(_Https)).open(ask, timeout=15) as answer:
            raw = answer.read(3_000_001)
            return (answer.status, json.loads(raw)) if len(raw) <= 3_000_000 else (None, "too large an answer")
    except urllib.error.HTTPError as error:
        return error.code, None
    except (OSError, ValueError) as error:
        return None, str(error)[:120]


def clean(name):
    """The name in the form registries use, without www or a path."""
    name = re.sub(r"^(?:\w+://)?(?:www\.(?=.+\.))?", "", str(name).strip().lower()).split("/")[0].rstrip(".")
    try:
        name = name.encode("idna").decode("ascii")
    except UnicodeError:
        raise ValueError(f"{name!r} is not a domain name") from None
    require(re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]", name) and len(name) < 254, f"{name!r} is not a domain name. Write it as name.com")
    return name


def servers(get=fetch):
    status, listing = get(IANA)
    require(status == 200 and isinstance(listing, dict), "The list of registries at data.iana.org could not be read. Try again later")
    found = {tld: next((u for u in urls if u.startswith("https://")), None) for tlds, urls in listing.get("services", ()) for tld in tlds}
    return dict(EXTRA, **{k: v for k, v in found.items() if v})


def resolves(name):
    """Whether the name has an address. A name without one may still be registered."""
    try:
        return bool(socket.getaddrinfo(name, 443))
    except OSError:
        return False


def look(name, homes, get=fetch, dns=resolves, today=None):
    """One name: registered, appears free or unknown, with the reason."""
    name, today = clean(name), today or dt.date.today()
    out = dict(name=name, state="unknown", why="", expires=None, registrar=None)
    home = homes.get(name.rsplit(".", 1)[1])
    status, answer = get(home.rstrip("/")+"/domain/"+name) if home else (None, None)
    if status == 200 and isinstance(answer, dict) and answer.get("objectClassName", "domain") == "domain" and str(answer.get("ldhName") or name).lower().rstrip(".") == name:
        when = {e.get("eventAction"): str(e.get("eventDate"))[:10] for e in answer.get("events") or () if isinstance(e, dict)}
        flags = {re.sub(r"[^a-z]", "", str(s).lower()) for s in answer.get("status") or ()}
        out.update(state="registered", why="The registry has it", expires=when.get("expiration"), created=when.get("registration"))
        for who in answer.get("entities") or ():
            if isinstance(who, dict) and "registrar" in (who.get("roles") or ()):
                out["registrar"] = next((str(f[3])[:80] for f in (who.get("vcardArray") or [0, []])[1] if f and f[0] == "fn"), None)
        if flags & {"redemptionperiod", "pendingdelete"}:
            out["why"] = "Registered, but the owner let it lapse. It may be released soon"
            if out["expires"]:
                try:
                    out["may_drop"] = (dt.date.fromisoformat(out["expires"])+dt.timedelta(days=80)).isoformat()
                except ValueError:
                    pass
        elif out["expires"] and out["expires"] < today.isoformat():
            out["why"] = "Registered. The expiry date has passed, but the owner can usually still renew"
    elif status == 404:
        found = dns(name)
        out.update(state="registered" if found else "appears free",
                   why="The registry does not list it, yet it has an address on the internet" if found else "The registry does not list it. It may still be reserved or sold at a higher price: only a registrar's checkout is certain")
    elif dns(name):
        out.update(state="registered", why="It has an address on the internet")
    else:
        out["why"] = {403: "The registry refused the question", 429: "The registry wants fewer questions. Try again in some minutes"}.get(status) or (
            f"The .{name.rsplit('.', 1)[1]} registry offers no RDAP service" if not home else f"The registry gave no usable answer ({status or answer})")+". It has no address on the internet, which proves nothing"
    return out


def check(names, get=fetch, dns=resolves, today=None):
    names = list(dict.fromkeys(clean(n) for n in names))
    require(names and len(names) <= MOST, f"Give 1 to {MOST} names at a time")
    homes = servers(get)
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(lambda n: look(n, homes, get, dns, today), names))


def variants(words, endings=("com",), more=()):
    """Names to consider: the word alone, short words before or after it, and pairs."""
    words = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in words]
    words = [w for w in words if w]
    require(words, "Give at least one word with letters")
    joined, out = "".join(words), []
    for base in [joined] if len(words) == 1 else [joined, "".join(reversed(words))]+words:
        out.append(base)
    out += [p+joined for p in BEFORE]+[joined+s for s in AFTER if not (s == "ly" and joined.endswith("y"))]
    for other in (re.sub(r"[^a-z0-9]", "", m.lower()) for m in more):
        out += [joined+other, other+joined] if other else []
    if len(words) == 2:
        a, b = words
        out += [a[:i]+b for i in range(2, len(a)) if a[i:i+1] == b[:1]]  # Shared letter: snap + pay = snapay.
    ends = [e.lower().lstrip(".") for e in endings]
    return list(dict.fromkeys(f"{n}.{e}" for e in ends for n in out if 2 < len(n) <= 30))
