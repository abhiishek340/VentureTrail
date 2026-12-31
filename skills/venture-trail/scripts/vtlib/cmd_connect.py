"""Commands for connections to other programs and services."""
import argparse
import json
import sys
import time

from . import connect, evidence
from .commands import command, group, option
from .guides import pretty
from .values import require

group("connect", "Read from GitHub, a browser, Jira, mail, notes and more, through servers that others maintain")

PROOF = dict(live="tried out for real", listed="started and its tools listed, never used with an account", contract="checked against its published tools, never contacted with a key",
             documented="set up from its documentation, never tried with an account", untested="never tried with an account")


def home(args):
    return args.db.parent


def say(args, text, data):
    print(pretty(data) if args.json else text, flush=True)


def tell(args, name):
    """Say what will be started or contacted, before it happens. Not mixed into the output."""
    print(connect.announce(name, connect.get(home(args), name)), file=sys.stderr, flush=True)


def pairs(values, sign, what):
    out = {}
    for value in values or ():
        key, found, rest = value.partition(sign)
        require(found and key.strip(), f"Write {what}")
        out[key.strip()] = rest.strip()
    return out


@option("preset", nargs="?", help="show one in full")
@command("connect presets", "List the services that are ready to be added. Contacts nothing", offline=True)
def presets(ctx):
    a, known = ctx.args, connect.presets()
    if not a.preset:
        say(a, "\n".join(f"{k.ljust(16)} {p['title']}: {p['about']}" for k, p in known.items())+"\n\nMore about one: connect presets NAME. To add it: connect add NAME", known)
        return
    require(a.preset in known, f"There is no preset {a.preset}")
    p = known[a.preset]
    out = [f"{p['title']}: {p['about']}", f"{'Address' if 'url' in p else 'Program'}: {p['url'] if 'url' in p else ' '.join(p['program'])}", f"From: {p['source']} ({p['license']}, version {p['version']}, looked up {p['checked']})",
           f"To set up: {p['setup']}", p.get("note") or "", f"State of our tests: {PROOF[p['proof']]}. Tools: {p['list']}",
           f"May be read once you accept them: {', '.join(p['read'])}" if p["read"] is not None else "May be read once you accept them: tools the server marks as only reading",
           f"Never called: {', '.join(p['never'])}" if p["never"] else ""]
    say(a, "\n".join(o for o in out if o), p)


@option("--program", nargs=argparse.REMAINDER, metavar="PROGRAM", help="your own server with all it needs. Put this last, for example: connect add mine --program python3 server.py")
@option("--url", help="the address of your own server")
@option("--folder", help="for presets that work in one folder")
@option("--variable", action="append", metavar="OLD=NEW", help="use your own variable name instead of the one in the preset")
@option("--header", action="append", metavar="'NAME: VALUE'", help="for an address. Write a key as ${VARIABLE}")
@option("--env", action="append", metavar="NAME[=VALUE]", help="for a program. A name alone hands over that variable")
@option("--preset", help="the preset to use, when the name is your own")
@option("name")
@command("connect add", "Write down a connection. Contacts nothing", offline=True)
def add(ctx):
    a = ctx.args
    env = {k: v for e in a.env or () for k, v in [e.split("=", 1) if "=" in e else (e, "${%s}" % e)]}
    entry = connect.add(home(a), a.name, a.preset, a.program, a.url, env, pairs(a.header, ":", "--header 'NAME: VALUE'"), dict(folder=a.folder) if a.folder else None,
                        pairs(a.variable, "=", "--variable OLD=NEW"))
    missing = connect.lacking(entry)
    spec = connect.presets().get(entry.get("preset"), {})
    say(a, f"Added. Nothing was started.\n{connect.announce(a.name, entry)}"+(f"\nTo set up: {spec['setup']}" if spec else "")+(f"\nStill to set: {', '.join(missing)}" if missing else "")
        + f"\nNext: connect accept {a.name}", dict(entry, name=a.name, missing=missing))


@command("connect list", "Show every connection and how it stands. Contacts nothing", offline=True)
def list_(ctx):
    a, found = ctx.args, connect.health(home(ctx.args))
    say(a, "\n".join(f"{h['name'].ljust(16)} {h['state']}"+(f": {h['reason']}" if h["reason"] else "")+(f" ({h['when']})" if h["when"] else "")+f"\n{' '*17}{h['target']}\n{' '*17}{h['accepted']} tools accepted"
                     + (f". May change something with: {', '.join(h['allow'])}" if h["allow"] else ". Only reads") for h in found) or "No connections. See: connect presets", found)


@option("--timeout", type=float, default=120, help="seconds (default: %(default)s)")
@option("name")
@command("connect test", "Start or contact one server and say whether it works", offline=True)
def test(ctx):
    a = ctx.args
    tell(a, a.name)
    begun = time.monotonic()
    found = connect.look(home(a), a.name, a.timeout)
    say(a, f"{a.name} works: {found['server']['name']} {found['server']['version']}, {len(found['tools'])} tools, {time.monotonic()-begun:.1f} seconds.\n"
        "This shows that it answers and lists its tools. A key can still turn out to be wrong when a tool is called.", found)


MARK = dict(read="reads", write="may change something", never="never called")


def tools_text(found, full):
    out = []
    for t in found["tools"]:
        state = MARK[t["kind"]]+(", allowed with a code" if t["kind"] == "write" and t["allowed"] else "")+("" if t["standing"] == "accepted" else f", {'CHANGED since you accepted it' if t['standing'] == 'changed' else 'not accepted yet'}")
        out.append(f"{t['name']}({', '.join(t['takes'])})  [{state}]\n    {t['about'] if full or len(t['about']) <= 160 else t['about'][:157]+'...'}")
        out += ["    This description reads like an instruction to an assistant."] if evidence.find_orders(t["about"]) else []
    out += [f"No longer offered: {', '.join(found['gone'])}"] if found["gone"] else []
    return "\n".join(out)


@option("--timeout", type=float, default=120, help="seconds (default: %(default)s)")
@option("--full", action="store_true", help="whole descriptions")
@option("name")
@command("connect tools", "List what a server offers and what may be called", offline=True)
def tools(ctx):
    a = ctx.args
    tell(a, a.name)
    found = connect.look(home(a), a.name, a.timeout)
    say(a, tools_text(found, a.full), found)


@option("--timeout", type=float, default=120, help="seconds (default: %(default)s)")
@option("--code", help="the code shown with the list")
@option("name")
@command("connect accept", "Read the tools of a server and accept them as they are. Without --code it only shows them", offline=True)
def accept(ctx):
    a = ctx.args
    tell(a, a.name)
    found = connect.accept(home(a), a.name, a.code, a.timeout)
    reads = sum(t["kind"] == "read" for t in found["tools"])
    if found["accepted"]:
        say(a, f"Accepted {len(found['tools'])} tools. {reads} of them only read and can be called now. If the server changes one, it stays closed until you accept again.", found)
        return
    say(a, f"{tools_text(found, True)}\n\nThese texts come from the server. Accepting lets VentureTrail call the {reads} that read. The others stay closed.\nTo accept exactly this list:\n  connect accept {a.name} --code {found['code']}", found)


@option("--stop", action="store_true", help="take the permission back")
@option("tool")
@option("name")
@command("connect allow", "Permit one tool that may change something. Every call still needs its own code", offline=True)
def allow(ctx):
    a = ctx.args
    now = connect.allow(home(a), a.name, a.tool, not a.stop)
    say(a, f"{a.name} may now use, with a code for every call: {', '.join(now)}" if now else f"{a.name} only reads.", dict(name=a.name, allow=now))


def reading(tool, text):
    try:
        return tool, json.loads(text) if text else {}
    except ValueError as error:
        raise ValueError(f"The input for {tool} is not valid JSON: {error}") from None


@option("--hold", type=float, default=0, metavar="SECONDS", help="keep the server open this long afterwards, for a sign-in in the browser (at most 600)")
@option("--timeout", type=float, default=60, help="seconds for each answer (default: %(default)s)")
@option("--redact", action="store_true", help="with --save: take out what looks like a password or key")
@option("--save", action="store_true", help="keep the result as a source in this project")
@option("--code", help="the code shown for a call that may change something")
@option("--then", action="append", default=[], metavar="'TOOL {JSON}'", help="another call in the same session. May be given several times")
@option("--input", metavar="JSON", help="what the tool takes, or - to read it from standard input")
@option("tool")
@option("name")
@command("connect call", "Call a tool and print what comes back", writes=True)
def call(ctx):
    a, where = ctx.args, home(ctx.args)
    require(0 <= a.hold <= 600, "--hold takes 0 to 600 seconds")
    steps = [reading(a.tool, sys.stdin.read() if a.input == "-" else a.input)]+[reading(*(t.split(None, 1)+[""])[:2]) for t in a.then]
    tell(a, a.name)

    def wait(results):
        for r in results:
            print(evidence.redact(r["text"]), file=sys.stderr if a.json else sys.stdout, flush=True)
        print(f"Kept open for up to {a.hold:g} seconds. Press Control-C when you are done.", file=sys.stderr, flush=True)
        try:
            time.sleep(a.hold)
        except KeyboardInterrupt:
            pass
    done = connect.call(where, a.name, steps, a.code, a.timeout, hold=wait if a.hold else None)
    if not done["called"]:
        say(a, "Nothing was called. This may change something:\n"+"\n".join(f"  {s['tool']} {json.dumps(s['input'], indent=1, ensure_ascii=False)}" for s in done["steps"])
            + f"\nTo do exactly this, once, within {connect.CODE_MINUTES} minutes, repeat the command with:\n  --code {done['code']}", done)
        return None
    shown, notes = [dict(r, text=evidence.redact(r["text"])) for r in done["results"]], []
    for r in shown:
        notes += [f"{r['tool']}, line {n} reads like an instruction to an assistant. It is only text: {t}" for n, t in evidence.find_orders(r["text"])[:5]]
    failed = any(r["failed"] for r in shown)
    if not a.hold or a.json:
        say(a, "\n\n".join((f"{r['tool']} reports an error:\n" if r["failed"] else "")+r["text"] for r in shown), dict(done, results=shown, notes=notes))
    for text in notes+([f"Not called: {', '.join(done['skipped'])}"] if done["skipped"] else []):
        print(text, file=sys.stderr)
    if a.save and not failed:
        try:
            result, _ = connect.save(ctx.project, where, a.name, done["results"], a.redact)
        except ValueError as error:
            raise ValueError(f"The call was made, but its result was not saved. {error}") from None
        print(f"Saved as {result.record}.", file=sys.stderr)
    elif a.save:
        print("Nothing was saved, because the tool reports an error.", file=sys.stderr)
    return 1 if failed else None


@option("name")
@command("connect remove", "Forget a connection and what was accepted for it", offline=True)
def remove(ctx):
    connect.remove(home(ctx.args), ctx.args.name)
    say(ctx.args, f"Removed {ctx.args.name}. Programs that were downloaded and sign-ins they keep themselves are still on this computer.", dict(removed=ctx.args.name))
