"""Match a request in plain words to skills and workflows. No model, no network, the same answer every time.

Four scorers rank every skill: its own words with rare ones counting more, the everyday concepts of lexicon.json, the
closest thing people say when they need it, and pieces of words, which forgive typing mistakes. A fifth, similarity of meaning, joins
when choose.py brings vectors. Their rankings are merged, and a fitted formula says how likely the first one is right.
The reasons are returned with the result, so a person can see why something was chosen.
"""
import collections
import datetime as dt
import functools
import json
import math
import re
from pathlib import Path

WEIGHTS = dict(says=3.0, asks=3.0, name=3.0, use_when=2.0, summary=2.0, outputs=1.0, inputs=0.5, category=1.0, terms=0.5)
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


@functools.lru_cache(maxsize=50_000)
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


# Everyday language ---------------------------------------------------------------

def plain(text):
    return re.findall(r"[^\W_]+", str(text).casefold().replace("’", "'").replace("'s", "").replace("-", " "))


@functools.lru_cache(maxsize=1)
def lexicon():
    """The concepts of lexicon.json, as phrases by their first word, and what it says about each skill."""
    given = json.loads((Path(__file__).parent/"lexicon.json").read_text(encoding="utf-8"))
    phrases = collections.defaultdict(list)
    for concept, listed in given["concepts"].items():
        for phrase in listed:
            stems = tuple(stem(w) for w in plain(phrase))
            phrases[stems[0]].append((stems, concept))
    return dict(phrases=dict(phrases), skills={**given["skills"], **{f"workflow {k}": w for k, w in given["workflows"].items()}})


def concepts(text):
    """Concepts a text touches, each with the words that led to it. A longer phrase counts more than one word."""
    typed, found = plain(text), {}
    stems, phrases = [stem(w) for w in typed], lexicon()["phrases"]
    for at, first in enumerate(stems):
        for phrase, concept in phrases.get(first, ()):
            if tuple(stems[at:at+len(phrase)]) == phrase:
                weight = 1+.35*(len(phrase)-1)
                if weight > found.get(concept, (0, ""))[0]:
                    found[concept] = (weight, " ".join(typed[at:at+len(phrase)]))
    return found


@functools.lru_cache(maxsize=8000)
def features(text):
    """The words and concepts of a text in one bag, not to be changed. Concepts carry a # so that they never mix with words."""
    bag = {w: 1.0 for w in words(text) if w not in VAGUE}
    bag.update({"#"+c: min(1.7, weight) for c, (weight, _) in concepts(text).items() if c != OUTSIDE})
    return bag


def pieces(text):
    """Runs of four letters, with a space at each end of a word."""
    return collections.Counter(p for w in words(text) if w not in VAGUE for p in [f" {w} "[i:i+4] for i in range(max(1, len(w)-1))])


def one_slip(typed, known):
    """Whether two words differ by one letter that was missed, added, changed or swapped with its neighbour."""
    if abs(len(typed)-len(known)) > 1 or typed == known:
        return typed == known
    at = next((i for i, (a, b) in enumerate(zip(typed, known)) if a != b), min(len(typed), len(known)))
    a, b = typed[at:], known[at:]
    return a[1:] == b[1:] or a[1:] == b or a == b[1:] or (a[:2] == b[:2][::-1] and a[2:] == b[2:])


# The function rrf is adapted from getzep/graphiti, graphiti_core/search/search_utils.py, commit 3141503f1d3bd4890addd024bfb9ea498719c238,
# Copyright 2024, Zep Software, Inc., Apache License 2.0. Changed for VentureTrail: weights per ranking, a dict as the result.
def rrf(rankings, k=10):
    """Merge rankings by position: each adds its weight / (k + place). Scores of different kinds never have to be compared."""
    merged = collections.defaultdict(float)
    for weight, ranked in rankings:
        for place, key in enumerate(ranked, 1):
            merged[key] += weight/(k+place)
    return merged


OUTSIDE = "outside"  # The concept for the weather, cooking, sport and the like, which no skill covers.
ARMS = dict(words=1.0, concepts=1.0, sayings=1.6, pieces=.7, meaning=4.0)
# Both sets of numbers are fitted on the tuning cases by `python3 evaluation/routing.py --fit`. RANK weighs the merged ranking and each scorer,
# FIT turns the signs of a match into the chance that it is right. "meaning" is used when vectors take part.
RANK = dict(offline=[1.59, 2.67, 1.52, 1.12, 1.04], meaning=[3.3, 1.8, 1.1, .35, .35, 4.3])
FIT = dict(offline=[-3.76, .39, .54, 1.7, -.52, 1.74, .6, .57, -1.25, -.93, 1.69], meaning=[-3.66, -.28, .3, 1.92, 0, 2.71, .5, .77, -1.3, -.98, .9, 1.55])
PLAN = .35  # From here a workflow that ranks before every skill is sure. There are few of them and a person reads the plan before it starts. Set on 28 requests of our own.
SURE, PART, MAYBE = .55, .7, .2  # PART is for one part of a request, because every part is another chance to be wrong. On the tuning cases about 7 in 10 sure matches were right.


def likely(signs, meaning=False):
    """How likely the first match is right, from 0 to 1, by a logistic formula over its signs."""
    start, *weights = FIT["meaning" if meaning else "offline"]
    return 1/(1+math.exp(-(start+sum(w*s for w, s in zip(weights, signs)))))


class Index:
    """Weighted word statistics of a set of entries, each a dict with an id and descriptive fields."""

    def __init__(self, entries):
        self.entries = entries
        self.docs, self.avoid, self.core, seen = {}, {}, {}, collections.Counter()
        self.about, self.sayings, self.pieces = {}, {}, {}
        for key, entry in entries.items():
            bag = collections.Counter()
            known = lexicon()["skills"].get(key, {}) if entry.get("origin") != "project" else {}
            for field, weight in WEIGHTS.items():
                for word in words(text_of(known if field == "says" else entry, field)):
                    bag[word] += weight
            self.core[key] = set(words(" ".join(text_of(entry, f) for f in CURATED)))
            for word in VAGUE & set(bag):
                del bag[word]
            self.docs[key] = bag
            self.avoid[key] = set(words(" ".join(entry.get("not_when", ()))))-set(bag)
            seen.update(bag.keys())
            told = [*known.get("says", ()), *entry.get("asks", ()), *entry.get("use_when", ()), entry.get("summary", ""), text_of(entry, "name")]
            self.sayings[key] = [(s, features(s)) for s in told if s]
            topic = collections.Counter()
            for n, concept in enumerate(known.get("about", ())):
                topic[concept] = 2.0 if not n else 1.2
            for concept, (weight, _) in concepts(" . ".join(text_of(entry, f) for f in CURATED)).items():
                if concept != OUTSIDE:
                    topic[concept] = max(topic[concept], .5*weight)
            self.about[key] = topic
            self.pieces[key] = pieces(" ".join(told))
        self.size = {k: sum(b.values()) for k, b in self.docs.items()}
        self.mean = sum(self.size.values())/max(1, len(self.size))
        total = len(self.docs)
        self.rare = {w: math.log(1+(total-n+.5)/(n+.5)) for w, n in seen.items()}
        self.unknown = math.log(1+total)*.6
        spoken = collections.Counter(f for told in self.sayings.values() for f in {f for _, bag in told for f in bag})
        self.weight = {f: math.log(1+total/n)*(1.2 if f[0] == "#" else 1) for f, n in spoken.items()}
        self.lines = {k: [(s, bag, math.sqrt(sum((w*self.weight[f])**2 for f, w in bag.items()))) for s, bag in told] for k, told in self.sayings.items()}
        shared = collections.Counter(p for bag in self.pieces.values() for p in bag)
        self.piece = {p: math.log(1+total/n) for p, n in shared.items()}
        self.length = {k: math.sqrt(sum(((1+math.log(n))*self.piece[p])**2 for p, n in bag.items())) or 1 for k, bag in self.pieces.items()}

    def mend(self, query):
        """The request with words nobody uses replaced by the known word one slip away, when there is only one such word."""
        known = set(self.rare) | {f for f in self.weight if f[0] != "#"} | VAGUE | set(lexicon()["phrases"])

        def fix(found):
            word = found.group(0)
            base = stem(word.casefold())
            if len(base) < 5 or base in known or word.casefold() in STOP:
                return word
            close = [k for k in known if k[0] == base[0] and one_slip(base, k)]
            return close[0] if len(close) == 1 else word
        return re.sub(r"[^\W\d_]+", fix, str(query))

    def _words(self, asked):
        """The word scorer, BM25 with field weights: score, share of the request explained and the matching words, by entry."""
        wanted, typed = {w: 1.0 for w in asked}, {}
        for word in asked:
            for other in SYNONYMS.get(word, ()):
                typed.setdefault(other, word)
                wanted[other] = max(wanted.get(other, 0), .4)
        mass, found = sum(self.rare.get(w, self.unknown) for w in asked if w not in VAGUE) or 1, {}
        for key, bag in self.docs.items():
            because, explained = [], 0.0
            for word, weight in wanted.items():
                if word in bag:
                    tf = bag[word]*(K1+1)/(bag[word]+K1*(1-B+B*self.size[key]/self.mean))
                    because.append((weight*self.rare[word]*tf, typed.get(word, word)))
                    explained += (1 if word in asked else .4)*self.rare[word]
            score = sum(s for s, _ in because)-.5*sum(self.rare.get(w, 0) for w in asked if w in self.avoid[key])
            if because and score > 0:
                found[key] = (score, min(1, explained/mass), [w for _, w in sorted(because, reverse=True)])
        return found

    def _concepts(self, touched):
        found = {}
        if touched:
            wanted = {c: w*self.weight.get("#"+c, 1) for c, (w, _) in touched.items()}
            size = math.sqrt(sum(w*w for w in wanted.values()))
            for key, topic in self.about.items():
                shared = [c for c in wanted if topic[c]]
                if shared:
                    found[key] = sum(wanted[c]*topic[c] for c in shared)/size/2
        return found

    def _sayings(self, asked):
        found = {}
        size = math.sqrt(sum((w*self.weight.get(f, self.unknown))**2 for f, w in asked.items())) or 1
        for key, told in self.lines.items():
            each = []
            for saying, bag, length in told:
                shared = sum(asked[f]*w*self.weight[f]**2 for f, w in bag.items() if f in asked)
                if shared:
                    each.append((shared/(size*(length or 1)), saying))
            if each:
                each.sort(reverse=True)
                found[key] = (each[0][0]+.25*sum(s for s, _ in each[1:4]), each[0][0], each[0][1])
        return found

    def _pieces(self, query):
        asked = pieces(query)
        size = math.sqrt(sum(self.piece.get(p, 0)**2 for p in asked)) or 1
        found = {k: sum((1+math.log(bag[p]))*self.piece[p]**2 for p in asked if p in bag)/(size*self.length[k]) for k, bag in self.pieces.items()}
        return {k: s for k, s in found.items() if s}

    def compare(self, query, meaning=None):
        """How every scorer sees a request. `parts` holds, for each entry, its merged ranking and each scorer's opinion, from 0 to 1."""
        asked, touched = collections.Counter(words(query)), concepts(query)
        strange = touched.pop(OUTSIDE, None)
        words_, sayings = self._words(asked), self._sayings(features(query))
        raw = dict(words={k: v[0] for k, v in words_.items()}, concepts=self._concepts(touched), sayings={k: v[0] for k, v in sayings.items()}, pieces=self._pieces(query))
        raw.update(dict(meaning=meaning) if meaning else {})
        ranked = {arm: sorted(scores, key=lambda k, s=scores: (-s[k], k))[:60] for arm, scores in raw.items()}
        merged = rrf([(ARMS[arm], r) for arm, r in ranked.items()])
        most = {arm: max(scores.values(), default=1) for arm, scores in raw.items()}
        least = {arm: min(scores.values()) if arm == "meaning" else 0 for arm, scores in raw.items()}  # Similarities never come near zero.
        top = max(merged.values(), default=1)
        parts = {k: [m/top]+[(raw[arm].get(k, least[arm])-least[arm])/((most[arm]-least[arm]) or 1) for arm in raw] for k, m in merged.items()}
        return dict(asked=asked, touched=touched, strange=strange, words=words_, sayings=sayings, concepts=raw["concepts"], ranked=[r[:3] for r in ranked.values() if r], parts=parts)

    def search(self, query, limit=10, meaning=None, lift=None, signs=False):
        """Best matches as dicts with id, score, sure, chance (0 to 1) and because (the typed words that led to it).

        `meaning` gives a similarity by id from vectors, `lift` a small push by id from earlier feedback, `signs` adds the numbers behind the chance.
        """
        shown = {}  # The words the person typed, by their short form after mending, so that a reason shows what they wrote.
        for word in reversed(re.findall(r"[^\W_]+", str(query))):
            shown.update({w: word for w in words(self.mend(word))})
        query = self.mend(query)
        content = {w for w in words(query) if w not in VAGUE}
        if not content:
            return []
        seen, weights = self.compare(query, meaning), RANK["meaning" if meaning else "offline"]
        none, lift = [0]*len(weights), lift or {}
        total = {k: sum(w*p for w, p in zip(weights, seen["parts"].get(k, none)))/sum(weights)+lift.get(k, 0) for k in [*seen["parts"], *(k for k in lift if k in self.docs and k not in seen["parts"])]}
        order = sorted((k for k in total if total[k] > 0), key=lambda k: (-total[k], k))
        out = []
        for n, key in enumerate(order[:limit]):
            _, close, saying = seen["sayings"].get(key, (0, 0, ""))
            _, explained, matched = seen["words"].get(key, (0, 0, ()))
            led = {c: text for c, (_, text) in seen["touched"].items() if self.about[key][c]}
            told = next((b for s, b in self.sayings[key] if s == saying), {})
            hits = {w for w in content if w in self.core[key] or SYNONYMS.get(w, set()) & self.core[key] or w in told} | {w for text in led.values() for w in words(text) if w in content}
            ahead = 1-total[order[1]]/total[key] if not n and len(order) > 1 else float(len(order) == 1)
            marks = [close, seen["concepts"].get(key, 0), explained, len(hits)/len(content), ahead, sum(key in r for r in seen["ranked"])/len(seen["ranked"]), total[key], float(bool(seen["strange"])),
                     sum(w not in self.rare and w not in self.weight for w in content)/len(content), min(len(hits), 3)/3]
            marks += [meaning.get(key, 0)] if meaning else []
            chance = max(likely(marks, bool(meaning)), close if close >= .9 else 0)  # Nearly the same words as an example.
            chance = max(0, min(1, chance+lift.get(key, 0)))
            because = list(dict.fromkeys(shown.get(w, w) for w in [*matched, *(w for text in led.values() for w in words(text))]))[:5]
            out.append(dict(id=key, score=round(10*total[key], 3), chance=round(chance, 2), sure=chance >= SURE and len(hits) >= min(2, len(set(words(query)))), explained=round(explained, 2),
                            because=because or [shown.get(w, w) for w in sorted(hits)][:5], concepts=led, like=saying if close >= .3 else "",
                            **(dict(meaning=round(meaning.get(key, 0), 2)) if meaning else {}), **(dict(signs=[round(m, 4) for m in marks]) if signs else {})))
        return out


def text_of(entry, field):
    value = entry.get(field) or ""
    return " . ".join(value) if isinstance(value, list) else str(value).replace("-", " ")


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


MAYBE_NOTE = "These are guesses. Look at them before you use one, or say it another way."
NOTHING_NOTE = "Nothing in the catalog seems to fit this."
ASSISTANT = "An assistant can choose from `skills list --brief` and pass its choice with --skill."


def route(request, skills, workflows=None, limit=6, meaning=None, lift=None):
    """Choose skills, and a workflow when one covers the request. Says when nothing fits or two fit equally.

    `outcome` is sure (see skills), maybe (see guesses, at most three, and `near` for a workflow) or nothing. `meaning` is a function that gives
    similarities by id for a text, `lift` a small push by id, both from choose.py.
    """
    asked = read(request)
    if not words(request):
        return dict(asked, skills=[], workflow=None, verdict="empty", outcome="nothing", note="Say in a few words what you want to achieve.")
    # One index for both, because a score only means something next to scores from the same index.
    flows = {f"workflow {k}": w for k, w in (workflows or {}).items()}
    index = Index({**skills, **flows})

    def look(text, most):
        return index.search(text, most, meaning=meaning(text) if meaning else None, lift=lift)

    everything = look(request, 40)
    ranked = [f for f in everything if f["id"] not in flows][:12]
    whole = [f for f in ranked if f["sure"]]
    chosen, partly = {f["id"]: dict(f, part="whole request") for f in whole[:3]}, []
    if len(asked["parts"]) > 1:
        for part in asked["parts"]:
            for found in [f for f in look(part, 6) if f["id"] not in flows][:1]:
                if found["sure"] and found["chance"] >= PART:
                    chosen.setdefault(found["id"], dict(found, part=part))
                elif found["chance"] >= MAYBE:
                    partly.append(dict(found, part=part))
    listed = sorted(chosen.values(), key=lambda f: (-f["score"], f["id"]))[:limit]
    flow = next((dict(f, id=f["id"][9:]) for n, f in enumerate(everything) if f["id"] in flows and (f["sure"] or (not n and f["chance"] >= PLAN and len(f["because"]) > 1))), None)
    likely_ = [dict(f, part="whole request") for f in ranked if f["id"] not in chosen and f["chance"] >= MAYBE/2][:3] if ranked and (listed or ranked[0]["chance"] >= MAYBE) else []
    guesses = list({f["id"]: f for f in sorted(partly, key=lambda f: -f["chance"])+likely_ if f["id"] not in chosen}.values())[:3] if len(partly) > 1 else likely_
    near = next((dict(id=f["id"][9:], chance=f["chance"]) for f in everything[:3] if f["id"] in flows and f["chance"] >= MAYBE), None) if not flow else None
    if not listed and not flow:
        return dict(asked, near=near, skills=[], workflow=None, verdict="not sure", outcome="maybe" if guesses or near else "nothing", guesses=guesses, note=f"{MAYBE_NOTE if guesses or near else NOTHING_NOTE} {ASSISTANT}")
    clear = len(whole) < 2 or whole[0]["score"] >= CLEAR*whole[1]["score"]
    verdict = "clear" if clear else "several fit"
    missing = [i for i in skills[listed[0]["id"]].get("inputs", ()) if not set(words(i)) & set(words(request))] if listed else []
    return dict(asked, skills=listed, workflow=flow, verdict=verdict, outcome="sure", missing=missing[:5], guesses=guesses,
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
