#!/usr/bin/env python3
"""Reproduce the G-SIB CET1 tables and charts from public source files."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gsib_cet1.analysis import (  # noqa: E402
    bank_window_summary,
    decomposition_summary,
    lagged_profitability_regressions,
    profitability_regressions,
    sample_summary,
)
from gsib_cet1.config import OUTPUT_DIR, PROCESSED_DIR  # noqa: E402
from gsib_cet1.decompose import add_decomposition  # noqa: E402
from gsib_cet1.panel import build_panel  # noqa: E402
from gsib_cet1.plots import (  # noqa: E402
    plot_cet1_roe,
    plot_cet1_trajectory,
    plot_decomposition,
    plot_payout_vs_rwa,
)
from gsib_cet1.payout import build_payout_panel, payout_analysis_table  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--from-processed",
        action="store_true",
        help="Load data/processed/gsib_cet1_panel.csv instead of rebuilding the panel.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    panel_path = PROCESSED_DIR / "gsib_cet1_panel.csv"
    payout_path = PROCESSED_DIR / "us_payouts.csv"
    if args.from_processed:
        if not panel_path.exists():
            raise FileNotFoundError(f"Processed panel not found: {panel_path}")
        if not payout_path.exists():
            raise FileNotFoundError(f"Processed payout file not found: {payout_path}")
        panel = pd.read_csv(panel_path)
        payouts = pd.read_csv(payout_path)
    else:
        panel = build_panel()
        panel.to_csv(panel_path, index=False)
        payouts = pd.read_csv(payout_path)

    decomp = add_decomposition(panel)
    summary = sample_summary(panel)
    banks = bank_window_summary(panel)
    decomp_sum = decomposition_summary(decomp)
    regs = profitability_regressions(panel)
    lagged_regs = lagged_profitability_regressions(panel)
    payout_panel = build_payout_panel(panel, payouts)
    payout_table = payout_analysis_table(payout_panel)

    if not args.from_processed:
        decomp.to_csv(PROCESSED_DIR / "gsib_cet1_decomposition.csv", index=False)
    summary.to_csv(OUTPUT_DIR / "sample_summary.csv", index=False)
    banks.to_csv(OUTPUT_DIR / "bank_window_summary.csv", index=False)
    decomp_sum.to_csv(OUTPUT_DIR / "decomposition_summary.csv", index=False)
    regs.to_csv(OUTPUT_DIR / "profitability_regressions.csv", index=False)
    lagged_regs.to_csv(OUTPUT_DIR / "profitability_lagged_robustness.csv", index=False)
    payout_table.to_csv(OUTPUT_DIR / "payout_vs_rwa.csv", index=False)

    plot_cet1_trajectory(panel)
    plot_decomposition(decomp)
    plot_cet1_roe(panel)
    plot_payout_vs_rwa(payout_panel)

    print("Panel rows:", len(panel))
    print("Banks:", panel["bank_id"].nunique())
    print("Years:", int(panel["year"].min()), "-", int(panel["year"].max()))
    print(banks.to_string(index=False))
    print(decomp_sum.to_string(index=False))
    print(regs.to_string(index=False))
    print(lagged_regs.to_string(index=False))
    print(payout_table.to_string(index=False))


if __name__ == "__main__":
    main()
