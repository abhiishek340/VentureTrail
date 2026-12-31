"""Score the ways of choosing skills on requests that nobody looked at while building them. Prints totals only, never a request.

    python3 evaluation/routing_heldout.py                                       words and concepts, offline
    python3 evaluation/routing_heldout.py --old OLD_ROUTER.py                   an earlier router.py, for comparison
    python3 evaluation/routing_heldout.py --embed model2vec                     with vectors (fastembed and others as well)
    python3 evaluation/routing_heldout.py --with claude --model haiku           a model that sees the short skill list. Sends the requests, in batches
    python3 evaluation/routing_heldout.py --with claude --model haiku --single 5    a few requests one by one, as a person's own are sent, beside the batch
    ... --on tune | own | exam                                                  other sets. tune and own were used for tuning
    ... --save NAME                                                             also write evaluation/results/NAME.json

A result file holds totals only, except that --keep adds the ids that were given, for sets that may be looked at.
"""
import argparse
import datetime as dt
import importlib.util
import json
import time

from routing import ROOT, catalog, router
from vtlib import choose, runners

SETS = dict(heldout="routing_heldout.json", own="routing_tune.json", tune="routing_cases.json", exam="routing_cases.json")


def cases_of(name):
    """Cases with ask, want (any of these is a right first choice), kind, and for several wishes `all`."""
    rows = json.loads((ROOT/"evaluation"/SETS[name]).read_text(encoding="utf-8"))["cases"]
    return [dict(c, kind=c.get("kind") or ("single" if c["want"] else "none")) for c in rows if name not in ("tune", "exam") or c["part"] == name]


def ids(found):
    """What a route shows: chosen skills, then guesses."""
    sure = list(dict.fromkeys(f["id"] for f in found["skills"]))
    return dict(sure=sure, shown=list(dict.fromkeys([*sure, *(f["id"] for f in found.get("guesses") or ())])))


def covered(given, wishes):
    """The share of wishes that got a fitting skill. A wish is one id, or a list of ids of which any will do."""
    return sum(bool({w} & set(given) if isinstance(w, str) else set(w) & set(given)) for w in wishes)/len(wishes)


def totals(cases, answers):
    """Shares over the kinds of cases. A guess that is labelled as one is counted apart from a skill that was chosen."""
    def part(values):
        values = list(values)
        return round(sum(values)/len(values), 3) if values else None
    of = {kind: [(c, a) for c, a in zip(cases, answers) if c["kind"] == kind] for kind in ("single", "several", "none")}
    single, several, none = of["single"], of["several"], of["none"]
    return dict(
        cases={k: len(v) for k, v in of.items()},
        single=dict(first=part(a["shown"][:1] != [] and a["shown"][0] in c["want"] for c, a in single), top_three=part(bool(set(a["shown"][:3]) & set(c["want"])) for c, a in single),
                    chosen_and_right=part(a["sure"][:1] != [] and a["sure"][0] in c["want"] for c, a in single), chosen_but_wrong=part(a["sure"][:1] != [] and a["sure"][0] not in c["want"] for c, a in single),
                    only_guesses=part(not a["sure"] and bool(a["shown"]) for c, a in single), silent=part(not a["shown"] for c, a in single)),
        several=dict(first=part(a["shown"][:1] != [] and a["shown"][0] in c["want"] for c, a in several), wishes_chosen=part(covered(a["sure"], c["all"]) for c, a in several),
                     wishes_shown=part(covered(a["shown"], c["all"]) for c, a in several),
                     every_wish_shown=part(covered(a["shown"], c["all"]) == 1 for c, a in several)),
        none=dict(chose_nothing=part(not a["sure"] for c, a in none), showed_nothing=part(not a["shown"] for c, a in none)))


def batches(cases, size):
    return [cases[i:i+size] for i in range(0, len(cases), size)]


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--on", choices=SETS, default="heldout")
    options.add_argument("--old", metavar="FILE")
    options.add_argument("--embed", metavar="PROVIDER")
    options.add_argument("--with", dest="runner", choices=runners.RUNNERS)
    options.add_argument("--model")
    options.add_argument("--batch", type=int, default=40)
    options.add_argument("--single", type=int, default=0, metavar="N")
    options.add_argument("--narrow", type=int, metavar="N", help="with --single: show the model only N candidates that were found offline")
    options.add_argument("--save", metavar="NAME")
    options.add_argument("--keep", action="store_true")
    args = options.parse_args()
    if args.keep and args.on in ("heldout", "exam"):
        options.error("the answers to this set stay unseen")
    cases, skills = cases_of(args.on), catalog.load(base=ROOT/"catalog")
    how, use, calls, usages, extra = "words and concepts", router.route, 0, [], {}
    if args.old:
        spec = importlib.util.spec_from_file_location("old_router", args.old)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        how, use = "the earlier router", old.route
    near = choose.Meaning(skills, args.embed, None) if args.embed else None
    if near:
        how += f" and meaning ({':'.join(near.choice)})"
        near("warm up")  # The vectors of the skills are made once and kept, so they are not part of the time per request.
    start = time.monotonic()
    offline = [use(c["ask"], skills, meaning=near) if near else use(c["ask"], skills) for c in cases]
    took = (time.monotonic()-start)*1000/len(cases)
    answers = [ids(f) for f in offline]
    if args.runner:
        how, answers, start = f"{args.runner} {args.model or ''}".strip()+", the whole short list, in batches", [], time.monotonic()
        for group in batches(list(zip(cases, offline)), args.batch):
            calls += 1
            try:
                wishes, usage = choose.ask_model([c["ask"] for c, _ in group], skills, args.runner, args.model, timeout=600, usd=.4)
                answers += [ids(choose._merge(f, w, skills, usage, args.runner)) for (_, f), w in zip(group, wishes)]  # pylint: disable=protected-access
                usages.append(usage)
            except runners.Failed as error:
                print(f"A batch gave no usable answer ({error}). Its requests count with the offline choice, as they would for a person.")
                answers += [ids(f) for _, f in group]
                usages.append(error.usage or {})
        took = (time.monotonic()-start)*1000/len(cases)
        some = [round(i*(len(cases)-1)/max(1, args.single-1)) for i in range(args.single)]
        alone, start = [], time.monotonic()
        for i in some:
            found = choose.choose(cases[i]["ask"], skills, base=ROOT/"evaluation", near=near, runner=args.runner, model=args.model, narrow=args.narrow)
            calls += 1
            usages.append(found.get("usage") or {})
            alone.append((ids(found), bool(found.get("fell_back"))))
        if some:
            extra = dict(one_by_one=dict(requests=len(some), narrowed_to=args.narrow, seconds_each=round((time.monotonic()-start)/len(some), 1), fell_back=sum(b for _, b in alone),
                                         same_first_as_in_batch=sum(a["shown"][:1] == answers[i]["shown"][:1] for i, (a, _) in zip(some, alone)),
                                         right_first=sum((a["shown"][:1] == [] and not cases[i]["want"]) or (a["shown"][:1] != [] and a["shown"][0] in cases[i]["want"]) for i, (a, _) in zip(some, alone)),
                                         right_first_in_batch=sum((answers[i]["shown"][:1] == [] and not cases[i]["want"]) or (answers[i]["shown"][:1] != [] and answers[i]["shown"][0] in cases[i]["want"]) for i in some)))
    result = dict(date=dt.date.today().isoformat(), set=args.on, how=how, **totals(cases, answers), ms_per_request=round(took, 1), **extra)
    if args.runner:
        result.update(calls=calls, tokens_in=sum(u.get("tokens_in") or 0 for u in usages), tokens_out=sum(u.get("tokens_out") or 0 for u in usages), usd=round(sum(u.get("usd") or 0 for u in usages), 4))
    print(json.dumps(result, indent=1))
    if args.save:
        home = ROOT/"evaluation/results"
        home.mkdir(exist_ok=True)
        kept = dict(answers=[dict(ask=c["ask"], want=c["want"], **a) for c, a in zip(cases, answers)]) if args.keep else {}
        (home/f"{args.save}.json").write_text(json.dumps(dict(result, **kept), indent=1, ensure_ascii=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
