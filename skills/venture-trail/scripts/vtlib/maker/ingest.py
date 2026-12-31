"""Pull candidate decisions, promises, requests, questions and facts out of a call, a message or a mail.

The six kinds and the rule that every item keeps its own words come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  File: skills/ingest/SKILL.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: a first pass by fixed patterns, so it finds clear wording only. A person or an assistant decides
what is true; nothing is recorded or sent from here.
"""
import re

NOT_YET = re.compile(r"(?i)\b(?:should we|shall we|do we|did we|have we|if we|whether|maybe|might|what if)\b")
KINDS = {
    "decision": re.compile(r"(?i)\b(?:we(?:'ve| have)? (?:decided|agreed|settled|chose|chosen)|(?:it's|that's|is) (?:decided|settled|agreed)|decision(?: is|:)|let's go with|we(?:'re| are) (?:not (?:doing|going to|building)|going with|dropping)|we (?:will not|won't)|final answer)\b"),
    "request": re.compile(r"(?i)\b(?:bug|broken|doesn't work|does not work|not working|crash(?:es|ed)?|error|feature request|would be (?:great|nice|helpful) (?:if|to)|(?:can|could) (?:you|it|we) (?:add|support|fix|change|make)|please (?:add|fix|change|make)|it should|we need (?:a|an|the))\b"),
    "promise": re.compile(r"(?i)\b(?:I(?:'ll| will| am going to|'m going to| can (?:send|do|have|get|make))|I owe|(?:you|he|she|they)(?:'ll| will)|will you|(?:can|could) you (?:send|share|check|get|give|confirm)|please (?:send|share|check|confirm|let)|action item|to-?do:?|by (?:mon|tues|wednes|thurs|fri|satur|sun)day|by (?:tomorrow|end of (?:day|week|month)))"),
    "fact": re.compile(r"(?i)(?:[$\u20ac\u00a3]\s?\d|\b\d[\d.,]*\s?(?:%|percent|users|customers|people|employees|seats|k\b|million)|\b(?:we|they|I) (?:use|pay|currently|are based|switched|have been using)\b|\b(?:deadline|budget|contract) (?:is|ends|runs))"),
}
DUE = re.compile(r"(?i)\b(?:by|before|on|until) ((?:next )?(?:mon|tues|wednes|thurs|fri|satur|sun)day|tomorrow|(?:the )?end of (?:the )?(?:day|week|month|quarter)|\d{4}-\d{2}-\d{2}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}|\d{1,2} (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*)\b")
SPEAKER = re.compile(r"^(?:\[[\d:.]+\]\s*)?(?:\*\*)?([A-Z][\w.'-]*(?: [A-Z][\w.'-]*){0,2})(?:\*\*)?(?:\s*[(\[][\d:. ]+(?:[AP]M)?[)\]])?:(?:\*\*)?\s+")


def turns(text):
    """Each line as (line number, speaker, words). Quoted mail and signatures are left out."""
    who, out = None, []
    for n, line in enumerate(text.split("\n"), 1):
        if line.strip() == "--":
            break
        head = re.match(r"(From|To|Cc|Subject|Date|Sent):\s*(.*)", line)
        if head:
            if head[1] == "From":
                who = re.sub(r"\s*<[^>]*>|\"", "", head[2]).strip() or None
            continue
        if line.lstrip().startswith(">") or re.match(r"On .{10,80} wrote:$", line.strip()) or not line.strip():
            continue
        m = SPEAKER.match(line)
        if m and m[1].lower() not in ("note", "notes", "todo", "action", "decision", "summary", "agenda", "question", "attendees", "date", "source"):
            who, line = m[1], line[m.end():]
        out.append((n, who, re.sub(r"^(?:\[[\d:.]+\]|[-*\u2022]|\d+[.)])\s*(?:\[[ x]\]\s*)?", "", line.strip())))
    return out


def extract(text, me=None):
    """Candidates by kind, each with its own words, the line and the speaker."""
    out = {k: [] for k in ("decisions", "mine", "theirs", "requests", "questions", "facts")}
    for n, who, words in turns(text):
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"'])", words):
            if len(s.split()) < 3:
                continue
            item = dict(line=n, who=who, text=s.strip()[:400])
            due = DUE.search(s)
            if due:
                item["due"] = due[1]
            self_said = bool(me and who and who.casefold().split()[0] == me.casefold().split()[0])
            asked = s.rstrip().endswith("?")
            if KINDS["decision"].search(s) and not asked and not NOT_YET.search(s):
                out["decisions"].append(item)
            elif KINDS["request"].search(s):
                out["requests"].append(item)
            elif KINDS["promise"].search(s) and not re.search(r"(?i)\bI(?:'ll| will) (?:be honest|say|admit|never forget)\b", s):
                first = bool(re.search(r"(?i)\bI(?:'ll| will|'m| am| can| owe)\b", s))
                out["mine" if me and self_said == first else "theirs" if me else "mine" if first and not who else "theirs"].append(item)
            elif asked:
                out["questions"].append(item)
            elif KINDS["fact"].search(s):
                out["facts"].append(item)
    return out


def outline(found):
    names = dict(decisions="Decided", mine="You promised", theirs="Others promised, or were asked", requests="Bugs and wishes", questions="Questions", facts="Worth keeping")
    return "\n\n".join(f"{names[k]}\n"+"\n".join(f"  line {i['line']}  {i['who']+': ' if i['who'] else ''}{i['text']}"+(f"  (due {i['due']})" if i.get("due") else "") for i in rows) for k, rows in found.items() if rows)
