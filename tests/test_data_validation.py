import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

PANEL = ROOT / "data" / "processed" / "gsib_cet1_panel.csv"
DECOMP = ROOT / "data" / "processed" / "gsib_cet1_decomposition.csv"


@pytest.fixture(scope="module")
def panel():
    if not PANEL.exists():
        pytest.skip("Processed panel has not been built yet")
    return pd.read_csv(PANEL)


def test_panel_has_sources_and_core_fields(panel):
    required = [
        "bank_id",
        "year",
        "cet1_ratio",
        "cet1_capital",
        "rwa",
        "source",
        "source_url",
        "extraction_date",
    ]
    for col in required:
        assert col in panel.columns
        if col in {"cet1_capital", "rwa"}:
            assert panel[col].notna().mean() > 0.95
        else:
            assert panel[col].notna().all()
    assert panel["source_url"].str.startswith("http").all()


def test_cet1_ratio_matches_capital_over_rwa(panel):
    use = panel.dropna(subset=["cet1_capital", "rwa", "cet1_ratio"])
    computed = use["cet1_capital"] / use["rwa"]
    gap = (computed - use["cet1_ratio"]).abs()
    assert (gap < 1e-8).all()
    reported = use.dropna(subset=["cet1_ratio_reported"])
    reported_gap = (
        reported["cet1_capital"] / reported["rwa"] - reported["cet1_ratio_reported"]
    ).abs()
    # Published ratios are rounded; allow up to 50 bp against the tagged ratio.
    assert (reported_gap < 0.005).mean() > 0.9
    assert (use["cet1_ratio"] > 0.05).all()
    assert (use["cet1_ratio"] < 0.30).all()


def test_us_and_eu_banks_present(panel):
    ids = set(panel["bank_id"])
    for bank in ["JPM", "BAC", "C", "GS", "MS", "WFC", "BK", "STT", "BNP", "DB", "SAN"]:
        assert bank in ids


def test_decomposition_identity_on_processed_file():
    if not DECOMP.exists():
        pytest.skip("Decomposition file has not been built yet")
    decomp = pd.read_csv(DECOMP)
    use = decomp.dropna(subset=["decomposition_residual"])
    assert len(use) > 20
    assert use["decomposition_residual"].abs().max() < 1e-10
