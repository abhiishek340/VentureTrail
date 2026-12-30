"""Build the release archive and its checksum in dist/.

    python3 tools/build_archive.py [output folder]

The same files always give the same bytes: names are sorted, dates are fixed and nothing is
compressed, because compressed bytes differ between zlib versions.
"""
import hashlib
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/venture-trail/scripts"))
from vtlib import __version__, evidence  # noqa: E402  pylint: disable=wrong-import-position

# Only what is named here is shipped. The build brief and its launcher are for maintainers.
PARTS = ["README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md", "LICENSE", "THIRD_PARTY.md", "vt.py", "demo.py", ".gitattributes", ".gitignore",
         "pyproject.toml", "sources.lock.json", ".github", "benchmarks", "catalog", "docs", "evaluation", "examples", "skills", "tests", "tools"]
NEVER = {"__pycache__", ".DS_Store", ".git", ".work", ".venturetrail", ".venv", "dist", "installed.json"}
KINDS = {".md", ".py", ".json", ".yml", ".html", ".js", ".css", ".svg", ".png", ".toml", ".jsonl", ".csv", ".woff2", ""}


def contents(root=ROOT):
    found = []
    for part in PARTS:
        path = root/part
        if not path.exists():
            raise SystemExit(f"{part} is missing")
        for item in [path] if path.is_file() else sorted(path.rglob("*")):
            name = item.relative_to(root)
            if NEVER & set(name.parts):
                continue
            if item.is_symlink():
                raise SystemExit(f"{name} is a link")
            if item.is_file():
                if item.suffix not in KINDS and not item.name.startswith("LICENSE"):
                    raise SystemExit(f"{name} is not a kind of file that is released")
                found.append(name.as_posix())
    return sorted(found)


def check_private(name, raw):
    """Stop on anything that looks like a key. Test files build such text from pieces."""
    if Path(name).suffix not in {".png", ".woff2"}:
        found = evidence.find_secrets(raw.decode("utf-8"))
        if found:
            raise SystemExit(f"{name} contains something that looks like a credential: {found}")


def build(out, root=ROOT):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    top = f"venturetrail-{__version__}"
    path = out/f"{top}.zip"
    names = contents(root)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        for name in names:
            raw = (root/name).read_bytes()
            check_private(name, raw)
            info = zipfile.ZipInfo(f"{top}/{name}", (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, raw)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    (out/f"{path.name}.sha256").write_text(f"{digest}  {path.name}\n", encoding="utf-8")
    return path, digest, len(names)


if __name__ == "__main__":
    made, code, count = build(sys.argv[1] if len(sys.argv) > 1 else ROOT/"dist")
    print(f"{made}\n{count} files, {made.stat().st_size:,} bytes\nsha256 {code}")
