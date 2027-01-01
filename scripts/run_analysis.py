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
from gsib_cet1.decompose import (  # noqa: E402
    add_decomposition,
    add_leverage_exposure_decomposition,
    add_three_way_decomposition,
    leverage_exposure_decomposition_summary,
    overlapping_driver_comparison,
    three_way_decomposition_summary,
)
from gsib_cet1.leverage import build_us_leverage_panel, load_us_leverage_exposure  # noqa: E402
from gsib_cet1.output_floor import (  # noqa: E402
    build_us_rwa_approach_panel,
    load_us_rwa_approach_panel,
    write_output_floor_results,
)
from gsib_cet1.panel import build_panel  # noqa: E402
from gsib_cet1.plots import (  # noqa: E402
    plot_advanced_vs_standardized_rwa,
    plot_cet1_roe,
    plot_cet1_trajectory,
    plot_decomposition,
    plot_eba_rwa_composition,
    plot_leverage_vs_assets_decomposition,
    plot_payout_vs_rwa,
    plot_three_way_decomposition,
)
from gsib_cet1.rwa_composition import (  # noqa: E402
    build_rwa_composition_panel,
    load_eba_rwa_composition,
    write_rwa_composition_results,
)
from gsib_cet1.payout import build_payout_panel, payout_analysis_table  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--from-processed",
        action="store_true",
        help=(
            "Load data/processed/gsib_cet1_panel.csv, us_payouts.csv, "
            "us_leverage_exposure.csv, us_advanced_standardized_rwa.csv "
            "and eba_rwa_composition.csv instead of rebuilding from SEC and "
            "EBA source files."
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    panel_path = PROCESSED_DIR / "gsib_cet1_panel.csv"
    payout_path = PROCESSED_DIR / "us_payouts.csv"
    leverage_path = PROCESSED_DIR / "us_leverage_exposure.csv"
    rwa_approach_path = PROCESSED_DIR / "us_advanced_standardized_rwa.csv"
    rwa_composition_path = PROCESSED_DIR / "eba_rwa_composition.csv"
    if args.from_processed:
        if not panel_path.exists():
            raise FileNotFoundError(f"Processed panel not found: {panel_path}")
        if not payout_path.exists():
            raise FileNotFoundError(f"Processed payout file not found: {payout_path}")
        if not leverage_path.exists():
            raise FileNotFoundError(f"Processed leverage file not found: {leverage_path}")
        if not rwa_approach_path.exists():
            raise FileNotFoundError(
                f"Processed Advanced vs Standardized RWA file not found: {rwa_approach_path}"
            )
        if not rwa_composition_path.exists():
            raise FileNotFoundError(
                f"Processed EBA RWA composition file not found: {rwa_composition_path}"
            )
        panel = pd.read_csv(panel_path)
        payouts = pd.read_csv(payout_path)
        leverage = load_us_leverage_exposure(panel)
        rwa_approaches = load_us_rwa_approach_panel()
        rwa_composition = load_eba_rwa_composition()
    else:
        panel = build_panel()
        panel.to_csv(panel_path, index=False)
        payouts = pd.read_csv(payout_path)
        leverage = build_us_leverage_panel(panel, refresh=True)
        rwa_approaches = build_us_rwa_approach_panel(refresh=True)
        rwa_composition = build_rwa_composition_panel(refresh=True)

    decomp = add_decomposition(panel)
    three_way = add_three_way_decomposition(panel)
    leverage_decomp = add_leverage_exposure_decomposition(panel, leverage)
    summary = sample_summary(panel)
    banks = bank_window_summary(panel)
    decomp_sum = decomposition_summary(decomp)
    three_way_sum = three_way_decomposition_summary(three_way)
    leverage_sum = leverage_exposure_decomposition_summary(leverage_decomp)
    driver_compare = overlapping_driver_comparison(three_way, leverage_decomp)
    regs = profitability_regressions(panel)
    lagged_regs = lagged_profitability_regressions(panel)
    payout_panel = build_payout_panel(panel, payouts)
    payout_table = payout_analysis_table(payout_panel)

    if not args.from_processed:
        decomp.to_csv(PROCESSED_DIR / "gsib_cet1_decomposition.csv", index=False)
    # The three-way file is derived from the panel, so --from-processed rebuilds
    # it offline from gsib_cet1_panel.csv without calling SEC or EBA.
    three_way.to_csv(PROCESSED_DIR / "cet1_decomposition.csv", index=False)
    leverage_decomp.to_csv(PROCESSED_DIR / "cet1_leverage_decomposition.csv", index=False)
    summary.to_csv(OUTPUT_DIR / "sample_summary.csv", index=False)
    banks.to_csv(OUTPUT_DIR / "bank_window_summary.csv", index=False)
    decomp_sum.to_csv(OUTPUT_DIR / "decomposition_summary.csv", index=False)
    three_way_sum.to_csv(OUTPUT_DIR / "cet1_decomposition_summary.csv", index=False)
    leverage_sum.to_csv(OUTPUT_DIR / "cet1_leverage_decomposition_summary.csv", index=False)
    driver_compare.to_csv(OUTPUT_DIR / "cet1_leverage_vs_assets_summary.csv", index=False)
    regs.to_csv(OUTPUT_DIR / "profitability_regressions.csv", index=False)
    lagged_regs.to_csv(OUTPUT_DIR / "profitability_lagged_robustness.csv", index=False)
    payout_table.to_csv(OUTPUT_DIR / "payout_vs_rwa.csv", index=False)
    rwa_approach_table = write_output_floor_results(rwa_approaches)
    rwa_composition = write_rwa_composition_results(rwa_composition)

    plot_cet1_trajectory(panel)
    plot_decomposition(decomp)
    plot_three_way_decomposition(three_way)
    plot_leverage_vs_assets_decomposition(driver_compare)
    plot_cet1_roe(panel)
    plot_payout_vs_rwa(payout_panel)
    plot_advanced_vs_standardized_rwa(rwa_approach_table)
    plot_eba_rwa_composition(rwa_composition)

    print("Panel rows:", len(panel))
    print("Banks:", panel["bank_id"].nunique())
    print("Years:", int(panel["year"].min()), "-", int(panel["year"].max()))
    print(banks.to_string(index=False))
    print(decomp_sum.to_string(index=False))
    usable = three_way.dropna(subset=["decomposition_residual"])
    print("Three-way changes:", len(usable))
    print(
        "Max abs three-way residual:",
        float(usable["decomposition_residual"].abs().max()) if len(usable) else float("nan"),
    )
    print(three_way_sum[three_way_sum["block"].isin(["region", "all"])].to_string(index=False))
    usable_lev = leverage_decomp.dropna(subset=["decomposition_residual"])
    print("Leverage-exposure changes:", len(usable_lev))
    print(
        "Max abs leverage-exposure residual:",
        float(usable_lev["decomposition_residual"].abs().max()) if len(usable_lev) else float("nan"),
    )
    print(driver_compare.to_string(index=False))
    print(leverage_sum[leverage_sum["block"].isin(["region", "all"])].to_string(index=False))
    print(regs.to_string(index=False))
    print(lagged_regs.to_string(index=False))
    print(payout_table.to_string(index=False))
    print("Advanced vs Standardized RWA bank-years:", len(rwa_approach_table))
    print("Banks with both RWA approaches:", rwa_approach_table["bank_id"].nunique())
    if len(rwa_approach_table):
        ratio = rwa_approach_table["rwa_advanced_over_standardized"]
        print(
            "Advanced/Standardized RWA ratio min/median/max:",
            float(ratio.min()),
            float(ratio.median()),
            float(ratio.max()),
        )
        print(
            "72.5% floor binds against Advanced RWA:",
            int(rwa_approach_table["floor_72_5_binds"].sum()),
            "of",
            len(rwa_approach_table),
        )
        print(
            rwa_approach_table[
                [
                    "bank_id",
                    "year",
                    "rwa_advanced",
                    "rwa_standardized",
                    "rwa_advanced_over_standardized",
                    "binding_approach",
                    "floor_72_5_binds",
                ]
            ].to_string(index=False)
        )
    print("EBA RWA composition bank-years:", len(rwa_composition))
    print("Banks with a risk-type split:", rwa_composition.loc[rwa_composition["share_sum"].notna(), "bank_id"].nunique())
    latest = (
        rwa_composition.dropna(subset=["share_credit"])
        .sort_values("year")
        .groupby("bank_id", as_index=False)
        .tail(1)
        .sort_values(["region", "bank_id"])
    )
    print(
        latest[
            [
                "bank_id",
                "year",
                "share_credit",
                "share_cva",
                "share_market",
                "share_operational",
                "share_other",
                "irb_share_of_credit_rwa",
            ]
        ].to_string(index=False)
    )
    attrib = rwa_composition.dropna(subset=["attribution_residual"])
    if len(attrib):
        print("RWA change attributions:", len(attrib))
        print("Max abs attribution residual:", float(attrib["attribution_residual"].abs().max()))
        print(
            "Mean credit / market / operational contribution:",
            float(attrib["contrib_credit"].mean()),
            float(attrib["contrib_market"].mean()),
            float(attrib["contrib_operational"].mean()),
        )


if __name__ == "__main__":
    main()
