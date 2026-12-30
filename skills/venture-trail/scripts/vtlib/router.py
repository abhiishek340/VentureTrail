"""Match a request in plain words to skills and workflows. No model, no network, the same answer every time.

Each skill is scored on the words of its example requests, name, uses and summary, with rare words
counting more. The reasons are returned with the result, so a person can see why something was chosen.
"""
import collections
import datetime as dt
import math
import re

WEIGHTS = dict(asks=3.0, name=3.0, use_when=2.0, summary=2.0, outputs=1.0, inputs=0.5, category=1.0, terms=0.5)
CURATED = ("asks", "name", "use_when", "summary", "category")
STOP = set("""a about after all also am an and any are as at be because been before being but by can could did do does doing done down each else
for from get gets getting give go going had has have having he her here him his how i if in into is it its just know let like ll look looking made
make makes making many me more most much my need needs no not now of off on one only or other our out over own please put re really right s
say should show so some someone something still such take tell than that the their them then there these they thing things think this those through
to too under up us use used using ve very via want wants was way we well were what when where which while who whose why will with without
would yet you your help give idea sure new good best better""".split())
# Everyday words that say nothing about the subject. They never count as a match, but a request made of them is still not understood.
VAGUE = set("""keep keeps keeping kept hear hearing heard see seeing seen seem seems feel feels feeling felt try trying tried start starting started
happen happens happened always never ever maybe actually already today again around enough every everyone everything anyone anything nobody nothing
somebody two few lot lots bit kind people time times day days""".split())
# Everyday words on the left, the words skills use on the right.
MEANS = {
    "competitor": "competitive rival alternative", "rival": "competitor competitive", "bug": "debug defect error", "broken": "debug failing",
    "crash": "debug incident error", "slow": "performance latency speed", "fast": "performance", "quit": "churn cancel", "leave": "churn retention",
    "leaving": "churn retention", "cancel": "churn", "cancelling": "churn", "price": "pricing", "charge": "pricing", "cost": "pricing expense",
    "hire": "hiring recruit candidate", "recruit": "hiring candidate", "interview": "candidate customer", "investor": "fundraising pitch",
    "raise": "fundraising", "vc": "investor fundraising", "money": "cash finance", "cash": "runway burn", "runway": "cash burn", "google": "seo search",
    "rank": "seo", "traffic": "seo acquisition", "ad": "ads paid", "advert": "ads paid", "signup": "conversion activation", "bill": "invoice cost",
    "deploy": "release deployment", "ship": "release launch", "launch": "release", "outage": "incident", "hack": "security", "password": "security secrets",
    "blind": "accessibility", "keyboard": "accessibility", "customer": "user buyer", "user": "customer", "client": "customer", "boss": "stakeholder",
    "meeting": "agenda notes", "todo": "task priority", "overwhelmed": "priority triage", "stuck": "blocked", "codebase": "repository code",
    "repo": "repository codebase", "legacy": "refactor debt", "messy": "refactor debt", "test": "testing qa", "prompt": "llm model", "chatbot": "llm agent",
    "agent": "llm", "dashboard": "metrics analytics", "number": "metric", "stat": "statistics metric", "survey": "research questionnaire",
    "email": "message", "blog": "content article", "post": "content social", "contract": "legal agreement", "share": "equity", "stake": "equity cap",
    "worth": "validate viability", "market": "sizing segment", "roadmap": "prioritize plan", "feature": "product", "goal": "okr objective",
}
K1, B = 1.4, 0.6
CLEAR = 1.35     # The first match leads when it scores this many times the second.
ENOUGH = 0.45    # Share of the request's word weight that a sure match must explain. Below it a match is a guess.


def stem(word):
    """Shorten English endings. Rough on purpose: both sides are shortened the same way."""
    if len(word) < 4 or word.isdigit():
        return word
    for end, to in (("ies", "y"), ("sses", "ss"), ("ments", "ment"), ("ness", ""), ("ation", "ate"), ("ations", "ate"), ("ing", ""), ("edly", ""), ("ers", "er"),
                    ("ed", ""), ("ly", ""), ("es", "e"), ("s", "")):
        if word.endswith(end) and len(word)-len(end) >= 3 and not word.endswith("ss"):
            word = word[:len(word)-len(end)]+to
            break
    if len(word) > 4 and word[-1] == word[-2] and word[-1] not in "ls":
        word = word[:-1]
    return word[:-1] if word.endswith("e") and len(word) > 4 else word


def words(text):
    return [stem(w) for w in re.findall(r"[^\W_]+", str(text).casefold().replace("’", "'").replace("'s", "")) if w not in STOP and len(w) > 1]


VAGUE = {stem(w) for w in VAGUE}
SYNONYMS = {stem(k): {stem(w) for w in v.split()} for k, v in MEANS.items()}


class Index:
    """Weighted word statistics of a set of entries, each a dict with an id and descriptive fields."""

    def __init__(self, entries):
        self.entries = entries
        self.docs, self.avoid, self.core, seen = {}, {}, {}, collections.Counter()
        for key, entry in entries.items():
            bag = collections.Counter()
            for field, weight in WEIGHTS.items():
                value = entry.get(field) or ""
                for word in words(" ".join(value) if isinstance(value, list) else str(value).replace("-", " ")):
                    bag[word] += weight
            self.core[key] = set(words(" ".join(" ".join(v) if isinstance(v, list) else str(v).replace("-", " ") for v in (entry.get(f) or "" for f in CURATED))))
            for word in VAGUE & set(bag):
                del bag[word]
            self.docs[key] = bag
            self.avoid[key] = set(words(" ".join(entry.get("not_when", ()))))-set(bag)
            seen.update(bag.keys())
        self.size = {k: sum(b.values()) for k, b in self.docs.items()}
        self.mean = sum(self.size.values())/max(1, len(self.size))
        total = len(self.docs)
        self.rare = {w: math.log(1+(total-n+.5)/(n+.5)) for w, n in seen.items()}
        self.unknown = math.log(1+total)*.6

    def search(self, query, limit=10):
        """Best matches as dicts with id, score, explained (0 to 1) and because (the typed words that led to it)."""
        asked = collections.Counter(words(query))
        if not set(asked)-VAGUE:
            return []
        wanted, typed = {w: 1.0 for w in asked}, {}
        for plain in reversed(re.findall(r"[^\W_]+", str(query))):
            typed.update({w: plain for w in words(plain)})
        for word in asked:
            for other in SYNONYMS.get(word, ()):
                typed.setdefault(other, typed.get(word, word))  # Shown as the word that was typed, which led to this one.
                wanted[other] = max(wanted.get(other, 0), .4)
        mass = sum(self.rare.get(w, self.unknown) for w in asked)
        found = []
        for key, bag in self.docs.items():
            score, because, explained = 0.0, [], 0.0
            for word, weight in wanted.items():
                if word not in bag:
                    continue
                tf = bag[word]*(K1+1)/(bag[word]+K1*(1-B+B*self.size[key]/self.mean))
                score += weight*self.rare[word]*tf
                because.append((weight*self.rare[word]*tf, word))
                if word in asked:
                    explained += self.rare[word]
                elif word in wanted:
                    explained += .4*self.rare[word]
            if not score:
                continue
            against = sum(self.rare.get(w, 0) for w in asked if w in self.avoid[key])
            score -= .5*against
            if score > 0:
                share, hits = min(1, explained/mass), sum(w not in VAGUE and w in self.core[key] or bool(SYNONYMS.get(w, set()) & self.core[key]) for w in asked)
                found.append(dict(id=key, score=round(score, 3), explained=round(share, 2), sure=share >= ENOUGH and hits >= min(2, len(asked)),
                                  because=list(dict.fromkeys(typed.get(w, w) for _, w in sorted(because, reverse=True)))[:5]))
        return sorted(found, key=lambda f: (-f["score"], f["id"]))[:limit]


# Reading a request ---------------------------------------------------------------

LIMITS = (
    ("money", r"(?:[$€£¥₹]\s?\d[\d,.]*\s?(?:k|m|bn|thousand|million|billion)?\b|\b\d[\d,.]*\s?(?:k|m)?\s?(?:usd|eur|gbp|dollars|euros|pounds)\b)"),
    ("time", r"\b(?:by|before|until|within|in|under|next|this)\s+(?:the\s+)?(?:end of\s+)?(?:\d+\s+(?:minute|hour|day|week|month|quarter|year)s?|(?:mon|tues|wednes|thurs|fri|satur|sun)day|"
             r"tomorrow|today|tonight|week|month|quarter|year|january|february|march|april|may|june|july|august|september|october|november|december)\b"),
    ("people", r"\b(?:\d+|one|two|three|four|five|ten|solo|single)[- ](?:person|people|engineers?|developers?|founders?|employees?|customers?|users?)\b"),
    ("exclusion", r"\b(?:without|no|not|don't|do not|avoid|except)\s+[^,.;]{3,40}"),
)
GOALS = (("decide", r"\b(?:should|whether|worth|decide|choose|or not|versus|vs\.?|which)\b"), ("find out", r"\b(?:research|find out|investigate|compare|what|who|how many|why)\b"),
         ("make", r"\b(?:write|draft|create|build|design|make|prepare|plan|generate)\b"), ("fix", r"\b(?:fix|debug|broken|failing|error|crash|slow|improve)\b"),
         ("check", r"\b(?:review|audit|check|verify|test|validate)\b"))


def read(request):
    """What a request says about its goal and limits. Only what is written there, nothing guessed."""
    text = " ".join(request.split())
    limits = [dict(kind=kind, text=found.group(0).strip()) for kind, pattern in LIMITS for found in re.finditer(pattern, text, re.I)]
    kinds = [kind for kind, pattern in GOALS if re.search(pattern, text, re.I)]
    parts = [p.strip(" ,.;") for p in re.split(r"(?<=[.!?;])\s+|\b(?:and then|then|and also|also|and)\b|,\s+(?=\w+\s+\w+\s+\w+)", text, flags=re.I)]
    return dict(text=text, wants=kinds, limits=limits, parts=[p for p in parts if len(words(p)) >= 2])


def route(request, skills, workflows=None, limit=6):
    """Choose skills, and a workflow when one covers the request. Says when nothing fits or two fit equally."""
    asked = read(request)
    if not words(request):
        return dict(asked, skills=[], workflow=None, verdict="empty", note="Say in a few words what you want to achieve.")
    # One index for both, because a score only means something next to scores from the same index.
    flows = {f"workflow {k}": w for k, w in (workflows or {}).items()}
    index = Index({**skills, **flows})
    everything = index.search(request, 40)
    ranked = [f for f in everything if f["id"] not in flows][:12]
    whole = [f for f in ranked if f["sure"]]
    chosen = {f["id"]: dict(f, part="whole request") for f in whole[:3]}
    if len(asked["parts"]) > 1:
        for part in asked["parts"]:
            for found in [f for f in index.search(part, 6) if f["sure"] and f["id"] not in flows][:1]:
                chosen.setdefault(found["id"], dict(found, part=part))
    listed = sorted(chosen.values(), key=lambda f: (-f["score"], f["id"]))[:limit]
    flow = next((dict(f, id=f["id"][9:]) for f in everything if f["id"] in flows and f["sure"]), None)
    if not listed and not flow:
        return dict(asked, skills=[], workflow=None, verdict="not sure", guesses=ranked[:5],
                    note="No skill matches these words well enough to be sure. An assistant can choose from `skills list --brief` and pass its choice with --skill. "
                         "You can also say it another way.")
    clear = len(whole) < 2 or whole[0]["score"] >= CLEAR*whole[1]["score"]
    verdict = "clear" if clear else "several fit"
    missing = [i for i in skills[listed[0]["id"]].get("inputs", ()) if not set(words(i)) & set(words(request))] if listed else []
    return dict(asked, skills=listed, workflow=flow, verdict=verdict, missing=missing[:5],
                note="" if clear else "Several skills match about equally. Choose by what you want to end up with.")


# Measuring ----------------------------------------------------------------------

def score(cases, skills, workflows=None):
    """Quality over labelled cases: dicts with ask and want (ids that are right; empty when nothing should match)."""
    first = third = refused = wrong_refusal = 0
    right = [c for c in cases if c["want"]]
    none = [c for c in cases if not c["want"]]
    misses, index = [], Index(skills)
    start = dt.datetime.now()
    for case in cases:
        found = [f["id"] for f in index.search(case["ask"], 3) if f["sure"]]
        if not case["want"]:
            refused += not found
            if found:
                misses.append(dict(case, got=found))
            continue
        first += bool(found) and found[0] in case["want"]
        third += bool(set(found) & set(case["want"]))
        wrong_refusal += not found
        if not set(found) & set(case["want"]):
            misses.append(dict(case, got=found))
    took = (dt.datetime.now()-start).total_seconds()*1000/max(1, len(cases))
    return dict(cases=len(cases), first=first/max(1, len(right)), third=third/max(1, len(right)), refused=refused/max(1, len(none)),
                empty=wrong_refusal/max(1, len(right)), ms=round(took, 2), misses=misses)
