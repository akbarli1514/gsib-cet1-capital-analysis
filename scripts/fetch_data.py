#!/usr/bin/env python3
"""Download source files and write the processed panel."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gsib_cet1.panel import build_panel  # noqa: E402


def main() -> None:
    panel = build_panel()
    print(panel.groupby(["region", "bank_id"])["year"].agg(["min", "max", "count"]))
    print("Wrote", len(panel), "panel rows")


if __name__ == "__main__":
    main()
