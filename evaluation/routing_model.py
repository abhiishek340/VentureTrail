"""The same routing exam, answered by a model that sees the short skill list, as an assistant using VentureTrail does.

    python3 evaluation/routing_model.py --with claude --model haiku     sends the exam requests and the public skill list

This uses your own account. The result is written to evaluation/results/, with the model and date.
"""
import argparse
import datetime as dt
import json

from routing import ROOT, catalog, hard
from vtlib import cmd_skills, runners


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--with", dest="runner", choices=runners.RUNNERS, required=True)
    options.add_argument("--model")
    options.add_argument("--hard", action="store_true", help="the hard cases instead of the exam")
    args = options.parse_args()
    cases = [c for c in json.loads((ROOT/"evaluation/routing_cases.json").read_text(encoding="utf-8"))["cases"] if c["part"] == "exam"]
    if args.hard:
        cases = hard()[1]
    skills = catalog.load(base=ROOT/"catalog")
    prompt = ("Choose the skill that fits each request best, or null when none fits. Skills:\n\n"+cmd_skills.brief(skills)+"\n\nRequests:\n\n"
              + "\n".join(f"{n}. {c['ask']}" for n, c in enumerate(cases))+'\n\nReply with one JSON object that maps each number, as text, to a list of up to three skill ids, best first. Use an empty list for none.')
    if args.hard:
        prompt = prompt.replace("up to three skill ids, best first", "up to three skill ids, best first. When a request asks for several things, name one skill for each")
    reply = runners.RUNNERS[args.runner](prompt, model=args.model, timeout=600)
    given = runners.read_answer(reply.text)
    got = [[k for k in given.get(str(n)) or [] if k in skills] for n in range(len(cases))]
    if args.hard:
        points = dict(date=dt.date.today().isoformat(), runner=args.runner, usage=reply.usage, **hard(got)[0], answers=[dict(ask=c["ask"], want=c["want"], got=g) for c, g in zip(cases, got)])
        (ROOT/"evaluation/results/routing_hard.json").write_text(json.dumps(points, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")
        print({k: v for k, v in points.items() if k != "answers"})
        return
    right, none = [(c, g) for c, g in zip(cases, got) if c["want"]], [g for c, g in zip(cases, got) if not c["want"]]
    result = dict(date=dt.date.today().isoformat(), runner=args.runner, usage=reply.usage, requests=len(cases), answered=len(given), first=sum(g[:1] == c["want"] for c, g in right)/len(right),
                  third=sum(c["want"][0] in g for c, g in right)/len(right), silent=sum(not g for g in none)/len(none),
                  misses=[dict(ask=c["ask"], want=c["want"], got=g) for c, g in zip(cases, got) if (c["want"] and c["want"][0] not in g) or (not c["want"] and g)])
    home = ROOT/"evaluation/results"
    home.mkdir(exist_ok=True)
    (home/"routing_model.json").write_text(json.dumps(result, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")
    print(f"{reply.usage['model']}: right first {result['first']:.0%}, in three {result['third']:.0%}, silent when nothing fits {result['silent']:.0%}. {reply.usage}")


if __name__ == "__main__":
    main()
