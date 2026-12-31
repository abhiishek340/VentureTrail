"""Turn repeated work into a skill: find it, look for one that exists, check the licence of borrowed text, and score a draft.

The licence table and the rule that every finding needs a quote come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  Files: skills/skillify/SKILL.md, skills/skillify/references/adapt-license-check.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: written as code over the project's own records. The scoring list is VentureTrail's own.
"""
import collections
import difflib
from pathlib import Path
import re

from .. import catalog, router, runs
from ..values import require
from ..views import live

LICENSES = [  # Name, may it be copied, words that only this text has.
    ("AGPL", "no", r"GNU AFFERO GENERAL PUBLIC LICENSE"), ("LGPL", "ask", r"GNU (?:LESSER|LIBRARY) GENERAL PUBLIC LICENSE"), ("GPL", "no", r"GNU GENERAL PUBLIC LICENSE"), ("MPL-2.0", "ask", r"Mozilla Public License,? (?:Version|v\.?) ?2"),
    ("CC-BY-NC or ND", "no", r"(?:Attribution-)?(?:NonCommercial|NoDerivatives)|CC[ -]BY-N[CD]"), ("CC-BY-SA", "ask", r"ShareAlike|CC[ -]BY-SA"), ("Business Source", "no", r"Business Source License"), ("Elastic", "no", r"Elastic License"),
    ("CC-BY-4.0", "ask", r"Creative Commons Attribution 4|CC[ -]BY[ -]4"), ("CC0-1.0", "yes", r"CC0 1\.0|Creative Commons Zero"), ("Apache-2.0", "yes", r"Apache License,?\s+Version 2\.0"), ("Unlicense", "yes", r"free and unencumbered software released into the public domain"),
    ("BSD", "yes", r"Redistribution and use in source and binary forms"), ("ISC", "yes", r"Permission to use, copy, modify, and(?:/or)? distribute this software"), ("MIT", "yes", r"Permission is hereby granted, free of charge, to any person obtaining a copy"),
]
WHAT = {"yes": "You may adapt it. Keep the licence text and the copyright line beside the skill, and say what you changed", "ask": "Read the terms first: they bind what you make from it. Writing it anew from the idea alone is often simpler",
        "no": "Do not copy from it. Write your own from the idea alone, or ask the author"}


def license_of(place):
    """The licence of a folder or of one licence file. No licence means no permission."""
    place = Path(place)
    require(place.exists(), f"There is nothing at {place}")
    files = [place] if place.is_file() else sorted(p for p in place.iterdir() if p.is_file() and re.match(r"(?i)(?:licen[cs]e|copying|unlicense)", p.name))
    if not files:
        return dict(license=None, copy="no", what="There is no licence file, so all rights are reserved. "+WHAT["no"], files=[], copyright=[])
    names, owners = {}, []
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")[:200_000]
        flat = " ".join(text.split())
        hit = next(((n, c) for n, c, pattern in LICENSES if re.search(pattern, flat, re.I)), ("not recognised", "no"))
        if hit[0] == "MIT" and re.search(r"(?i)commons clause|non-?commercial|may not (?:be )?(?:sold|sell)", flat):
            hit = ("MIT with a restriction", "no")
        names[hit[0]] = hit[1]
        owners += [" ".join(l.split()) for l in text.split("\n") if re.match(r"\s*(?:Copyright\b|\(c\)|\u00a9)", l, re.I) and re.search(r"\d{4}", l)][:5]
    worst = min(names.values(), key=("no", "ask", "yes").index)
    extra = " There is also a NOTICE file, which has to come along" if place.is_dir() and (place/"NOTICE").exists() else ""
    return dict(license=" and ".join(names), copy=worst, what=WHAT[worst]+extra, files=[p.name for p in files], copyright=owners)


def similar(text, base=".", most=5):
    """Skills that may already do this, best first, with the share of the request's rare words they cover."""
    entries = catalog.load(base, everything=True)
    want = set(router.words(text))
    require(want, "Describe the skill in a few words")
    out = []
    for hit in router.Index(entries).search(text, most):
        e = entries[hit["id"]]
        have = set(router.words(" ".join([e["name"], e["summary"], *e["use_when"], *e["asks"], *e["outputs"]])))
        out.append(dict(id=e["id"], summary=e["summary"], shared=sorted(want & have), cover=round(len(want & have)/len(want), 2)))
    return sorted(out, key=lambda h: -h["cover"])


def repeated(rows, least=3):
    """Work that came back: runs of one kind with the same goal, and tasks with nearly the same title."""
    items = [(k, r["data"]["goal"], "run") for k, r in live(rows, "run").items()]+[(k, r["data"]["title"], "task") for k, r in live(rows, "task").items()]

    def bare(t):
        t = re.sub(r"\d+", " ", t.lower())
        return " ".join(re.sub(r"\b(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec|monday|tuesday|wednesday|thursday|friday|week|q)\b", " ", t).split())
    groups = []
    for key, text, kind in items:
        short = bare(text)
        home = next((g for g in groups if g["kind"] == kind and difflib.SequenceMatcher(None, g["like"], short, autojunk=False).ratio() >= 0.75), None)
        if home:
            home["records"].append(key)
        else:
            groups.append(dict(kind=kind, like=short, text=text, records=[key]))
    return sorted((dict(text=g["text"], kind=g["kind"], times=len(g["records"]), records=g["records"]) for g in groups if len(g["records"]) >= least), key=lambda g: -g["times"])


def draft(project, record, key, category, base="."):
    """A skill draft from a finished run: its real steps, checks and what went wrong. Saved in the project, never in the shared catalog."""
    rows = project.rows()
    run = project.get(record, rows)
    require(run["type"] == "run", f"{record} is not a run. `skills propose` without a record lists what came back often enough")
    board, done = runs.board(project, record, rows), runs.steps_of(rows, record)
    steps = board["steps"] if isinstance(board, dict) else board
    finished = [s for s in steps if done.get(s["key"]) and done[s["key"]]["data"]["phase"] == "done"]
    require(finished, f"No step of {record} is done yet, so there is nothing to learn from it")
    trouble = [" ".join(r["data"]["problem"].split())[:200] for r in runs.every_step(rows, record) if r["data"].get("problem")]
    lessons = [r["data"]["statement"] for r in live(rows, "lesson").values() if any(l.get("from") == record or l.get("from") in {x["record"] for x in finished} for l in r.get("inputs", ()))]
    goal = " ".join(run["data"]["goal"].split())
    folder = catalog.create(key, category, f"Does again what worked for: {goal[:120]}", base)
    work = "\n".join(f"{n}. {s['do'].strip()}"+(" A person approves this before the next step." if s.get("gate") else "")+(" This acts outside the project, so ask first." if s.get("effect") else "") for n, s in enumerate(finished, 1))
    main = folder/"SKILL.md"
    text = main.read_text(encoding="utf-8")
    start, end = text.index("## Steps\n"), text.index("## Check before finishing")
    text = text[:start]+f"## Steps\n\n{work}\n\n{catalog.TODO.replace('step 3', 'this line')}\n\n"+text[end:]
    if trouble or lessons:
        text += "\n## What went wrong before\n\n"+"\n".join(f"- {t}" for t in dict.fromkeys(trouble+lessons))+"\n"
    main.write_text(text, encoding="utf-8")
    left = [s["key"] for s in steps if s not in finished]
    return dict(folder=str(folder), steps=len(finished), left_out=left, similar=[s for s in similar(goal, base) if s["id"] != key][:3])


def score(folder):
    """Ten checks of a skill's text. Each failed one quotes the place or says what is not there. Reading it is still your job."""
    folder = Path(folder)
    main = folder/"SKILL.md" if folder.is_dir() else folder
    require(main.is_file(), f"There is no SKILL.md in {folder}")
    text = main.read_text(encoding="utf-8")
    split = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    head, body = split.groups() if split else ("", text)
    about = " ".join((re.search(r"^description:\s*(.*(?:\n[ \t]+.*)*)", head, re.M) or [None, ""])[1].split()).strip("\"'>| ")
    steps = re.findall(r"^\s*(?:\d+[.)]|[-*])\s+(\S.*)", re.sub(r"```.*?```", "", body, flags=re.S), re.M)
    vague = [s for s in steps if re.match(r"(?i)(?:be (?:careful|thorough|creative|professional)|use (?:best practices|common sense|good judg)|ensure (?:quality|excellence)|do the work|think (?:deeply|hard)|make (?:it|sure it(?:'s| is)) (?:good|great))", s)]
    broken = [t for t in re.findall(r"\]\((?!https?://|mailto:|#)([^)\s#<>]+)\)", body) if not (main.parent/t).exists()]
    names = collections.Counter(re.findall(r"/Users/\w+|/home/\w+|\b[\w.+-]+@(?!example\.|(?:your|my)?company\.|your|domain\.)[\w-]+\.[a-z]{2,}\b", body))
    todo = re.search(r"(?m)^.*(?:\bTODO\b|\bTBD\b|Replace this line|Replace step \d).*$", body)
    checks = [
        ("Says when to use it", bool(re.search(r"(?i)\b(?:use (?:this )?(?:when|for|if)|when )", about)), f"The description is: {about[:120] or 'empty'}"),
        ("The description is short", 40 <= len(about) <= 500, f"{len(about)} characters. 40 to 500 is right"),
        ("Says when not to use it", bool(re.search(r"(?i)\bnot (?:for|when|if)\b|\bdo not use\b|\binstead\b", about+body)), "No sentence says what it is not for"),
        ("Gives steps to follow", len(steps) >= 3 and not todo, f"Still a draft: {todo[0].strip()[:100]}" if todo else f"{len(steps)} steps or points"),
        ("Steps are concrete", not vague, f"Too general: {vague[0][:100]}" if vague else ""),
        ("Says what comes out", bool(re.search(r"(?i)\b(?:output|deliver|result|report|write (?:the|a)|produces?|gives?)\b", body)), "No word on what the person gets"),
        ("Has a check at the end", bool(re.search(r"(?im)^#+ .*\b(?:check|verif\w+|quality|before (?:finishing|you finish)|done)\b|\b(?:check|verify|confirm|make sure) (?:that|the|each|every|it)\b", body)), "Nothing is checked before the end"),
        ("Knows when to stop or ask", bool(re.search(r"(?i)\b(?:stop|ask (?:for|the|first|once|before)|refuse|do not (?:guess|invent|fill|proceed)|never)\b", body)), "Nothing tells it to stop or ask"),
        ("Stands on its own", not broken and not names, f"File is missing: {broken[0]}" if broken else f"Tied to one person or computer: {next(iter(names), '')}"),
        ("Is not too long", len(body.split()) <= 3000, f"{len(body.split())} words. Move detail into reference files"),
    ]
    found = [dict(check=name, ok=ok, why="" if ok else why) for name, ok, why in checks]
    return dict(points=sum(f["ok"] for f in found), of=len(found), checks=found)
