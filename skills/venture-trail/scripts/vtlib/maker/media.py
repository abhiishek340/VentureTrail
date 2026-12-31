"""Transcripts and pictures from recordings. Reads .vtt and .srt files; yt-dlp and ffmpeg are used only if they are installed.

The caption cleaner, the test for a looping transcript, the words that point to problems and the frame settings come from makerskills:
  Repository: https://github.com/coreyhaines31/makerskills  Commit: d1ca17e61d017b2c68570e7b5261546efcda88d2
  File: skills/watch-video/SKILL.md
  MIT License. Copyright (c) 2026 Corey Haines. The full text is in licenses/makerskills/LICENSE.
Changed for VentureTrail: real repeats are kept, times stay with the text, frames are limited, no logins or browser cookies.
"""
import html
import math
from pathlib import Path
import re
import subprocess
import tempfile

from . import program
from ..values import require

HOT = r"bug|broken|doesn't work|does not work|not working|error|glitch|stuck|failing|fails|should change|fix|confusing|confused|janky"
SMALL = set("""a about after again all also an and any are as at be because been but by can could did do does don't for from get go going got had has have he her here him his how i i'm if in into is it it's its just know like
look make me more my no not now of ok okay on one or our out really right said say see she so some something that that's the their them then there these they thing things think this to too up us very want was we well were what
when where which who will with would yeah yes you your""".split())


def secs(t):
    return sum(float(p)*m for p, m in zip(reversed(t.replace(",", ".").split(":")), (1, 60, 3600)))


def clock(x):
    x = int(x)
    return f"{x//3600}:{x % 3600//60:02}:{x % 60:02}" if x >= 3600 else f"{x//60}:{x % 60:02}"


def cues(text):
    """Every caption as (start, end, lines). Works for .vtt and .srt."""
    out = []
    for block in re.split(r"\n{2,}", text.replace("\r\n", "\n")):
        rows = block.strip("\n").splitlines()
        at = next((i for i, l in enumerate(rows) if re.match(r"\s*(?:\d+:)?\d{1,2}:\d{2}[.,]\d{1,3}\s*-->\s*(?:\d+:)?\d{1,2}:\d{2}[.,]\d{1,3}", l)), None)
        if at is None:
            continue
        start, end = (secs(t.split()[0]) for t in rows[at].split("-->"))
        said = [re.sub(r"<v(?:\.[^\s>]*)?\s+([^>]+)>", r"\1: ", r) for r in rows[at+1:]]
        said = [" ".join(html.unescape(re.sub(r"<[^>]*>|\{\\[^}]*\}", "", r)).split()) for r in said]
        out.append((start, end, [s for s in said if s]))
    require(out, "There are no captions with times in this file. Give a .vtt or .srt file")
    return out


def rolls(found):
    """Automatic captions show each line twice while they scroll. In such a file repeats mean nothing."""
    pairs = [(a[2], b[2]) for a, b in zip(found, found[1:]) if a[2] and b[2]]
    return bool(pairs) and sum(a[-1] == b[0] and len(b) > 1 for a, b in pairs) > len(pairs)/4


def said(found):
    """What was said as (start, end, text), with scrolling repeats taken out."""
    rolling, out, last = rolls(found), [], None
    for start, end, rows in found:
        fresh = [r for r in rows if r != last] if rolling else rows
        if fresh:
            out.append((start, end, " ".join(fresh)))
            last = fresh[-1]
    return out


def loops(lines, most=8):
    """Stretches where one caption repeats. A speech program that got stuck looks like a finished transcript."""
    out, i = [], 0
    while i < len(lines):
        j = i
        while j+1 < len(lines) and lines[j+1][2] == lines[i][2]:
            j += 1
        if j-i+1 >= most:
            out.append(dict(start=clock(lines[i][0]), end=clock(lines[j][1]), text=lines[i][2][:60], times=j-i+1))
        i = j+1
    return out


def paragraphs(lines, gap=2, long=500):
    """Readable paragraphs with the time each one starts. A new one begins after a pause or, once it is long, at a full stop."""
    out = []
    for start, end, text in lines:
        new = not out or start-out[-1][1] > gap or len(out[-1][2]) > long and re.search(r"[.!?]$", out[-1][2]) or len(out[-1][2]) > 3*long
        if new:
            out.append([start, end, text])
        else:
            out[-1][1:] = [end, out[-1][2]+" "+text]
    return [tuple(p) for p in out]


def moments(lines, words=None, pad=20):
    """Windows around words that matter, joined when they touch."""
    pattern = re.compile(r"(?i)\b(?:"+("|".join(re.escape(w) for w in words) if words else HOT)+r")\b")
    out = []
    for start, end, text in lines:
        hits = [h.lower() for h in pattern.findall(text)]
        if not hits:
            continue
        if out and start-pad <= out[-1]["to"]:
            out[-1].update(to=end+pad, words=sorted(set(out[-1]["words"]+hits)), text=out[-1]["text"]+" "+text)
        else:
            out.append({"from": max(0, start-pad), "to": end+pad, "at": start, "words": sorted(set(hits)), "text": text})
    return out


def parts(lines, minutes=5):
    """Equal stretches, each with the words that set it apart from the rest."""
    count = {}
    for start, _, text in lines:
        bag = count.setdefault(int(start//(minutes*60)), {})
        for w in re.findall(r"[^\W\d_][\w'-]{3,}", text.lower()):
            if w not in SMALL:
                bag[w] = bag.get(w, 0)+1
    out = []
    for n, bag in sorted(count.items()):
        rank = sorted(bag, key=lambda w: (-bag[w]*math.log(1+len(count)/sum(w in b for b in count.values())), w))
        out.append(dict(start=clock(n*minutes*60), words=rank[:6]))
    return out


def chapters(text):
    """Chapters as people write them in a description: a time, then a name."""
    out = []
    for line in text.split("\n"):
        m = re.match(r"\s*[-*\u2022(\[]?\s*((?:\d{1,2}:)?\d{1,2}:\d{2})[)\]]?\s*[-\u2013\u2014:.|]*\s*(\S.*)", line)
        if m and "-->" not in line:
            out.append((secs(m[1]), m[2].strip()))
    return out if len(out) > 1 and out == sorted(out, key=lambda c: c[0]) else []


def transcript(text, title="Transcript", named=()):
    """A Markdown transcript with times, and warnings about the captions."""
    lines = said(cues(text))
    stuck, out, named = loops(lines), [f"# {title}", ""], list(named)
    for start, _, words in paragraphs(lines):
        while named and named[0][0] <= start+1:
            out += [f"## {named.pop(0)[1]}", ""]
        out += [f"[{clock(start)}] {words}", ""]
    warnings = [f"The same caption repeats {l['times']} times from {l['start']} to {l['end']}: {l['text']!r}. The speech program probably got stuck. Make the transcript again before you rely on it" for l in stuck]
    holes = [(a[1], b[0]) for a, b in zip(lines, lines[1:]) if b[0]-a[1] > 60]
    warnings += [f"Nothing was written down from {clock(a)} to {clock(b)}" for a, b in holes[:5]]
    return dict(text="\n".join(out), lines=lines, length=clock(lines[-1][1]), words=sum(len(l[2].split()) for l in lines), warnings=warnings)


def run(call, wait, what):
    try:
        done = subprocess.run(call, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, universal_newlines=True, errors="replace", timeout=wait, check=False)
    except subprocess.TimeoutExpired:
        raise ValueError(f"{what} took longer than {wait} seconds and was stopped") from None
    require(done.returncode == 0, f"{what} failed: {(done.stderr.strip().splitlines() or ['no reason given'])[-1][:200]}")
    return done.stdout


def fetch(url, language="en"):
    """The public captions of one video through yt-dlp. No login, no cookies, no video download. Returns (title, captions, chapters)."""
    require(re.fullmatch(r"https://[^\s\"'<>\\]+", url), "Give the https address of one video")
    require(re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*", language), "The language is a code such as en or pt-BR")
    tool = program("yt-dlp", "read captions from a web address")
    with tempfile.TemporaryDirectory() as folder:
        run([tool, "--ignore-config", "--no-playlist", "--no-cookies", "--skip-download", "--write-sub", "--write-auto-sub", "--sub-langs", f"{language},{language}-orig", "--sub-format", "vtt", "--write-info-json",
             "--max-filesize", "20M", "-o", f"{folder}/clip.%(ext)s", "--", url], 120, "yt-dlp")
        files = sorted(Path(folder).glob("clip*.vtt"), key=lambda p: len(p.name))
        require(files, f"This video has no public captions in {language}. Try --language, or save the captions as a file yourself")
        info = {}
        for p in Path(folder).glob("clip*.info.json"):
            import json
            info = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        named = [(float(c.get("start_time") or 0), str(c.get("title"))) for c in info.get("chapters") or () if isinstance(c, dict)]
        return str(info.get("title") or "Transcript")[:200], files[0].read_text(encoding="utf-8", errors="replace"), named or chapters(str(info.get("description") or ""))


def frames(video, folder, times=None, every=None, scenes=False, most=60):
    """Pictures from a video file: at given times, every so many seconds, or where the picture changes."""
    video, folder = Path(video), Path(folder)
    require(video.is_file(), f"There is no video {video}")
    require(not folder.exists() or folder.is_dir() and not any(folder.iterdir()), f"{folder} is not empty. Choose a new folder")
    require(sum((bool(times), every is not None, bool(scenes))) == 1, "Say when: --at TIMES, --every SECONDS or --scenes")
    require(1 <= most <= 500, "Take 1 to 500 pictures")
    tool, name = program("ffmpeg", "take pictures from a video"), str(video.resolve())
    folder.mkdir(parents=True, exist_ok=True)
    quiet = [tool, "-nostdin", "-hide_banner", "-loglevel", "error", "-protocol_whitelist", "file"]
    if times:
        require(len(times) <= most, f"{len(times)} times are more than {most}. Raise --most or choose fewer")
        for t in times:
            run(quiet+["-ss", f"{t:.3f}", "-i", name, "-frames:v", "1", "-vf", "scale='min(1280,iw)':-2", "-q:v", "3", str(folder/f"at-{int(t):06}.jpg")], 60, "ffmpeg")
    else:
        require(scenes or every > 0, "--every is a number of seconds above 0")
        pick = "select='gt(scene,0.3)'" if scenes else f"fps=1/{every:g}"
        known = subprocess.run([tool, "-hide_banner", "-h", "full"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=30, check=False).stdout
        run(quiet+["-i", name, "-vf", pick+",scale='min(1280,iw)':-2", "-fps_mode" if b"-fps_mode" in known else "-vsync", "vfr", "-frames:v", str(most), "-q:v", "3", str(folder/"frame-%04d.jpg")], 300, "ffmpeg")
    return sorted(folder.glob("*.jpg"))
