"""Build an installable package with nothing but the standard library, so `pip install .` works offline.

This is a build backend (PEP 517). pip calls it because pyproject.toml names it. The wheel holds one package,
`venturetrail`, with the engine, the web page, the guides and the skill catalog laid out as in the repository.
"""
import base64
import hashlib
import io
from pathlib import Path
import re
import sys
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
START = '''"""VentureTrail, installed as a package."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent/"skills/venture-trail/scripts"))


def main():
    from vtlib.cli import main as run
    return run()
'''
SKIP = {"__pycache__", ".DS_Store", "installed.json"}


def version():
    return re.search(r'"([^"]+)"', (ROOT/"skills/venture-trail/scripts/vtlib/__init__.py").read_text(encoding="utf-8").split("__version__", 1)[1])[1]


def shipped():
    """Every file of the installed package, as (name in the wheel, bytes)."""
    yield "venturetrail/__init__.py", START.encode()
    yield "venturetrail/__main__.py", b"import sys\n\nfrom . import main\n\nsys.exit(main())\n"
    for part in ("skills/venture-trail", "catalog"):
        for path in sorted((ROOT/part).rglob("*")):
            name = path.relative_to(ROOT)
            if path.is_file() and not path.is_symlink() and not SKIP & set(name.parts) and name.as_posix() not in ("catalog/selection.jsonl", "catalog/edits.jsonl"):
                yield f"venturetrail/{name.as_posix()}", path.read_bytes()
    yield "venturetrail/THIRD_PARTY.md", (ROOT/"THIRD_PARTY.md").read_bytes()


def metadata():
    return (f"Metadata-Version: 2.4\nName: venturetrail\nVersion: {version()}\nSummary: Evidence, decisions, memory and skills for founders and software teams. Works offline.\n"
            "Requires-Python: >=3.9\nLicense-Expression: MIT\nLicense-File: LICENSE\nLicense-File: THIRD_PARTY.md\nDescription-Content-Type: text/markdown\n\n"+(ROOT/"README.md").read_text(encoding="utf-8"))


def build_wheel(folder, config_settings=None, metadata_directory=None):  # pylint: disable=unused-argument
    name, info = f"venturetrail-{version()}", f"venturetrail-{version()}.dist-info"
    files = list(shipped())+[(f"{info}/METADATA", metadata().encode()), (f"{info}/WHEEL", b"Wheel-Version: 1.0\nGenerator: venturetrail\nRoot-Is-Purelib: true\nTag: py3-none-any\n"),
                             (f"{info}/entry_points.txt", b"[console_scripts]\nvt = venturetrail:main\nventuretrail = venturetrail:main\n"),
                             (f"{info}/licenses/LICENSE", (ROOT/"LICENSE").read_bytes()), (f"{info}/licenses/THIRD_PARTY.md", (ROOT/"THIRD_PARTY.md").read_bytes())]
    record = "".join(f"{n},sha256={base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b'=').decode()},{len(raw)}\n" for n, raw in files)
    files.append((f"{info}/RECORD", (record+f"{info}/RECORD,,\n").encode()))
    path = Path(folder)/f"{name}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, raw in files:
            entry = zipfile.ZipInfo(n, (1980, 1, 1, 0, 0, 0))
            entry.external_attr, entry.compress_type = 0o100644 << 16, zipfile.ZIP_DEFLATED
            z.writestr(entry, raw)
    return path.name


def build_sdist(folder, config_settings=None):  # pylint: disable=unused-argument
    sys.path.insert(0, str(ROOT/"tools"))
    import build_archive  # pylint: disable=import-outside-toplevel
    top = f"venturetrail-{version()}"
    with tarfile.open(Path(folder)/f"{top}.tar.gz", "w:gz", format=tarfile.PAX_FORMAT) as tar:
        for name, raw in [(n, (ROOT/n).read_bytes()) for n in build_archive.contents()]+[("PKG-INFO", metadata().encode())]:
            entry = tarfile.TarInfo(f"{top}/{name}")
            entry.size, entry.mode = len(raw), 0o644
            tar.addfile(entry, io.BytesIO(raw))
    return f"{top}.tar.gz"


if __name__ == "__main__":
    (ROOT/"dist").mkdir(exist_ok=True)
    print(ROOT/"dist"/build_wheel(ROOT/"dist"))
