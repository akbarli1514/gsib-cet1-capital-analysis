import math
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gsib_cet1.decompose import add_decomposition, decompose_ratio_change


def test_log_decomposition_identity():
    parts = decompose_ratio_change(120.0, 100.0, 1000.0, 900.0)
    expected = math.log(120 / 1000) - math.log(100 / 900)
    assert abs(parts["dlog_cet1_ratio"] - expected) < 1e-12
    assert abs(parts["decomposition_residual"]) < 1e-12
    reconstructed = parts["numerator_contribution"] + parts["denominator_contribution"]
    assert abs(reconstructed - parts["dlog_cet1_ratio"]) < 1e-12


def test_rwa_increase_reduces_ratio_if_capital_unchanged():
    parts = decompose_ratio_change(100.0, 100.0, 1100.0, 1000.0)
    assert parts["numerator_contribution"] == 0
    assert parts["denominator_contribution"] < 0
    assert parts["dlog_cet1_ratio"] < 0


def test_panel_decomposition_skips_nonconsecutive_years():
    panel = pd.DataFrame(
        [
            {"bank_id": "X", "year": 2018, "cet1_capital": 10.0, "rwa": 100.0},
            {"bank_id": "X", "year": 2020, "cet1_capital": 12.0, "rwa": 110.0},
        ]
    )
    out = add_decomposition(panel)
    assert out["dlog_cet1_ratio"].isna().all()
