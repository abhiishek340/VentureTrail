"""Reproduce card and license checks from local GitHub ZIPs. No extraction or code execution."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT/"skills/venture-trail"
LOCK = json.loads((PACK/"sources.json").read_text())


def check(test, message):
    if not test:
        raise SystemExit("Mismatch: "+message)


def verify(path):
    names = collections.defaultdict(set)
    for n, src in LOCK["sources"].items():
        with zipfile.ZipFile(path/(n+".zip")) as z:
            check(z.comment.decode()==src["commit"],n+" commit")
            prefix = z.namelist()[0].split("/")[0]+"/"
            files = [f for f in z.infolist() if not f.is_dir() and not stat.S_ISLNK(f.external_attr>>16)]
            check(len(files)==src["files"],n+" file count")
            skills = [f for f in files if f.filename.endswith("/SKILL.md")]
            check(len(skills)==src["skills"],n+" skill count")
            for f in skills:
                m = re.search(r'^name:\s*([^\n]+)',z.read(f).decode(errors="replace"),re.M)
                if m:
                    names[m[1].strip(" \"'").lower()].add(n)
            for dest, meta in LOCK["files"].items():
                if meta["source"] != n:
                    continue
                raw = z.read(prefix+meta["path"])
                check(hashlib.sha256(raw).hexdigest()==meta["original_sha256"],dest+" upstream hash")
                actual = (PACK/dest).read_bytes()
                check(hashlib.sha256(actual).hexdigest()==meta["sha256"],dest+" local hash")
                if meta["lines"]:
                    a,b = meta["lines"]
                    raw = b"".join(raw.splitlines(keepends=True)[a-1:b])
                    actual = actual.split(b"\n\n",1)[1]
                check(raw==actual,dest+" byte comparison")
            print("OK",n,src["commit"][:12])
    overlap = {k:sorted(v) for k,v in names.items() if len(v)>1}
    check(overlap==json.loads((ROOT/"docs/name-overlap.json").read_text()),"overlap")
    print(len(overlap),"shared names")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive_dir",type=Path)
    verify(p.parse_args().archive_dir)
