"""Run VentureTrail from a checkout."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent/"skills/venture-trail/scripts"))

from vtlib.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
