import math
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gsib_cet1.rwa_composition import (  # noqa: E402
    add_change_attribution,
    add_composition_fields,
    change_contribution,
    component_share,
    extract_eba_rwa_composition,
    irb_share_of_credit,
)

PROCESSED = ROOT / "data" / "processed" / "eba_rwa_composition.csv"
OUTPUT = ROOT / "outputs" / "eba_rwa_composition.csv"
CHART = ROOT / "outputs" / "eba_rwa_composition.png"
RAW_2025 = ROOT / "data" / "raw" / "eba" / "tr_oth_2025.csv"
RAW_2016 = ROOT / "data" / "raw" / "eba" / "tr_oth_2016.csv"


def test_component_share_and_missing_values():
    assert abs(component_share(80.0, 100.0) - 0.8) < 1e-12
    assert math.isnan(component_share(80.0, 0.0))
    assert math.isnan(component_share(None, 100.0))
    assert math.isnan(component_share(80.0, None))


def test_irb_share_of_credit_and_missing_values():
    assert abs(irb_share_of_credit(60.0, 100.0) - 0.6) < 1e-12
    assert math.isnan(irb_share_of_credit(60.0, 0.0))
    assert math.isnan(irb_share_of_credit(None, 100.0))
    assert math.isnan(irb_share_of_credit(60.0, float("nan")))


def test_change_contribution_is_delta_over_prior_total():
    assert abs(change_contribution(120.0, 100.0, 200.0) - 0.1) < 1e-12
    assert math.isnan(change_contribution(120.0, 100.0, 0.0))
    assert math.isnan(change_contribution(None, 100.0, 200.0))
    assert math.isnan(change_contribution(120.0, None, 200.0))


def test_component_shares_sum_to_one_when_all_present():
    panel = pd.DataFrame(
        [
            {
                "rwa_total": 100.0,
                "rwa_credit": 80.0,
                "rwa_cva": 2.0,
                "rwa_market": 5.0,
                "rwa_operational": 12.0,
                "rwa_other": 1.0,
                "rwa_credit_excl_ccr_sec": 70.0,
                "rwa_credit_sa": 20.0,
                "rwa_credit_firb": 10.0,
                "rwa_credit_airb": 35.0,
                "rwa_credit_equity_irb": 5.0,
            }
        ]
    )
    out = add_composition_fields(panel)
    assert abs(out.loc[0, "share_sum"] - 1.0) < 1e-12
    assert abs(out.loc[0, "rwa_credit_irb"] - 50.0) < 1e-12
    assert abs(out.loc[0, "irb_share_of_credit_rwa"] - (50.0 / 70.0)) < 1e-12
    assert abs(out.loc[0, "sa_share_of_credit_rwa"] - (20.0 / 70.0)) < 1e-12


def test_missing_component_leaves_share_sum_empty():
    panel = pd.DataFrame(
        [
            {
                "rwa_total": 100.0,
                "rwa_credit": 80.0,
                "rwa_cva": 2.0,
                "rwa_market": 5.0,
                "rwa_operational": 12.0,
                "rwa_other": None,
                "rwa_credit_excl_ccr_sec": 70.0,
                "rwa_credit_sa": None,
                "rwa_credit_firb": 10.0,
                "rwa_credit_airb": 35.0,
                "rwa_credit_equity_irb": 5.0,
            }
        ]
    )
    out = add_composition_fields(panel)
    assert math.isnan(out.loc[0, "share_other"])
    assert pd.isna(out.loc[0, "share_sum"])
    assert math.isnan(out.loc[0, "rwa_credit_irb"]) is False
    assert math.isnan(out.loc[0, "sa_share_of_credit_rwa"])
    assert math.isnan(out.loc[0, "irb_share_of_credit_rwa"]) is False


def test_sa_irb_split_stays_empty_when_not_reported():
    panel = pd.DataFrame(
        [
            {
                "rwa_total": 100.0,
                "rwa_credit": 85.0,
                "rwa_cva": 1.0,
                "rwa_market": 4.0,
                "rwa_operational": 9.0,
                "rwa_other": 1.0,
                "rwa_credit_excl_ccr_sec": None,
                "rwa_credit_sa": None,
                "rwa_credit_firb": None,
                "rwa_credit_airb": None,
                "rwa_credit_equity_irb": None,
            }
        ]
    )
    out = add_composition_fields(panel)
    assert abs(out.loc[0, "share_sum"] - 1.0) < 1e-12
    assert math.isnan(out.loc[0, "rwa_credit_irb"])
    assert math.isnan(out.loc[0, "irb_share_of_credit_rwa"])
    assert math.isnan(out.loc[0, "sa_share_of_credit_rwa"])


def test_attribution_sums_to_total_rwa_change():
    panel = pd.DataFrame(
        [
            {
                "bank_id": "BNP",
                "year": 2023,
                "rwa_total": 200.0,
                "rwa_credit": 160.0,
                "rwa_cva": 4.0,
                "rwa_market": 10.0,
                "rwa_operational": 24.0,
                "rwa_other": 2.0,
            },
            {
                "bank_id": "BNP",
                "year": 2024,
                "rwa_total": 220.0,
                "rwa_credit": 170.0,
                "rwa_cva": 5.0,
                "rwa_market": 12.0,
                "rwa_operational": 30.0,
                "rwa_other": 3.0,
            },
        ]
    )
    out = add_change_attribution(panel)
    row = out[out["year"] == 2024].iloc[0]
    assert abs(row["pct_change_rwa_total"] - 0.10) < 1e-12
    assert abs(row["contrib_credit"] - 0.05) < 1e-12
    assert abs(row["contrib_cva"] - 0.005) < 1e-12
    assert abs(row["contrib_market"] - 0.01) < 1e-12
    assert abs(row["contrib_operational"] - 0.03) < 1e-12
    assert abs(row["contrib_other"] - 0.005) < 1e-12
    assert abs(row["attribution_sum"] - row["pct_change_rwa_total"]) < 1e-12
    assert abs(row["attribution_residual"]) < 1e-12
    first = out[out["year"] == 2023].iloc[0]
    assert pd.isna(first["pct_change_rwa_total"])


def test_attribution_skips_year_gaps_and_missing_components():
    panel = pd.DataFrame(
        [
            {
                "bank_id": "STAN",
                "year": 2016,
                "rwa_total": 100.0,
                "rwa_credit": 80.0,
                "rwa_cva": 2.0,
                "rwa_market": 8.0,
                "rwa_operational": 9.0,
                "rwa_other": 1.0,
            },
            {
                "bank_id": "STAN",
                "year": 2018,
                "rwa_total": 110.0,
                "rwa_credit": 88.0,
                "rwa_cva": 2.0,
                "rwa_market": 9.0,
                "rwa_operational": 10.0,
                "rwa_other": 1.0,
            },
            {
                "bank_id": "STAN",
                "year": 2019,
                "rwa_total": 120.0,
                "rwa_credit": 90.0,
                "rwa_cva": None,
                "rwa_market": 10.0,
                "rwa_operational": 12.0,
                "rwa_other": 1.0,
            },
        ]
    )
    out = add_change_attribution(panel)
    gap = out[out["year"] == 2018].iloc[0]
    assert pd.isna(gap["pct_change_rwa_total"])
    missing = out[out["year"] == 2019].iloc[0]
    assert abs(missing["pct_change_rwa_total"] - (10.0 / 110.0)) < 1e-12
    assert math.isnan(missing["contrib_cva"])
    assert pd.isna(missing["attribution_sum"])
    assert pd.isna(missing["attribution_residual"])


def test_extract_from_cached_eba_files_if_present():
    if not RAW_2025.exists() or not RAW_2016.exists():
        pytest.skip("EBA tr_oth.csv files are not cached")
    files = {
        year: ROOT / "data" / "raw" / "eba" / f"tr_oth_{year}.csv"
        for year in range(2016, 2026)
    }
    if not all(path.exists() for path in files.values()):
        pytest.skip("Not all EBA tr_oth.csv files are cached")
    panel = extract_eba_rwa_composition(files)
    assert panel["bank_id"].nunique() >= 3
    complete = panel.dropna(subset=["share_sum"])
    assert len(complete) > 20
    assert (complete["share_sum"] - 1.0).abs().max() < 1e-6
    early = panel[panel["year"] <= 2017]
    assert early["irb_share_of_credit_rwa"].isna().all()
    assert early["rwa_credit_sa"].isna().all()
    later = panel[panel["year"] >= 2018]
    assert later["irb_share_of_credit_rwa"].notna().all()
    attrib = panel.dropna(subset=["attribution_residual"])
    assert len(attrib) > 20
    assert attrib["attribution_residual"].abs().max() < 1e-8
    bnp = panel[(panel["bank_id"] == "BNP") & (panel["year"] == 2024)].iloc[0]
    # BNP Paribas 2024 RWA OV1 total, from the 2025 exercise file, is EUR 762,247 million.
    assert abs(float(bnp["rwa_total"]) - 762_246_994_584.75) < 1.0
    assert bnp["template"] == "rwa_ov1"
    stan_2015 = panel[(panel["bank_id"] == "STAN") & (panel["year"] == 2015)]
    assert stan_2015.empty


def test_processed_rwa_composition_file_has_sources_and_identities():
    if not PROCESSED.exists() or not OUTPUT.exists():
        pytest.skip("EBA RWA composition files have not been built yet")
    processed = pd.read_csv(PROCESSED)
    output = pd.read_csv(OUTPUT)
    required = [
        "bank_id",
        "year",
        "rwa_total",
        "rwa_credit",
        "share_credit",
        "share_sum",
        "irb_share_of_credit_rwa",
        "contrib_credit",
        "attribution_residual",
        "source",
        "source_url",
        "extraction_date",
    ]
    for col in required:
        assert col in processed.columns
        assert col in output.columns
    assert processed["source_url"].str.startswith("http").all()
    assert processed["extraction_date"].notna().all()
    assert set(processed["region"]) <= {"EU", "UK"}
    assert processed["bank_id"].nunique() >= 3
    complete = processed.dropna(subset=["share_sum"])
    assert (complete["share_sum"] - 1.0).abs().max() < 1e-6
    attrib = processed.dropna(subset=["attribution_residual"])
    assert attrib["attribution_residual"].abs().max() < 1e-8
    early = processed[processed["year"] <= 2017]
    assert early["irb_share_of_credit_rwa"].isna().all()
    uk = processed[processed["region"] == "UK"]
    assert uk["year"].max() <= 2019
    assert CHART.exists()
