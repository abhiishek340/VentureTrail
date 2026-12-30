"""The list of terminal commands. Each area registers its own. A name of two words, such as "skills list", is a group."""

COMMANDS = {}


def command(name, summary, writes=False, offline=False):
    """Register a subcommand. `offline` commands never open a database."""
    def register(run):
        COMMANDS[name] = dict(run=run, help=summary, writes=writes, offline=offline, options=[])
        return run
    return register


def option(*names, **settings):
    def attach(run):
        spec = next(c for c in COMMANDS.values() if c["run"] is run)
        spec["options"].append((names, settings))
        return run
    return attach


GROUPS = {}


def group(name, summary):
    """Describe a group, for the top-level help."""
    GROUPS[name] = summary


def build(top):
    """Add every command to an argument parser."""
    sub = top.add_subparsers(dest="cmd", required=True, metavar="COMMAND")
    inner = {}
    for name, spec in COMMANDS.items():
        parent, _, last = name.rpartition(" ")
        if parent and parent not in inner:
            home = sub.add_parser(parent, help=GROUPS[parent], description=GROUPS[parent])
            inner[parent] = home.add_subparsers(dest="action", required=True, metavar="ACTION")
        part = (inner[parent] if parent else sub).add_parser(last, help=spec["help"], description=spec["help"])
        part.set_defaults(command=name)
        for names, settings in spec["options"]:
            part.add_argument(*names, **settings)
