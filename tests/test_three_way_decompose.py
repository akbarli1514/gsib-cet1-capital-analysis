import math
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gsib_cet1.decompose import (  # noqa: E402
    add_three_way_decomposition,
    attribute_percentage_points,
    decompose_three_way_change,
    rwa_density,
    shapley_pp_attribution,
    three_way_decomposition_summary,
)

PANEL = ROOT / "data" / "processed" / "gsib_cet1_panel.csv"
THREE_WAY = ROOT / "data" / "processed" / "cet1_decomposition.csv"
SUMMARY = ROOT / "outputs" / "cet1_decomposition_summary.csv"
CHART = ROOT / "outputs" / "cet1_decomposition.png"


def test_rwa_density_is_rwa_over_assets():
    assert abs(rwa_density(500.0, 1000.0) - 0.5) < 1e-12
    assert math.isnan(rwa_density(500.0, 0.0))
    assert math.isnan(rwa_density(None, 1000.0))


def test_three_way_log_identity():
    parts = decompose_three_way_change(120.0, 100.0, 1100.0, 1000.0, 2200.0, 2000.0)
    expected = math.log((120.0 / 1100.0) / (100.0 / 1000.0))
    reconstructed = parts["capital_contrib"] + parts["exposure_contrib"] + parts["density_contrib"]
    assert abs(parts["delta_log_cet1_ratio"] - expected) < 1e-12
    assert abs(reconstructed - parts["delta_log_cet1_ratio"]) < 1e-12
    assert abs(parts["decomposition_residual"]) < 1e-12
    # density = RWA / assets, so d log RWA = d log assets + d log density
    assert abs(
        parts["delta_log_rwa"] - parts["delta_log_total_assets"] - parts["delta_log_rwa_density"]
    ) < 1e-12


def test_asset_growth_lowers_ratio_if_capital_and_density_unchanged():
    parts = decompose_three_way_change(100.0, 100.0, 1100.0, 1000.0, 2200.0, 2000.0)
    assert abs(parts["capital_contrib"]) < 1e-12
    assert parts["exposure_contrib"] < 0
    assert abs(parts["density_contrib"]) < 1e-12
    assert parts["delta_log_cet1_ratio"] < 0


def test_density_increase_lowers_ratio_if_capital_and_assets_unchanged():
    parts = decompose_three_way_change(100.0, 100.0, 1100.0, 1000.0, 2000.0, 2000.0)
    assert abs(parts["capital_contrib"]) < 1e-12
    assert abs(parts["exposure_contrib"]) < 1e-12
    assert parts["density_contrib"] < 0
    assert parts["delta_log_cet1_ratio"] < 0


def test_percentage_point_attribution_sums_to_ratio_change():
    parts = decompose_three_way_change(120.0, 100.0, 1100.0, 1000.0, 2200.0, 2000.0)
    total_pp = (
        parts["capital_contrib_pp"] + parts["exposure_contrib_pp"] + parts["density_contrib_pp"]
    )
    assert abs(total_pp - parts["delta_cet1_ratio_pp"]) < 1e-10
    assert abs(parts["pp_attribution_residual"]) < 1e-10
    assert parts["pp_attribution_method"] == "scale"
    scale = parts["delta_cet1_ratio_pp"] / parts["delta_log_cet1_ratio"]
    assert abs(parts["capital_contrib_pp"] - parts["capital_contrib"] * scale) < 1e-12


def test_shapley_used_when_log_ratio_change_is_zero():
    # Capital, assets and RWA all rise by 10%, so density and the CET1 ratio stay unchanged.
    parts = decompose_three_way_change(110.0, 100.0, 1100.0, 1000.0, 2200.0, 2000.0)
    assert abs(parts["delta_log_cet1_ratio"]) < 1e-12
    assert abs(parts["delta_cet1_ratio_pp"]) < 1e-10
    total_pp = (
        parts["capital_contrib_pp"] + parts["exposure_contrib_pp"] + parts["density_contrib_pp"]
    )
    assert abs(total_pp - parts["delta_cet1_ratio_pp"]) < 1e-10
    shapley = shapley_pp_attribution(110.0, 100.0, 2200.0, 2000.0, 1100.0 / 2200.0, 1000.0 / 2000.0)
    assert abs(shapley["capital"] + shapley["exposure"] + shapley["density"]) < 1e-10


def test_missing_and_nonpositive_inputs_stay_missing():
    missing_assets = decompose_three_way_change(120.0, 100.0, 1100.0, 1000.0, float("nan"), 2000.0)
    assert math.isnan(missing_assets["delta_log_cet1_ratio"])
    assert math.isnan(missing_assets["capital_contrib"])
    zero_rwa = decompose_three_way_change(120.0, 100.0, 0.0, 1000.0, 2200.0, 2000.0)
    assert math.isnan(zero_rwa["density_contrib"])
    negative_capital = decompose_three_way_change(-1.0, 100.0, 1100.0, 1000.0, 2200.0, 2000.0)
    assert math.isnan(negative_capital["capital_contrib_pp"])
    pp = attribute_percentage_points(
        float("nan"), 0.1, -0.1, 0.0, 0.0
    )
    assert math.isnan(pp["capital_contrib_pp"])


def test_panel_three_way_skips_gaps_and_missing_assets():
    panel = pd.DataFrame(
        [
            {
                "bank_id": "X",
                "bank_name": "X",
                "region": "US",
                "year": 2018,
                "cet1_capital": 10.0,
                "rwa": 100.0,
                "total_assets": 200.0,
            },
            {
                "bank_id": "X",
                "bank_name": "X",
                "region": "US",
                "year": 2020,
                "cet1_capital": 12.0,
                "rwa": 110.0,
                "total_assets": 210.0,
            },
            {
                "bank_id": "Y",
                "bank_name": "Y",
                "region": "EU",
                "year": 2018,
                "cet1_capital": 10.0,
                "rwa": 100.0,
                "total_assets": float("nan"),
            },
            {
                "bank_id": "Y",
                "bank_name": "Y",
                "region": "EU",
                "year": 2019,
                "cet1_capital": 11.0,
                "rwa": 105.0,
                "total_assets": 210.0,
            },
        ]
    )
    out = add_three_way_decomposition(panel)
    assert out["delta_log_cet1_ratio"].isna().all()
    summary = three_way_decomposition_summary(out)
    assert (summary["n_changes"] == 0).all()


def test_summary_windows_and_identity_on_synthetic_panel():
    rows = []
    capital = 100.0
    rwa = 1000.0
    assets = 2000.0
    for year in range(2015, 2026):
        rows.append(
            {
                "bank_id": "JPM",
                "bank_name": "JPMorgan Chase",
                "region": "US",
                "year": year,
                "cet1_capital": capital,
                "rwa": rwa,
                "total_assets": assets,
            }
        )
        capital *= 1.02
        rwa *= 1.01
        assets *= 1.015
    out = add_three_way_decomposition(pd.DataFrame(rows))
    usable = out.dropna(subset=["decomposition_residual"])
    assert len(usable) == 10
    reconstructed = usable["capital_contrib"] + usable["exposure_contrib"] + usable["density_contrib"]
    assert (reconstructed - usable["delta_log_cet1_ratio"]).abs().max() < 1e-12
    pp = usable["capital_contrib_pp"] + usable["exposure_contrib_pp"] + usable["density_contrib_pp"]
    assert (pp - usable["delta_cet1_ratio_pp"]).abs().max() < 1e-10
    summary = three_way_decomposition_summary(out)
    bank_full = summary[
        (summary["block"] == "bank")
        & (summary["bank_id"] == "JPM")
        & (summary["subperiod"] == "full_sample")
    ].iloc[0]
    assert int(bank_full["n_changes"]) == 10
    covid = summary[
        (summary["block"] == "bank")
        & (summary["bank_id"] == "JPM")
        & (summary["subperiod"] == "2020-2021")
    ].iloc[0]
    assert int(covid["n_changes"]) == 2
    assert set(summary["subperiod"]) == {"2016-2019", "2020-2021", "2022-2025", "full_sample"}


def test_from_processed_offline_rerun():
    if not PANEL.exists():
        pytest.skip("Processed panel has not been built yet")
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_analysis.py"), "--from-processed"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    assert THREE_WAY.exists()
    assert SUMMARY.exists()
    assert CHART.exists()
    decomp = pd.read_csv(THREE_WAY)
    usable = decomp.dropna(subset=["decomposition_residual"])
    assert len(usable) >= 80
    reconstructed = usable["capital_contrib"] + usable["exposure_contrib"] + usable["density_contrib"]
    assert (reconstructed - usable["delta_log_cet1_ratio"]).abs().max() < 1e-10
    pp = usable["capital_contrib_pp"] + usable["exposure_contrib_pp"] + usable["density_contrib_pp"]
    assert (pp - usable["delta_cet1_ratio_pp"]).abs().max() < 1e-8
    us = usable[usable["region"] == "US"]
    assert set(us["bank_id"]) == {"JPM", "BAC", "C", "GS", "MS", "WFC", "BK", "STT"}
    assert us["year"].min() == 2016
    assert us["year"].max() == 2025
    summary = pd.read_csv(SUMMARY)
    assert {"2016-2019", "2020-2021", "2022-2025", "full_sample"} <= set(summary["subperiod"])
