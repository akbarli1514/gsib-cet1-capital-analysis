import math
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gsib_cet1.output_floor import (  # noqa: E402
    BASEL_III_OUTPUT_FLOOR,
    add_output_floor_fields,
    advanced_over_standardized,
    collins_binding_approach,
    collins_binding_rwa,
    extract_approach_year_rows,
    floor_binds_against_advanced,
    hypothetical_floor_rwa,
)

PROCESSED = ROOT / "data" / "processed" / "us_advanced_standardized_rwa.csv"
OUTPUT = ROOT / "outputs" / "advanced_vs_standardized_rwa.csv"
CHART = ROOT / "outputs" / "advanced_vs_standardized_rwa.png"
JPM_2025 = ROOT / "data" / "raw" / "sec" / "JPM_2025-12-31_jpm-20251231_htm.xml"


def test_advanced_over_standardized_ratio():
    assert abs(advanced_over_standardized(80.0, 100.0) - 0.8) < 1e-12
    assert math.isnan(advanced_over_standardized(80.0, 0.0))
    assert math.isnan(advanced_over_standardized(None, 100.0))


def test_collins_binding_uses_the_higher_rwa():
    assert collins_binding_approach(90.0, 100.0) == "standardized"
    assert collins_binding_approach(110.0, 100.0) == "advanced"
    assert collins_binding_approach(100.0, 100.0) == "equal"
    assert collins_binding_rwa(90.0, 100.0) == 100.0
    assert collins_binding_rwa(110.0, 100.0) == 110.0
    assert collins_binding_approach(None, 100.0) is None


def test_hypothetical_72_5_floor_arithmetic_and_binding_flag():
    # Advanced is already above 72.5% of Standardized, so the floor does not bind.
    assert abs(hypothetical_floor_rwa(80.0, 100.0) - 80.0) < 1e-12
    assert floor_binds_against_advanced(80.0, 100.0) is False
    # Advanced is below 72.5% of Standardized, so the floor binds.
    assert abs(hypothetical_floor_rwa(70.0, 100.0) - 72.5) < 1e-12
    assert floor_binds_against_advanced(70.0, 100.0) is True
    # Equality does not raise Advanced RWA.
    assert abs(hypothetical_floor_rwa(72.5, 100.0) - 72.5) < 1e-12
    assert floor_binds_against_advanced(72.5, 100.0) is False
    assert BASEL_III_OUTPUT_FLOOR == 0.725
    assert math.isnan(hypothetical_floor_rwa(80.0, None))
    assert floor_binds_against_advanced(80.0, None) is None


def test_output_floor_fields_on_synthetic_panel():
    panel = pd.DataFrame(
        [
            {"rwa_advanced": 80.0, "rwa_standardized": 100.0},
            {"rwa_advanced": 70.0, "rwa_standardized": 100.0},
            {"rwa_advanced": 110.0, "rwa_standardized": 100.0},
        ]
    )
    out = add_output_floor_fields(panel)
    assert list(out["binding_approach"]) == ["standardized", "standardized", "advanced"]
    assert [bool(x) for x in out["floor_72_5_binds"]] == [False, True, False]
    assert abs(out.loc[1, "rwa_floor_72_5"] - 72.5) < 1e-12
    assert abs(out.loc[0, "rwa_advanced_over_standardized"] - 0.8) < 1e-12


def test_jpm_2025_instance_tags_both_rwa_approaches():
    if not JPM_2025.exists():
        pytest.skip("JPMorgan 2025 10-K instance is not cached")
    bank = {
        "bank_id": "JPM",
        "name": "JPMorgan Chase",
        "country": "US",
        "region": "US",
    }
    rows = extract_approach_year_rows(
        JPM_2025,
        bank,
        "https://www.sec.gov/Archives/edgar/data/0000019617/000162828026008131/jpm-20251231_htm.xml",
        "2025-12-31",
    )
    by_year = {row["year"]: row for row in rows}
    rec = by_year[2025]
    # JPMorgan Chase 2025 Form 10-K XBRL tags holding-company Standardized RWA of
    # USD 1,981,692 million and Advanced RWA of USD 2,045,249 million.
    assert abs(rec["rwa_standardized"] - 1_981_692_000_000) < 1.0
    assert abs(rec["rwa_advanced"] - 2_045_249_000_000) < 1.0
    assert abs(rec["cet1_capital_standardized"] - 288_469_000_000) < 1.0
    assert abs(rec["cet1_capital_advanced"] - 288_469_000_000) < 1.0
    filled = add_output_floor_fields(pd.DataFrame([rec])).iloc[0]
    assert abs(filled["rwa_advanced_over_standardized"] - (2_045_249_000_000 / 1_981_692_000_000)) < 1e-12
    assert filled["binding_approach"] == "advanced"
    assert bool(filled["floor_72_5_binds"]) is False
    assert abs(filled["cet1_ratio_standardized"] - 0.146) < 0.001
    assert abs(filled["cet1_ratio_advanced"] - 0.141) < 0.001


def test_processed_output_floor_file_has_sources_and_coverage():
    if not PROCESSED.exists() or not OUTPUT.exists():
        pytest.skip("Advanced vs Standardized RWA files have not been built yet")
    processed = pd.read_csv(PROCESSED)
    output = pd.read_csv(OUTPUT)
    required = [
        "bank_id",
        "year",
        "rwa_advanced",
        "rwa_standardized",
        "rwa_advanced_over_standardized",
        "binding_approach",
        "rwa_floor_72_5",
        "floor_72_5_binds",
        "source",
        "source_url",
        "extraction_date",
    ]
    for col in required:
        assert col in processed.columns
        assert col in output.columns
    assert processed["source_url"].str.startswith("http").all()
    assert processed["extraction_date"].notna().all()
    assert set(processed["bank_id"]) <= {"JPM", "BAC", "C", "GS", "MS", "WFC", "BK", "STT"}
    assert processed["bank_id"].nunique() >= 3
    assert "MS" not in set(processed["bank_id"])
    assert (processed["rwa_advanced"] > 0).all()
    assert (processed["rwa_standardized"] > 0).all()
    ratio = processed["rwa_advanced"] / processed["rwa_standardized"]
    assert (ratio - processed["rwa_advanced_over_standardized"]).abs().max() < 1e-12
    expected_floor = [
        max(adv, 0.725 * std)
        for adv, std in zip(processed["rwa_advanced"], processed["rwa_standardized"])
    ]
    assert (processed["rwa_floor_72_5"] - expected_floor).abs().max() < 1e-6
    jpm = processed[(processed["bank_id"] == "JPM") & (processed["year"] == 2025)].iloc[0]
    assert abs(float(jpm["rwa_standardized"]) - 1_981_692_000_000) < 1.0
    assert abs(float(jpm["rwa_advanced"]) - 2_045_249_000_000) < 1.0
    assert CHART.exists()
