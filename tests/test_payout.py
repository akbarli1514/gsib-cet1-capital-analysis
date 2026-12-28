import math
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gsib_cet1.payout import (  # noqa: E402
    build_payout_panel,
    cet1_ratio_change,
    payout_analysis_table,
    payout_ratio,
    rwa_log_growth,
)


def test_payout_ratio_adds_dividends_and_buybacks():
    ratio = payout_ratio(20.0, 30.0, 100.0)
    assert abs(ratio - 0.5) < 1e-12


def test_payout_ratio_missing_when_net_income_not_positive():
    assert math.isnan(payout_ratio(10.0, 5.0, 0.0))
    assert math.isnan(payout_ratio(10.0, 5.0, -4.0))
    assert math.isnan(payout_ratio(10.0, 5.0, float("nan")))


def test_rwa_log_growth_and_cet1_change():
    growth = rwa_log_growth(110.0, 100.0)
    assert abs(growth - math.log(1.1)) < 1e-12
    assert abs(cet1_ratio_change(0.13, 0.12) - 0.01) < 1e-12
    assert math.isnan(rwa_log_growth(110.0, 0.0))


def _synthetic_panel_and_payouts() -> tuple[pd.DataFrame, pd.DataFrame]:
    panel_rows = []
    payout_rows = []
    for i, bank_id in enumerate(["A", "B", "C", "D"]):
        rwa = 1000.0 + 50.0 * i
        cet1 = 0.12 + 0.005 * i
        for year in range(2018, 2022):
            rwa *= 1.03 + 0.01 * ((i + year) % 3)
            cet1 += 0.001 * ((i + 2 * year) % 4) - 0.001
            ni = 80.0 + 5.0 * i + (year - 2018)
            panel_rows.append(
                {
                    "bank_id": bank_id,
                    "bank_name": bank_id,
                    "region": "US",
                    "year": year,
                    "cet1_ratio": cet1,
                    "rwa": rwa,
                    "net_income": ni,
                }
            )
            payout_rows.append(
                {
                    "bank_id": bank_id,
                    "year": year,
                    "common_dividends": 10.0 + i + 0.5 * (year - 2018),
                    "common_buybacks": 20.0 + 2.0 * i + (year - 2018),
                }
            )
    # Year gap: 2018 then 2020. The 2020 change must stay missing.
    panel_rows.extend(
        [
            {
                "bank_id": "GAP",
                "bank_name": "GAP",
                "region": "US",
                "year": 2018,
                "cet1_ratio": 0.11,
                "rwa": 500.0,
                "net_income": 40.0,
            },
            {
                "bank_id": "GAP",
                "bank_name": "GAP",
                "region": "US",
                "year": 2020,
                "cet1_ratio": 0.12,
                "rwa": 520.0,
                "net_income": 42.0,
            },
        ]
    )
    payout_rows.extend(
        [
            {"bank_id": "GAP", "year": 2018, "common_dividends": 8.0, "common_buybacks": 4.0},
            {"bank_id": "GAP", "year": 2020, "common_dividends": 9.0, "common_buybacks": 5.0},
        ]
    )
    # EU row should be ignored by the US payout panel.
    panel_rows.append(
        {
            "bank_id": "BNP",
            "bank_name": "BNP",
            "region": "EU",
            "year": 2019,
            "cet1_ratio": 0.12,
            "rwa": 800.0,
            "net_income": 50.0,
        }
    )
    return pd.DataFrame(panel_rows), pd.DataFrame(payout_rows)


def test_build_payout_panel_computes_ratio_and_skips_year_gaps():
    panel, payouts = _synthetic_panel_and_payouts()
    out = build_payout_panel(panel, payouts)
    assert set(out["bank_id"]) == {"A", "B", "C", "D", "GAP"}
    a2019 = out[(out["bank_id"] == "A") & (out["year"] == 2019)].iloc[0]
    expected_ratio = (10.5 + 21.0) / 81.0
    assert abs(a2019["payout_ratio"] - expected_ratio) < 1e-12
    a2018 = out[(out["bank_id"] == "A") & (out["year"] == 2018)].iloc[0]
    assert math.isnan(a2018["dlog_rwa"])
    assert math.isnan(a2018["delta_cet1_ratio"])
    expected_growth = math.log(a2019["rwa"]) - math.log(a2018["rwa"])
    assert abs(a2019["dlog_rwa"] - expected_growth) < 1e-12
    gap_2020 = out[(out["bank_id"] == "GAP") & (out["year"] == 2020)].iloc[0]
    assert math.isnan(gap_2020["dlog_rwa"])
    assert math.isnan(gap_2020["delta_cet1_ratio"])


def test_payout_analysis_table_has_summary_and_ols():
    panel, payouts = _synthetic_panel_and_payouts()
    payout_panel = build_payout_panel(panel, payouts)
    table = payout_analysis_table(payout_panel)
    assert set(table["block"]) >= {"overall", "bank", "ols"}
    overall = table[table["block"] == "overall"].iloc[0]
    # Four banks x three consecutive changes. GAP is dropped.
    assert int(overall["n"]) == 12
    assert int(overall["n_banks"]) == 4
    ols = table[table["block"] == "ols"]
    assert set(ols["model"]) == {"ols_pooled", "ols_bank_fe"}
    assert (ols["n"] == 12).all()
