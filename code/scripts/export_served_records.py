"""Write the served copies of the Mid-1 temperature records into code/artifacts/.

The copies keep every decision, probability, feature value and SHAP value and
only identifier text; see ``investify.served_records``. Run from code/:

    python scripts/export_served_records.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from investify.served_records import export  # noqa: E402


def main() -> int:
    for path in export(ROOT / "artifacts"):
        print(path.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
