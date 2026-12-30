#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ -f BUILD.md && -f vt.py && -f skills/venture-trail/sources.json ]] || { echo 'Incomplete VentureTrail kit.'; exit 1; }
[[ "$(uname -s)" == Darwin ]] || { echo 'Run this launcher on macOS.'; exit 1; }
for tool in git python3 caffeinate claude; do
  command -v "$tool" >/dev/null || { echo "Missing $tool. Install it before starting."; exit 1; }
done
python3 -c 'import sys;sys.exit(0 if sys.version_info >= (3,10) else "Python 3.10+ required")'
if [[ ! -e .git ]]; then
  if git rev-parse --show-toplevel >/dev/null 2>&1; then
    echo 'Move this folder outside the enclosing Git project before launching.'
    exit 1
  fi
  git init -b main
fi
[[ "$(cd "$(git rev-parse --show-toplevel)" && pwd -P)" == "$(pwd -P)" ]] || exit 1
git var GIT_AUTHOR_IDENT >/dev/null
git var GIT_COMMITTER_IDENT >/dev/null
settings='{"attribution":{"commit":"","pr":"","sessionUrl":false}}'
goal='/goal Read BUILD.md in this project. Execute the complete VentureTrail build starting with research and baseline tests. Resume from verified local progress when present. Continue until all release gates in BUILD.md are demonstrated by a clean-extraction test and a local release report, or until all independent work is complete and a genuine blocker is documented. Do not publish or invent results.'
exec caffeinate -i claude --permission-mode auto --settings "$settings" "$goal"
