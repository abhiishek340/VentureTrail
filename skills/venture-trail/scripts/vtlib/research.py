"""How good is the evidence behind each claim? Counts independent origins and says what is missing."""
import datetime as dt
import re
from urllib.parse import urlsplit

from . import views
from .engine import title
from .graph import upstream

OLD_DAYS = 548  # A year and a half. Shown as a remark, never used to change a verdict.


def origin_of(row):
    """Where a source really comes from. Two pages of one publisher are one origin."""
    data = row["data"]
    if row["type"] == "interview":
        return f"participant {data['participant'].casefold()}"
    ref = data.get("ref") or data.get("subject") or row["record"]
    host = urlsplit(ref).hostname if re.match(r"https?://", ref) else None
    if host:
        parts = host.casefold().split(".")
        parts = parts[1:] if parts[0] == "www" else parts
        return ".".join(parts[-3:] if len(parts) > 2 and len(parts[-2]) <= 3 and len(parts[-1]) == 2 else parts[-2:])
    return (data.get("owner") or ref).casefold()


def audit(rows, states, day):
    """One entry per claim, weakest first."""
    out = []
    for key in views.live(rows, "claim"):
        found = views.standing(rows, states, key)
        used = [s["record"] for s in found["supports"]]
        guesses = [s["record"] for s in found["supports"] if s["quality"] == "inferred"]  # Someone's conclusion, not something they saw or read.
        origins = sorted({origin_of(rows[k]) for k in used if k not in guesses})
        dates = [rows[k]["data"]["observed"] for k in used if rows[k]["data"].get("observed")]
        gaps = []
        if not used:
            gaps.append("Nothing supports this yet")
        elif len(origins) == 1:
            gaps.append(f"Everything comes from one origin: {origins[0]}" if len(used) > 1 else f"It rests on one source: {used[0]}")
        gaps += [f"Not an origin of its own: {k} is an inference" for k in guesses]
        if used and not any(s["quality"] == "firsthand" for s in found["supports"]):
            gaps.append("No first-hand source")
        if dates and (day-dt.date.fromisoformat(max(dates))).days > OLD_DAYS:
            gaps.append(f"The newest source is from {max(dates)}")
        if not found["contradicts"]:
            gaps.append("Nobody recorded a search for the opposite")
        gaps += [f"Not counted: {i['record']} ({i['why']})" for i in found["ignored"]]
        out.append(dict(claim=key, statement=title(rows[key]), verdict=found["verdict"], state=states[key]["state"], origins=origins, supports=used,
                        contradicts=[c["record"] for c in found["contradicts"]], newest=max(dates, default=None), gaps=gaps))
    order = ("contradicted", "unsupported", "contested", "reported", "supported")
    return sorted(out, key=lambda c: (order.index(c["verdict"]), len(c["origins"]), c["claim"]))


def bibliography(rows, key=None):
    """Sources with date and address, for the whole project or below one record."""
    wanted = upstream(rows, key) | {key} if key else set(rows)
    found = [(r["data"].get("observed") or "", k, r) for k, r in views.live(rows).items() if k in wanted and r["type"] in ("source", "dataset", "interview")]
    return [dict(record=k, title=title(r), ref=r["data"].get("ref") or f"interview with {r['data'].get('participant')}", observed=d or None, quality=views.quality(r),
                 limitation=r["data"].get("limitation")) for d, k, r in sorted(found, key=lambda f: f[:2])]


def compare(options, criteria):
    """Weighted scores and how firm the winner is. `options` {name: {criterion: 1 to 5}}, `criteria` {name: weight}."""
    total = sum(criteria.values())
    scores = {o: round(sum(criteria[c]*s[c] for c in criteria)/total, 2) for o, s in options.items()}
    ranked = sorted(scores, key=lambda o: (-scores[o], o))
    flips = []
    if len(ranked) > 1:
        first = ranked[0]
        for c in criteria:
            rest = {k: w for k, w in criteria.items() if k != c}
            for name, weights in ((f"without {c}", rest), (f"with {c} counting double", dict(criteria, **{c: 2*criteria[c]}))):
                if sum(weights.values()):
                    new = {o: sum(weights[k]*s[k] for k in weights) for o, s in options.items()}
                    best = max(new.values())
                    if new[first] < best:
                        flips.append(f"{name}, {next(o for o in ranked if new[o] == best)} wins")
    tie = len(ranked) > 1 and scores[ranked[0]] == scores[ranked[1]]
    return dict(scores=[dict(option=o, score=scores[o]) for o in ranked], tie=tie, flips=flips)
