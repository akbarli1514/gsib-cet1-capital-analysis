import math
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gsib_cet1.decompose import (  # noqa: E402
    add_leverage_exposure_decomposition,
    decompose_three_way_change,
    overlapping_driver_comparison,
)
from gsib_cet1.leverage import extract_leverage_year_rows  # noqa: E402

PANEL = ROOT / "data" / "processed" / "gsib_cet1_panel.csv"
LEVERAGE = ROOT / "data" / "processed" / "us_leverage_exposure.csv"
DECOMP = ROOT / "data" / "processed" / "cet1_leverage_decomposition.csv"
SUMMARY = ROOT / "outputs" / "cet1_leverage_decomposition_summary.csv"
COMPARE = ROOT / "outputs" / "cet1_leverage_vs_assets_summary.csv"
CHART = ROOT / "outputs" / "cet1_leverage_vs_assets.png"
JPM_2025 = ROOT / "data" / "raw" / "sec" / "JPM_2025-12-31_jpm-20251231_htm.xml"


def test_leverage_identity_matches_three_way_formula():
    parts = decompose_three_way_change(120.0, 100.0, 1100.0, 1000.0, 2600.0, 2400.0)
    reconstructed = parts["capital_contrib"] + parts["exposure_contrib"] + parts["density_contrib"]
    assert abs(reconstructed - parts["delta_log_cet1_ratio"]) < 1e-12
    assert abs(parts["decomposition_residual"]) < 1e-12
    density_t = 1100.0 / 2600.0
    density_lag = 1000.0 / 2400.0
    assert abs(parts["rwa_density_t"] - density_t) < 1e-12
    assert abs(parts["delta_log_rwa_density"] - (math.log(density_t) - math.log(density_lag))) < 1e-12


def test_panel_leverage_decomposition_identity_on_synthetic_data():
    panel_rows = []
    leverage_rows = []
    capital = 100.0
    rwa = 1000.0
    assets = 2000.0
    exposure = 2500.0
    for year in range(2018, 2022):
        panel_rows.append(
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
        leverage_rows.append(
            {
                "bank_id": "JPM",
                "year": year,
                "leverage_exposure": exposure,
            }
        )
        capital *= 1.02
        rwa *= 1.01
        assets *= 1.015
        exposure *= 1.02
    out = add_leverage_exposure_decomposition(pd.DataFrame(panel_rows), pd.DataFrame(leverage_rows))
    usable = out.dropna(subset=["decomposition_residual"])
    assert len(usable) == 3
    reconstructed = usable["capital_contrib"] + usable["exposure_contrib"] + usable["density_contrib"]
    assert (reconstructed - usable["delta_log_cet1_ratio"]).abs().max() < 1e-12
    pp = usable["capital_contrib_pp"] + usable["exposure_contrib_pp"] + usable["density_contrib_pp"]
    assert (pp - usable["delta_cet1_ratio_pp"]).abs().max() < 1e-10


def test_processed_leverage_file_has_sources_and_jpm_2025_cross_check():
    if not LEVERAGE.exists() or not PANEL.exists():
        pytest.skip("Processed leverage extract has not been built yet")
    leverage = pd.read_csv(LEVERAGE)
    panel = pd.read_csv(PANEL)
    required = [
        "bank_id",
        "year",
        "leverage_exposure",
        "source",
        "source_url",
        "extraction_date",
    ]
    for col in required:
        assert col in leverage.columns
    tagged = leverage.dropna(subset=["leverage_exposure"])
    assert tagged["source_url"].str.startswith("http").all()
    assert tagged["extraction_date"].notna().all()
    assert set(tagged["bank_id"]) <= {"JPM", "BAC", "C", "GS", "MS", "WFC", "BK", "STT"}
    assert "STT" not in set(tagged["bank_id"])
    jpm = tagged[(tagged["bank_id"] == "JPM") & (tagged["year"] == 2025)].iloc[0]
    # JPMorgan Chase 2025 Form 10-K prints total leverage exposure of USD 5,302,001 million
    # and an SLR of 5.8 percent.
    assert abs(float(jpm["leverage_exposure"]) - 5_302_001_000_000) < 1.0
    assert abs(float(jpm["supplementary_leverage_ratio"]) - 0.058) < 1e-12
    assets = panel[(panel["bank_id"] == "JPM") & (panel["year"] == 2025)]["total_assets"].iloc[0]
    assert float(jpm["leverage_exposure"]) > float(assets)


def test_tagged_slr_reconciles_with_tier1_over_exposure():
    if not LEVERAGE.exists():
        pytest.skip("Processed leverage extract has not been built yet")
    leverage = pd.read_csv(LEVERAGE)
    use = leverage.dropna(subset=["leverage_exposure", "tier1_capital", "supplementary_leverage_ratio"])
    assert len(use) >= 50
    implied = use["tier1_capital"] / use["leverage_exposure"]
    gap = (implied - use["supplementary_leverage_ratio"]).abs()
    # Published SLRs are rounded; allow 10 basis points.
    assert (gap < 0.001).all()
    assert use["slr_reconciliation_gap"].abs().max() < 0.001


def test_exposure_assets_sanity_on_processed_data():
    if not LEVERAGE.exists():
        pytest.skip("Processed leverage extract has not been built yet")
    leverage = pd.read_csv(LEVERAGE)
    use = leverage.dropna(subset=["leverage_exposure", "total_assets"])
    assert (use["leverage_exposure"] > 0).all()
    ratio = use["leverage_exposure"] / use["total_assets"]
    # Keep a wide band so a subsidiary fact or a units error would fail.
    assert (ratio > 0.5).all()
    assert (ratio < 2.0).all()
    # Non-custody banks other than Bank of America in 2020 have exposure above year-end assets.
    ordinary = use[~use["bank_id"].isin(["BK", "STT"])]
    ordinary = ordinary[~((ordinary["bank_id"] == "BAC") & (ordinary["year"] == 2020))]
    assert (ordinary["leverage_exposure"] > ordinary["total_assets"]).all()
    # BNY Mellon is a custody bank. Its tagged SLR exposure sits below year-end assets.
    bk = use[use["bank_id"] == "BK"]
    assert len(bk) >= 7
    assert (bk["leverage_exposure"] < bk["total_assets"]).all()


def test_processed_leverage_decomposition_identity_and_outputs():
    if not DECOMP.exists() or not SUMMARY.exists() or not COMPARE.exists():
        pytest.skip("Leverage decomposition outputs have not been built yet")
    decomp = pd.read_csv(DECOMP)
    usable = decomp.dropna(subset=["decomposition_residual"])
    assert len(usable) >= 40
    reconstructed = usable["capital_contrib"] + usable["exposure_contrib"] + usable["density_contrib"]
    assert (reconstructed - usable["delta_log_cet1_ratio"]).abs().max() < 1e-10
    pp = usable["capital_contrib_pp"] + usable["exposure_contrib_pp"] + usable["density_contrib_pp"]
    assert (pp - usable["delta_cet1_ratio_pp"]).abs().max() < 1e-8
    assert set(usable["bank_id"]) == {"JPM", "BAC", "C", "GS", "MS", "WFC", "BK"}
    summary = pd.read_csv(SUMMARY)
    assert {"2016-2019", "2020-2021", "2022-2025", "full_sample"} <= set(summary["subperiod"])
    compare = pd.read_csv(COMPARE)
    assert set(compare["decomposition_basis"]) == {"total_assets_overlap", "leverage_exposure"}
    assert compare["n_changes"].nunique() == 1
    assert CHART.exists()


def test_jpm_2025_instance_tags_total_leverage_exposure():
    if not JPM_2025.exists():
        pytest.skip("JPMorgan 2025 10-K instance is not cached")
    bank = {
        "bank_id": "JPM",
        "name": "JPMorgan Chase",
        "country": "US",
        "region": "US",
    }
    rows = extract_leverage_year_rows(
        JPM_2025,
        bank,
        "https://www.sec.gov/Archives/edgar/data/0000019617/000162828026008131/jpm-20251231_htm.xml",
        "2025-12-31",
    )
    by_year = {row["year"]: row for row in rows}
    rec = by_year[2025]
    assert rec["leverage_exposure_tag"] == "TotalLeverageExposure"
    assert abs(rec["leverage_exposure"] - 5_302_001_000_000) < 1.0
    assert abs(rec["supplementary_leverage_ratio"] - 0.058) < 1e-12
    assert abs(rec["implied_slr"] - rec["supplementary_leverage_ratio"]) < 0.001


def test_overlap_comparison_uses_the_same_changes():
    asset = pd.DataFrame(
        [
            {
                "bank_id": "JPM",
                "year": 2019,
                "capital_contrib_pp": 0.2,
                "exposure_contrib_pp": -0.3,
                "density_contrib_pp": 0.1,
                "delta_cet1_ratio_pp": 0.0,
                "delta_log_cet1_ratio": 0.0,
                "capital_contrib": 0.02,
                "exposure_contrib": -0.03,
                "density_contrib": 0.01,
                "decomposition_residual": 0.0,
            },
            {
                "bank_id": "JPM",
                "year": 2020,
                "capital_contrib_pp": 0.4,
                "exposure_contrib_pp": -0.5,
                "density_contrib_pp": 0.2,
                "delta_cet1_ratio_pp": 0.1,
                "delta_log_cet1_ratio": 0.01,
                "capital_contrib": 0.03,
                "exposure_contrib": -0.04,
                "density_contrib": 0.02,
                "decomposition_residual": 0.0,
            },
        ]
    )
    leverage = asset.copy()
    leverage.loc[leverage["year"] == 2020, "exposure_contrib_pp"] = -0.1
    leverage.loc[leverage["year"] == 2020, "density_contrib_pp"] = -0.2
    compare = overlapping_driver_comparison(asset, leverage)
    assert list(compare["n_changes"]) == [2, 2]
