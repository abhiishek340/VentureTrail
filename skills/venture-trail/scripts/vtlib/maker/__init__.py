"""Working helpers behind the skills that came from coreyhaines31/makerskills.

Each module is one helper. Code or tables taken from that repository carry its notice at the top of the file.
"""
import datetime as dt
import json
from pathlib import Path
import shutil

from ..values import require

HERE = Path(__file__).resolve().parent


def table(name):
    """A data file of this package."""
    return json.loads((HERE/name).read_text(encoding="utf-8"))


def program(name, why):
    """The path of an optional program, or a plain sentence about what is missing."""
    found = shutil.which(name)
    require(found, f"{name} is not installed. It is needed to {why}. Everything else here works without it")
    return found


def day(value, what="The date"):
    """A date from YYYY-MM-DD, or from a longer time stamp."""
    try:
        return dt.date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        raise ValueError(f"{what} {value!r} is not a date. Write it as 2026-03-01") from None


def write_new(path, data, replace=False):
    """Write a file. An existing one stays unless the person asked to replace it."""
    path = Path(path)
    require(replace or not path.exists(), f"{path} exists already. Choose another name, or add --replace")
    require(path.parent.is_dir(), f"There is no folder {path.parent}")
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return path
