"""Build the analysis panel from extracted US and EBA rows."""

from __future__ import annotations

from datetime import date

import pandas as pd

from gsib_cet1.config import PROCESSED_DIR
from gsib_cet1.eba_extract import extract_eba_panel
from gsib_cet1.sec_extract import fetch_and_extract_us_with_payouts


KEEP_COLS = [
    "bank_id",
    "bank_name",
    "country",
    "region",
    "year",
    "cet1_ratio",
    "cet1_ratio_reported",
    "cet1_capital",
    "rwa",
    "tier1_leverage_ratio",
    "net_income",
    "equity",
    "total_assets",
    "total_assets_tag",
    "roe",
    "roa",
    "roe_basis",
    "capital_approach",
    "source",
    "source_url",
    "extraction_date",
]


def _add_profitability(df: pd.DataFrame) -> pd.DataFrame:
    out = df.sort_values(["bank_id", "year"]).copy()
    out["equity_lag"] = out.groupby("bank_id")["equity"].shift(1)
    out["assets_lag"] = out.groupby("bank_id")["total_assets"].shift(1)
    out["year_lag_obs"] = out.groupby("bank_id")["year"].shift(1)
    avg_equity = (out["equity"] + out["equity_lag"]) / 2
    avg_assets = (out["total_assets"] + out["assets_lag"]) / 2
    consecutive = out["year_lag_obs"] == out["year"] - 1
    out["roe"] = out["net_income"] / avg_equity.where(consecutive, out["equity"])
    out["roa"] = out["net_income"] / avg_assets.where(consecutive, out["total_assets"])
    out["roe_basis"] = consecutive.map(lambda x: "average_equity" if x else "year_end_equity")
    return out


def build_panel(refresh: bool = True) -> pd.DataFrame:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    us, payouts = fetch_and_extract_us_with_payouts()
    eu = extract_eba_panel()
    extraction_date = date.today().isoformat()
    us["extraction_date"] = extraction_date
    eu["extraction_date"] = extraction_date
    payouts["extraction_date"] = extraction_date
    us_path = PROCESSED_DIR / "us_10k_extract.csv"
    eu_path = PROCESSED_DIR / "eba_extract.csv"
    payout_path = PROCESSED_DIR / "us_payouts.csv"
    us.to_csv(us_path, index=False)
    eu.to_csv(eu_path, index=False)
    payouts.to_csv(payout_path, index=False)
    panel = pd.concat([us, eu], ignore_index=True, sort=False)
    panel = _add_profitability(panel)
    for col in KEEP_COLS:
        if col not in panel.columns:
            panel[col] = pd.NA
    panel = panel[KEEP_COLS].sort_values(["region", "bank_id", "year"]).reset_index(drop=True)
    panel_path = PROCESSED_DIR / "gsib_cet1_panel.csv"
    panel.to_csv(panel_path, index=False)
    return panel
