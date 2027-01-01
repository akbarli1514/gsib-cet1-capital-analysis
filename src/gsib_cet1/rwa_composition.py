"""EU and UK G-SIB RWA composition from EBA Transparency Exercise files.

The 2016-2018 exercises report an older risk-exposure template. Credit risk
there is the single "Risk exposure amount for credit exposures" line, which
already includes counterparty credit risk, settlement and banking-book
securitisation. CVA, market risk, operational risk and other amounts are
reported separately.

From the 2019 exercise the files use the RWA OV1 template. Credit risk is
then the sum of credit risk excluding CCR and securitisations, CCR,
settlement risk and banking-book securitisation. CVA stays a separate
bucket, matching the EBA layout.

The SA / IRB split is reported only from the 2019 exercise, and only for
credit risk excluding CCR and securitisations. Earlier years stay empty.
I do not fill those cells.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from gsib_cet1.config import (
    EBA_FILES,
    EU_BANKS,
    EU_FISCAL_YEARS,
    OUTPUT_DIR,
    PROCESSED_DIR,
    UK_BANKS,
)
from gsib_cet1.eba_extract import _norm_label, _read_eba_csv, fetch_eba_files

# Item suffixes verified against the downloaded tr_oth.csv files and the
# EBA SDD.xlsx dictionaries for the 2019 and 2025 exercises.
OLD_TEMPLATE_EXERCISES = {2016, 2017, 2018}

OLD_ITEMS = {
    "credit": ("0201", "Risk exposure amount for credit exposures"),
    "cva": ("0207", "Risk exposure amount for Credit Valuation Adjustment"),
    "market": (
        "0205",
        "Risk exposure amount for position, foreign exchange and commodities (Market risk)",
    ),
    "operational": ("0208", "Risk exposure amount for operational risk"),
    "other": ("0209", "Other risk exposure amounts"),
    "total": ("0210", "Total Risk exposure amount"),
    "securitisation": (
        "0202",
        "Risk exposure amount for credit exposures - of which: for securitisation and re-securitisations in the banking book",
    ),
}

OV1_ITEMS = {
    "credit_excl_ccr_sec": ("0201", "Credit risk (excluding CCR and Securitisations)"),
    "credit_sa": (
        "0202",
        "Credit risk (excluding CCR and Securitisations): Of which the standardised approach",
    ),
    "credit_firb": (
        "0203",
        "Credit risk (excluding CCR and Securitisations): Of which the foundation IRB (FIRB) approach",
    ),
    "credit_airb": (
        "0204",
        "Credit risk (excluding CCR and Securitisations): Of which the advanced IRB (AIRB) approach",
    ),
    "credit_equity_irb": (
        "0205",
        "Credit risk (excluding CCR and Securitisations): Of which equity IRB",
    ),
    "ccr": ("0206", "Counterparty credit risk (CCR, excluding CVA)"),
    "cva": ("0207", "Credit valuation adjustment - CVA"),
    "settlement": ("0208", "Settlement risk"),
    "securitisation": ("0209", "Securitisation exposures in the banking book (after the cap)"),
    "market": ("0210", "Position, foreign exchange and commodities risks (Market risk)"),
    "operational": ("0215", "Operational risk"),
    "other": ("0219", "Other risk exposure amounts"),
    "total": ("0220", "Total Risk exposure amount"),
}

RISK_TYPES = ("credit", "cva", "market", "operational", "other")
SHARE_COLS = [f"share_{name}" for name in RISK_TYPES]
CONTRIB_COLS = [f"contrib_{name}" for name in RISK_TYPES]

COMPOSITION_KEEP_COLS = [
    "bank_id",
    "bank_name",
    "country",
    "region",
    "lei",
    "year",
    "exercise",
    "template",
    "rwa_total",
    "rwa_credit",
    "rwa_cva",
    "rwa_market",
    "rwa_operational",
    "rwa_other",
    "share_credit",
    "share_cva",
    "share_market",
    "share_operational",
    "share_other",
    "share_sum",
    "rwa_credit_excl_ccr_sec",
    "rwa_ccr",
    "rwa_settlement",
    "rwa_securitisation",
    "rwa_credit_sa",
    "rwa_credit_firb",
    "rwa_credit_airb",
    "rwa_credit_equity_irb",
    "rwa_credit_irb",
    "sa_share_of_credit_rwa",
    "irb_share_of_credit_rwa",
    "credit_approach_residual",
    "delta_rwa_total",
    "pct_change_rwa_total",
    "contrib_credit",
    "contrib_cva",
    "contrib_market",
    "contrib_operational",
    "contrib_other",
    "attribution_sum",
    "attribution_residual",
    "source",
    "source_url",
    "extraction_date",
]


def _item_code(exercise: int, suffix: str) -> str:
    # EBA item codes are YY + 2 + the four-digit template suffix, e.g. 2520201.
    return f"{exercise % 100:02d}2{suffix}"


def _to_float(amount) -> float | None:
    if amount in (None, "", "n.a.", "NA") or pd.isna(amount):
        return None
    raw = str(amount).strip().replace(" ", "")
    if raw.count(",") and raw.count("."):
        raw = raw.replace(",", "")
    elif raw.count(",") and not raw.count("."):
        raw = raw.replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return None


def _safe_share(numerator, denominator) -> float:
    if pd.isna(numerator) or pd.isna(denominator) or float(denominator) <= 0:
        return float("nan")
    return float(numerator) / float(denominator)


def _add_optional(values: list) -> float:
    if any(pd.isna(v) for v in values):
        return float("nan")
    return float(sum(float(v) for v in values))


def component_share(component, total) -> float:
    """Share of total RWA. Missing inputs stay missing."""
    return _safe_share(component, total)


def irb_share_of_credit(irb, credit) -> float:
    """IRB share of the credit-risk line that EBA splits into SA and IRB."""
    return _safe_share(irb, credit)


def change_contribution(current, previous, previous_total) -> float:
    """Additive contribution: delta component / prior total RWA."""
    if pd.isna(current) or pd.isna(previous) or pd.isna(previous_total):
        return float("nan")
    if float(previous_total) <= 0:
        return float("nan")
    return (float(current) - float(previous)) / float(previous_total)


def _year_in_sample(year: int, region: str) -> bool:
    if year in EU_FISCAL_YEARS:
        return True
    return year == 2019 and region == "UK"


def _label_matches(actual: str, expected: str) -> bool:
    return _norm_label(actual) == _norm_label(expected)


def _extract_item_amount(rows: pd.DataFrame, item_col: str, label_col: str, amount_col: str, item: str, expected_label: str):
    hit = rows[rows[item_col].astype(str) == item]
    if hit.empty:
        return None
    rec = hit.iloc[-1]
    if not _label_matches(rec[label_col], expected_label):
        raise RuntimeError(
            f"EBA item {item} label mismatch: {rec[label_col]!r} != {expected_label!r}"
        )
    return _to_float(rec[amount_col])


def extract_eba_rwa_composition(files: dict[int, Path] | None = None) -> pd.DataFrame:
    """Read year-end RWA composition for the EU and UK G-SIBs in the sample."""
    files = files or fetch_eba_files()
    banks = EU_BANKS + UK_BANKS
    lei_map = {b["lei"]: b for b in banks}
    records = []
    for exercise, path in sorted(files.items()):
        df = _read_eba_csv(path)
        cols = {c.lower(): c for c in df.columns}
        lei_col = cols.get("lei_code")
        period_col = cols.get("period")
        item_col = cols.get("item")
        label_col = cols.get("label")
        amount_col = cols.get("amount")
        if not all([lei_col, period_col, item_col, label_col, amount_col]):
            raise RuntimeError(f"Unexpected EBA columns in {path}: {list(df.columns)}")
        df = df[df[lei_col].isin(lei_map)].copy()
        df["period"] = df[period_col].astype(str)
        df = df[df["period"].str.endswith("12")]
        old = exercise in OLD_TEMPLATE_EXERCISES
        item_map = OLD_ITEMS if old else OV1_ITEMS
        template = "legacy_rwa" if old else "rwa_ov1"
        for lei, bank_rows in df.groupby(lei_col):
            bank = lei_map[lei]
            for period, rows in bank_rows.groupby("period"):
                year = int(str(period)[:4])
                if not _year_in_sample(year, bank["region"]):
                    continue
                amounts = {}
                for key, (suffix, expected_label) in item_map.items():
                    amounts[key] = _extract_item_amount(
                        rows,
                        item_col,
                        label_col,
                        amount_col,
                        _item_code(exercise, suffix),
                        expected_label,
                    )
                rec = {
                    "bank_id": bank["bank_id"],
                    "bank_name": bank["name"],
                    "country": bank["country"],
                    "region": bank["region"],
                    "lei": bank["lei"],
                    "year": year,
                    "exercise": exercise,
                    "template": template,
                    "source": "EBA EU-wide Transparency Exercise",
                    "source_url": EBA_FILES[exercise],
                }
                if old:
                    rec["rwa_credit"] = amounts["credit"]
                    rec["rwa_cva"] = amounts["cva"]
                    rec["rwa_market"] = amounts["market"]
                    rec["rwa_operational"] = amounts["operational"]
                    rec["rwa_other"] = amounts["other"]
                    rec["rwa_total"] = amounts["total"]
                    rec["rwa_securitisation"] = amounts["securitisation"]
                    rec["rwa_credit_excl_ccr_sec"] = None
                    rec["rwa_ccr"] = None
                    rec["rwa_settlement"] = None
                    rec["rwa_credit_sa"] = None
                    rec["rwa_credit_firb"] = None
                    rec["rwa_credit_airb"] = None
                    rec["rwa_credit_equity_irb"] = None
                else:
                    rec["rwa_credit_excl_ccr_sec"] = amounts["credit_excl_ccr_sec"]
                    rec["rwa_ccr"] = amounts["ccr"]
                    rec["rwa_cva"] = amounts["cva"]
                    rec["rwa_settlement"] = amounts["settlement"]
                    rec["rwa_securitisation"] = amounts["securitisation"]
                    rec["rwa_market"] = amounts["market"]
                    rec["rwa_operational"] = amounts["operational"]
                    rec["rwa_other"] = amounts["other"]
                    rec["rwa_total"] = amounts["total"]
                    rec["rwa_credit_sa"] = amounts["credit_sa"]
                    rec["rwa_credit_firb"] = amounts["credit_firb"]
                    rec["rwa_credit_airb"] = amounts["credit_airb"]
                    rec["rwa_credit_equity_irb"] = amounts["credit_equity_irb"]
                    rec["rwa_credit"] = _add_optional(
                        [
                            amounts["credit_excl_ccr_sec"],
                            amounts["ccr"],
                            amounts["settlement"],
                            amounts["securitisation"],
                        ]
                    )
                records.append(rec)
    if not records:
        raise RuntimeError("No EBA RWA composition rows extracted")
    panel = pd.DataFrame(records)
    # EBA amounts are published in EUR million.
    amount_cols = [
        "rwa_total",
        "rwa_credit",
        "rwa_cva",
        "rwa_market",
        "rwa_operational",
        "rwa_other",
        "rwa_credit_excl_ccr_sec",
        "rwa_ccr",
        "rwa_settlement",
        "rwa_securitisation",
        "rwa_credit_sa",
        "rwa_credit_firb",
        "rwa_credit_airb",
        "rwa_credit_equity_irb",
    ]
    for col in amount_cols:
        panel[col] = pd.to_numeric(panel[col], errors="coerce") * 1_000_000
    panel = add_composition_fields(panel)
    panel = add_change_attribution(panel)
    usable_banks = panel.loc[panel["share_sum"].notna(), "bank_id"].nunique()
    if usable_banks < 3:
        raise RuntimeError(
            f"Fewer than 3 banks have a usable risk-type split ({usable_banks})"
        )
    panel["extraction_date"] = date.today().isoformat()
    for col in COMPOSITION_KEEP_COLS:
        if col not in panel.columns:
            panel[col] = pd.NA
    return panel[COMPOSITION_KEEP_COLS].sort_values(["region", "bank_id", "year"]).reset_index(drop=True)


def add_composition_fields(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "rwa_credit_irb" not in out.columns:
        out["rwa_credit_irb"] = [
            _add_optional([firb, airb, equity])
            for firb, airb, equity in zip(
                out.get("rwa_credit_firb", pd.Series([pd.NA] * len(out))),
                out.get("rwa_credit_airb", pd.Series([pd.NA] * len(out))),
                out.get("rwa_credit_equity_irb", pd.Series([pd.NA] * len(out))),
            )
        ]
    for name in RISK_TYPES:
        out[f"share_{name}"] = [
            component_share(component, total)
            for component, total in zip(out[f"rwa_{name}"], out["rwa_total"])
        ]
    share_frame = out[SHARE_COLS]
    complete = share_frame.notna().all(axis=1) & out["rwa_total"].notna()
    out["share_sum"] = pd.NA
    out.loc[complete, "share_sum"] = share_frame.loc[complete].sum(axis=1)
    credit_base = out["rwa_credit_excl_ccr_sec"] if "rwa_credit_excl_ccr_sec" in out.columns else out["rwa_credit"]
    out["sa_share_of_credit_rwa"] = [
        irb_share_of_credit(sa, credit)
        for sa, credit in zip(out.get("rwa_credit_sa", pd.Series([pd.NA] * len(out))), credit_base)
    ]
    out["irb_share_of_credit_rwa"] = [
        irb_share_of_credit(irb, credit)
        for irb, credit in zip(out["rwa_credit_irb"], credit_base)
    ]
    out["credit_approach_residual"] = [
        float("nan")
        if pd.isna(credit) or pd.isna(sa) or pd.isna(irb)
        else float(credit) - float(sa) - float(irb)
        for credit, sa, irb in zip(
            credit_base,
            out.get("rwa_credit_sa", pd.Series([pd.NA] * len(out))),
            out["rwa_credit_irb"],
        )
    ]
    return out


def add_change_attribution(df: pd.DataFrame) -> pd.DataFrame:
    out = df.sort_values(["bank_id", "year"]).copy()
    grouped = out.groupby("bank_id", sort=False)
    out["year_lag"] = grouped["year"].shift(1)
    consecutive = out["year_lag"] == out["year"] - 1
    out["rwa_total_lag"] = grouped["rwa_total"].shift(1)
    out["delta_rwa_total"] = out["rwa_total"] - out["rwa_total_lag"]
    out.loc[~consecutive, "delta_rwa_total"] = pd.NA
    out["pct_change_rwa_total"] = [
        change_contribution(current, previous, previous)
        for current, previous, ok in zip(out["rwa_total"], out["rwa_total_lag"], consecutive)
    ]
    out.loc[~consecutive, "pct_change_rwa_total"] = pd.NA
    for name in RISK_TYPES:
        lag = grouped[f"rwa_{name}"].shift(1)
        out[f"contrib_{name}"] = [
            change_contribution(current, previous, previous_total) if ok else float("nan")
            for current, previous, previous_total, ok in zip(
                out[f"rwa_{name}"], lag, out["rwa_total_lag"], consecutive
            )
        ]
    contrib_frame = out[CONTRIB_COLS]
    complete = consecutive & contrib_frame.notna().all(axis=1) & out["pct_change_rwa_total"].notna()
    out["attribution_sum"] = pd.NA
    out["attribution_residual"] = pd.NA
    out.loc[complete, "attribution_sum"] = contrib_frame.loc[complete].sum(axis=1)
    out.loc[complete, "attribution_residual"] = (
        out.loc[complete, "attribution_sum"] - out.loc[complete, "pct_change_rwa_total"]
    )
    return out.drop(columns=["year_lag", "rwa_total_lag"])


def load_eba_rwa_composition() -> pd.DataFrame:
    path = PROCESSED_DIR / "eba_rwa_composition.csv"
    if not path.exists():
        raise FileNotFoundError(f"Processed EBA RWA composition file not found: {path}")
    panel = pd.read_csv(path)
    panel = add_composition_fields(panel)
    panel = add_change_attribution(panel)
    return panel


def write_rwa_composition_results(panel: pd.DataFrame) -> pd.DataFrame:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    table = panel.sort_values(["region", "bank_id", "year"]).reset_index(drop=True)
    table.to_csv(PROCESSED_DIR / "eba_rwa_composition.csv", index=False)
    table.to_csv(OUTPUT_DIR / "eba_rwa_composition.csv", index=False)
    return table


def build_rwa_composition_panel(refresh: bool = True) -> pd.DataFrame:
    if refresh:
        panel = extract_eba_rwa_composition()
    else:
        panel = load_eba_rwa_composition()
    return write_rwa_composition_results(panel)
