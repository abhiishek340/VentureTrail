"""Copy the skill into a folder the person names, and take away exactly what was copied.

Nothing outside that one new folder is written. Host settings are never read or changed.
"""
import json
from pathlib import Path
import shutil
import tempfile

from . import catalog
from .guides import ROOT as PACK
from .values import require, sha

NAME = "venture-trail"
RECEIPT = "installed.json"
SHELF = ".catalog"
SKIP = {"__pycache__", ".DS_Store", RECEIPT}


def parts():
    """What an installed copy consists of: its place in the copy, the original and its hash."""
    out = {name: (PACK/name, digest) for name, digest in files(PACK).items()}
    if catalog.HOME and PACK not in catalog.HOME.parents:
        out.update({f"{SHELF}/{name}": (catalog.HOME/name, digest) for name, digest in files(catalog.HOME).items()})
    return out


def files(root):
    found = {}
    for path in sorted(root.rglob("*")):
        if SKIP & set(path.relative_to(root).parts):
            continue
        require(not path.is_symlink(), f"{path} is a link, which an installed skill never contains")
        if path.is_file():
            found[path.relative_to(root).as_posix()] = sha(path.read_bytes())
    return found


def place(folder):
    folder = Path(folder).expanduser()
    require(folder.name != NAME, f"Name the folder that holds skills. {NAME} is added inside it")
    return folder/NAME


def recorded(home):
    try:
        listed = json.loads((home/RECEIPT).read_text(encoding="utf-8"))["files"]
        require(isinstance(listed, dict) and all(isinstance(v, str) for v in listed.values()), "")
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError(f"{home} was not installed by this command, so it is left alone") from None
    for name in listed:
        parts = Path(name).parts
        require(parts and ".." not in parts and not Path(name).is_absolute(), f"{home/RECEIPT} lists a file outside the skill")
    return listed


def changed(home):
    """Files that no longer match what was installed, including new ones."""
    before, now = recorded(home), files(home)
    return sorted(k for k in before.keys() | now.keys() if before.get(k) != now.get(k) and k in now)


def install(folder, update=False):
    home = place(folder)
    require(not home.is_symlink(), f"{home} is a link. Choose a real folder")
    if home.exists():
        edited = changed(home)
        require(update, f"{home} exists already. Use --update to replace the copy this command installed")
        require(not edited, f"These files were edited after installation, so nothing was replaced: {', '.join(edited)}")
    else:
        require(not update, f"There is no copy at {home} to update")
    home.parent.mkdir(parents=True, exist_ok=True)
    source = parts()
    listed = {name: digest for name, (_, digest) in source.items()}
    with tempfile.TemporaryDirectory(prefix=".venture-trail-", dir=home.parent) as work:
        fresh, old = Path(work)/"new", Path(work)/"old"
        for name, (path, _) in source.items():
            (fresh/name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, fresh/name)
        require(files(fresh) == listed, "The copy does not match the original, so nothing was installed")
        (fresh/RECEIPT).write_text(json.dumps(dict(skill=NAME, files=listed), indent=1)+"\n", encoding="utf-8")
        if home.exists():
            home.rename(old)
        try:
            fresh.rename(home)
        except OSError:
            if old.exists():
                old.rename(home)
            raise
    return dict(home=str(home), files=len(listed))


def remove(folder):
    """Edited and added files stay, and are named."""
    home = place(folder)
    require(home.is_dir() and not home.is_symlink(), f"There is no installed copy at {home}")
    listed, kept = recorded(home), changed(home)
    for name in listed:
        if name not in kept:
            (home/name).unlink(missing_ok=True)
    (home/RECEIPT).unlink()
    for cache in list(home.rglob("__pycache__")):
        shutil.rmtree(cache)
    for path in sorted(home.rglob("*"), reverse=True):
        if path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    if not any(home.iterdir()):
        home.rmdir()
    return dict(home=str(home), removed=len(listed)-len(kept), kept=kept)
