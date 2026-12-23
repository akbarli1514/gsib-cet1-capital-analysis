"""Extract G-SIB capital and profitability figures from EBA Transparency CSVs."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from gsib_cet1.config import EBA_FILES, EU_BANKS, EU_FISCAL_YEARS, RAW_DIR, UK_BANKS
from gsib_cet1.http import download

LABELS = {
    "cet1_capital": [
        "COMMON EQUITY TIER 1 CAPITAL (fully loaded)",
    ],
    "cet1_ratio": [
        "COMMON EQUITY TIER 1 CAPITAL RATIO (fully loaded)",
    ],
    "rwa": [
        "TOTAL RISK EXPOSURE AMOUNT",
        "Total Risk exposure amount",
        "Total risk-weighted assets",
    ],
    "leverage": [
        "Leverage ratio - using a fully phased-in definition of Tier 1 capital",
    ],
    "net_income": [
        "PROFIT OR (-) LOSS FOR THE YEAR - Of which attributable to owners of the parent",
        "PROFIT OR (-) LOSS FOR THE YEAR",
    ],
    "equity": [
        "TOTAL EQUITY",
        "Total equity",
    ],
    "assets": [
        "Total Assets",
        "TOTAL ASSETS",
    ],
}


def _read_eba_csv(path: Path) -> pd.DataFrame:
    for enc in ("utf-8", "latin1"):
        try:
            return pd.read_csv(path, encoding=enc, dtype=str)
        except UnicodeDecodeError:
            continue
    return pd.read_csv(path, encoding="latin1", dtype=str, on_bad_lines="skip")


def _norm_label(value: str) -> str:
    return " ".join(str(value).replace("\xa0", " ").split()).strip().lower()


def fetch_eba_files() -> dict[int, Path]:
    out = {}
    raw_dir = RAW_DIR / "eba"
    raw_dir.mkdir(parents=True, exist_ok=True)
    for year, url in EBA_FILES.items():
        dest = raw_dir / f"tr_oth_{year}.csv"
        download(url, dest, pause=0.3)
        out[year] = dest
        print(f"EBA {year}: {dest.stat().st_size} bytes")
    return out


def extract_eba_panel(files: dict[int, Path] | None = None) -> pd.DataFrame:
    files = files or fetch_eba_files()
    banks = EU_BANKS + UK_BANKS
    lei_map = {b["lei"]: b for b in banks}
    wanted = {}
    for metric, labels in LABELS.items():
        for lab in labels:
            wanted[_norm_label(lab)] = metric
    records = []
    for exercise, path in sorted(files.items()):
        df = _read_eba_csv(path)
        cols = {c.lower(): c for c in df.columns}
        lei_col = cols.get("lei_code")
        period_col = cols.get("period")
        label_col = cols.get("label")
        amount_col = cols.get("amount")
        sheet_col = cols.get("sheet")
        if not all([lei_col, period_col, label_col, amount_col]):
            raise RuntimeError(f"Unexpected EBA columns in {path}: {list(df.columns)}")
        df = df[df[lei_col].isin(lei_map)].copy()
        df["label_norm"] = df[label_col].map(_norm_label)
        df = df[df["label_norm"].isin(wanted)]
        df["period"] = df[period_col].astype(str)
        df = df[df["period"].str.endswith("12")]
        for rec in df.to_dict("records"):
            period = rec["period"]
            year = int(period[:4])
            if year not in EU_FISCAL_YEARS and not (year == 2019 and lei_map[rec[lei_col]]["region"] == "UK"):
                if year not in EU_FISCAL_YEARS:
                    continue
            metric = wanted[rec["label_norm"]]
            sheet = rec.get(sheet_col) if sheet_col else ""
            # Prefer the Capital template for the total risk exposure amount.
            if metric == "rwa" and sheet and str(sheet).lower() not in {"capital", "nan", ""}:
                if str(sheet) != "Capital":
                    continue
            amount = rec[amount_col]
            if amount in (None, "", "n.a.", "NA"):
                continue
            raw = str(amount).strip().replace(" ", "")
            if raw.count(",") and raw.count("."):
                raw = raw.replace(",", "")
            elif raw.count(",") and not raw.count("."):
                raw = raw.replace(",", ".")
            try:
                value = float(raw)
            except ValueError:
                continue
            bank = lei_map[rec[lei_col]]
            label = rec[label_col]
            priority = 0
            if metric == "net_income" and "owners of the parent" in _norm_label(label):
                priority = 2
            if metric == "rwa" and _norm_label(label) == _norm_label("TOTAL RISK EXPOSURE AMOUNT"):
                priority = 2
            records.append(
                {
                    "exercise": exercise,
                    "bank_id": bank["bank_id"],
                    "bank_name": bank["name"],
                    "country": bank["country"],
                    "region": bank["region"],
                    "lei": bank["lei"],
                    "year": year,
                    "metric": metric,
                    "value": value,
                    "label": label,
                    "priority": priority,
                    "source_url": EBA_FILES[exercise],
                }
            )
    long = pd.DataFrame(records)
    if long.empty:
        raise RuntimeError("No EBA rows extracted")
    # Later exercises revise earlier reference dates; keep the latest exercise.
    long = long.sort_values(["bank_id", "year", "metric", "priority", "exercise"])
    long = long.drop_duplicates(["bank_id", "year", "metric"], keep="last")
    wide = long.pivot_table(
        index=["bank_id", "bank_name", "country", "region", "lei", "year"],
        columns="metric",
        values="value",
        aggfunc="first",
    ).reset_index()
    src = (
        long.sort_values("exercise")
        .drop_duplicates(["bank_id", "year"], keep="last")[
            ["bank_id", "year", "exercise", "source_url"]
        ]
    )
    wide = wide.merge(src, on=["bank_id", "year"], how="left")
    wide["source"] = "EBA EU-wide Transparency Exercise"
    wide["cet1_ratio_reported"] = wide.get("cet1_ratio")
    wide["cet1_ratio"] = wide["cet1_ratio_reported"]
    both = wide["cet1_capital"].notna() & wide["rwa"].notna() & (wide["rwa"] != 0)
    wide.loc[both, "cet1_ratio"] = wide.loc[both, "cet1_capital"] / wide.loc[both, "rwa"]
    wide["tier1_leverage_ratio"] = wide.get("leverage")
    wide["capital_approach"] = "CRR fully loaded"
    # EBA amounts are published in EUR million.
    for col in ("cet1_capital", "rwa", "net_income", "equity", "assets"):
        if col in wide.columns:
            wide[col] = wide[col] * 1_000_000
    wide = wide.rename(columns={"assets": "total_assets"})
    return wide
