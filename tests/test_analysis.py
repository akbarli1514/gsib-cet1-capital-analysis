import math
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gsib_cet1.analysis import lagged_profitability_regressions

PANEL = ROOT / "data" / "processed" / "gsib_cet1_panel.csv"

EXPECTED_MODELS = [
    "roe_on_lag1_cet1_ols",
    "roa_on_lag1_cet1_ols",
    "roe_on_lag1_cet1_bank_fe",
    "roa_on_lag1_cet1_bank_fe",
    "roe_on_lag1_cet1_bank_year_fe",
    "roa_on_lag1_cet1_bank_year_fe",
]
EXPECTED_COLUMNS = [
    "model",
    "formula",
    "n",
    "n_banks",
    "r_squared",
    "cet1_lag1_coef",
    "cet1_lag1_se_hc1",
    "cet1_lag1_pvalue_hc1",
    "cet1_lag1_se_cluster",
    "cet1_lag1_pvalue_cluster",
    "intercept",
]


def _synthetic_panel() -> pd.DataFrame:
    rows = []
    # Six banks with consecutive years so the lagged FE models can be estimated.
    for i, bank_id in enumerate(["A", "B", "C", "D", "E", "F"]):
        for year in range(2017, 2023):
            # Bank-year specific CET1 so the FE design matrix is full rank.
            cet1 = 0.11 + 0.003 * i + 0.0015 * (year - 2017) + 0.0007 * ((i + 1) * (year - 2016) % 5)
            rows.append(
                {
                    "bank_id": bank_id,
                    "year": year,
                    "cet1_ratio": cet1,
                    "roe": 0.08 + 0.01 * i - 0.05 * cet1 + 0.001 * (year - 2017),
                    "roa": 0.006 + 0.0004 * i - 0.004 * cet1,
                }
            )
    # Year gap: 2018 then 2020. 2018 CET1 must not be used as the 2020 lag.
    rows.extend(
        [
            {
                "bank_id": "GAP",
                "year": 2018,
                "cet1_ratio": 0.20,
                "roe": 0.12,
                "roa": 0.009,
            },
            {
                "bank_id": "GAP",
                "year": 2020,
                "cet1_ratio": 0.13,
                "roe": 0.09,
                "roa": 0.007,
            },
        ]
    )
    return pd.DataFrame(rows)


def _assert_finite_inference(out: pd.DataFrame) -> None:
    for col in [
        "r_squared",
        "cet1_lag1_coef",
        "cet1_lag1_se_hc1",
        "cet1_lag1_pvalue_hc1",
        "cet1_lag1_se_cluster",
        "cet1_lag1_pvalue_cluster",
        "intercept",
    ]:
        assert out[col].map(lambda x: math.isfinite(float(x))).all()
    assert (out["cet1_lag1_se_hc1"] > 0).all()
    assert (out["cet1_lag1_se_cluster"] > 0).all()
    assert ((out["cet1_lag1_pvalue_hc1"] >= 0) & (out["cet1_lag1_pvalue_hc1"] <= 1)).all()
    assert ((out["cet1_lag1_pvalue_cluster"] >= 0) & (out["cet1_lag1_pvalue_cluster"] <= 1)).all()


def test_lagged_regressions_do_not_bridge_year_gaps():
    panel = _synthetic_panel()
    out = lagged_profitability_regressions(panel)

    assert list(out["model"]) == EXPECTED_MODELS
    assert list(out.columns) == EXPECTED_COLUMNS
    # 6 banks x 5 lagged years. GAP 2020 is dropped because 2019 is missing.
    assert (out["n"] == 30).all()
    assert (out["n_banks"] == 6).all()
    _assert_finite_inference(out)

    bridged = panel.copy()
    bridged.loc[bridged["bank_id"] == "GAP", "year"] = [2018, 2019]
    bridged_out = lagged_profitability_regressions(bridged)
    assert (bridged_out["n"] == 31).all()
    assert (bridged_out["n_banks"] == 7).all()


def test_lagged_regressions_on_processed_panel():
    if not PANEL.exists():
        pytest.skip("Processed panel has not been built yet")
    panel = pd.read_csv(PANEL)
    out = lagged_profitability_regressions(panel)
    assert not out.empty
    assert list(out["model"]) == EXPECTED_MODELS
    assert list(out.columns) == EXPECTED_COLUMNS
    assert (out["n"] > 0).all()
    assert (out["n_banks"] > 1).all()
    _assert_finite_inference(out)
