#!/usr/bin/env python3
"""Reproduce the G-SIB CET1 tables and charts from public source files."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gsib_cet1.analysis import (  # noqa: E402
    bank_window_summary,
    decomposition_summary,
    profitability_regressions,
    sample_summary,
)
from gsib_cet1.config import OUTPUT_DIR, PROCESSED_DIR  # noqa: E402
from gsib_cet1.decompose import add_decomposition  # noqa: E402
from gsib_cet1.panel import build_panel  # noqa: E402
from gsib_cet1.plots import plot_cet1_roe, plot_cet1_trajectory, plot_decomposition  # noqa: E402


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    panel = build_panel()
    decomp = add_decomposition(panel)
    summary = sample_summary(panel)
    banks = bank_window_summary(panel)
    decomp_sum = decomposition_summary(decomp)
    regs = profitability_regressions(panel)

    panel.to_csv(PROCESSED_DIR / "gsib_cet1_panel.csv", index=False)
    decomp.to_csv(PROCESSED_DIR / "gsib_cet1_decomposition.csv", index=False)
    summary.to_csv(OUTPUT_DIR / "sample_summary.csv", index=False)
    banks.to_csv(OUTPUT_DIR / "bank_window_summary.csv", index=False)
    decomp_sum.to_csv(OUTPUT_DIR / "decomposition_summary.csv", index=False)
    regs.to_csv(OUTPUT_DIR / "profitability_regressions.csv", index=False)

    plot_cet1_trajectory(panel)
    plot_decomposition(decomp)
    plot_cet1_roe(panel)

    print("Panel rows:", len(panel))
    print("Banks:", panel["bank_id"].nunique())
    print("Years:", int(panel["year"].min()), "-", int(panel["year"].max()))
    print(banks.to_string(index=False))
    print(decomp_sum.to_string(index=False))
    print(regs.to_string(index=False))


if __name__ == "__main__":
    main()
