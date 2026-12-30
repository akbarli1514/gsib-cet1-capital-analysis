"""Extract Basel III supplementary leverage exposure from US 10-K XBRL."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from gsib_cet1.config import PROCESSED_DIR, RAW_DIR, US_BANKS, US_FISCAL_YEARS
from gsib_cet1.sec_extract import (
    EXCLUDE_TAG_TOKENS,
    _approach,
    _download_us_10k_instance,
    _is_holding_company,
    _phase,
    _to_float,
    _year_end,
    list_10k_filings,
    parse_instance,
)

# Direct SLR denominator tags used by the US G-SIBs. Tag names differ by bank.
EXPOSURE_TAGS = {
    "totalleverageexposure",
    "supplementaryleverageratioleverageexposure",
    "leverageexposureforslrpurposes",
    "supplementaryleverageexposure",
    "supplementalleverageexposure",
}
SLR_TAGS = {"supplementaryleverageratio"}
TIER1_TAGS = {"tieroneriskbasedcapital", "tieroneleveragecapital"}

LEVERAGE_KEEP_COLS = [
    "bank_id",
    "bank_name",
    "country",
    "region",
    "year",
    "leverage_exposure",
    "leverage_exposure_tag",
    "leverage_exposure_method",
    "supplementary_leverage_ratio",
    "slr_tag",
    "tier1_capital",
    "tier1_capital_tag",
    "implied_slr",
    "slr_reconciliation_gap",
    "total_assets",
    "exposure_exceeds_assets",
    "source",
    "source_url",
    "filing_period",
    "filing_fiscal_year",
    "extraction_date",
    "coverage_note",
]


def _classify_leverage(norm: str) -> str | None:
    if any(tok in norm for tok in EXCLUDE_TAG_TOKENS):
        return None
    if "required" in norm or "minimum" in norm or "buffer" in norm or "wellcapitalized" in norm:
        return None
    if norm in EXPOSURE_TAGS:
        return "exposure"
    if norm in SLR_TAGS:
        return "slr"
    if norm in TIER1_TAGS:
        return "tier1"
    return None


def _skip_component_fact(ctx: dict) -> bool:
    blob = " ".join(f"{d} {m}" for d, m in (ctx.get("dims") or [])).lower()
    return "investmentsbytieraxis" in blob


def _pick_leverage_fact(candidates: list[dict], prefer_larger: bool) -> dict | None:
    if not candidates:
        return None
    ranked = []
    for fact in candidates:
        score = 0
        if fact["phase"] != "transitional":
            score += 8
        if fact["approach"] == "standardized":
            score += 2
        elif fact["approach"] == "unspecified":
            score += 1
        score -= fact["n_dims"]
        ranked.append((score, fact["value"] if prefer_larger else 0.0, fact))
    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return ranked[0][2]


def _as_ratio(value: float | None) -> float | None:
    if value is None:
        return None
    if value > 1:
        return value / 100.0
    return value


def extract_leverage_year_rows(path: Path, bank: dict, source_url: str, filing_period: str) -> list[dict]:
    """Pull holding-company SLR, Tier 1 capital and leverage exposure from one instance."""
    contexts, facts = parse_instance(path)
    buckets: dict[tuple[int, str], list[dict]] = {}
    min_year = min(US_FISCAL_YEARS)
    max_year = max(US_FISCAL_YEARS)

    for fact in facts:
        ctx = contexts.get(fact["context"])
        if not ctx:
            continue
        date_str = _year_end(ctx)
        if not date_str:
            continue
        year = int(date_str[:4])
        if year < min_year or year > max_year:
            continue
        value = _to_float(fact["value"])
        if value is None:
            continue
        kind = _classify_leverage(fact["norm"])
        if kind is None:
            continue
        if not _is_holding_company(ctx):
            continue
        if _skip_component_fact(ctx):
            continue
        rec = {
            "value": value,
            "tag": fact["tag"],
            "approach": _approach(ctx),
            "phase": _phase(ctx),
            "n_dims": len(ctx.get("dims") or []),
        }
        buckets.setdefault((year, kind), []).append(rec)

    rows = []
    for year in sorted({year for year, _kind in buckets}):
        exposure = _pick_leverage_fact(buckets.get((year, "exposure"), []), True)
        slr = _pick_leverage_fact(buckets.get((year, "slr"), []), False)
        tier1 = _pick_leverage_fact(buckets.get((year, "tier1"), []), True)
        slr_value = _as_ratio(slr["value"] if slr else None)
        method = None
        exposure_value = None
        exposure_tag = None
        if exposure and exposure["value"] > 0:
            exposure_value = float(exposure["value"])
            exposure_tag = exposure["tag"]
            method = "direct_tag"
        elif tier1 and slr_value and slr_value > 0 and tier1["value"] > 0:
            exposure_value = float(tier1["value"]) / float(slr_value)
            exposure_tag = f"{tier1['tag']}/{slr['tag']}"
            method = "tier1_over_slr"
        implied = None
        gap = None
        if exposure_value and tier1 and exposure_value > 0:
            implied = float(tier1["value"]) / float(exposure_value)
            if slr_value is not None:
                gap = implied - slr_value
        rows.append(
            {
                "bank_id": bank["bank_id"],
                "bank_name": bank["name"],
                "country": bank["country"],
                "region": bank["region"],
                "year": year,
                "leverage_exposure": exposure_value,
                "leverage_exposure_tag": exposure_tag,
                "leverage_exposure_method": method,
                "supplementary_leverage_ratio": slr_value,
                "slr_tag": slr["tag"] if slr else None,
                "tier1_capital": tier1["value"] if tier1 else None,
                "tier1_capital_tag": tier1["tag"] if tier1 else None,
                "implied_slr": implied,
                "slr_reconciliation_gap": gap,
                "source": "SEC EDGAR Form 10-K XBRL",
                "source_url": source_url,
                "filing_period": filing_period,
            }
        )
    return rows


def _coverage_note(bank_id: str, year: int, exposure) -> str:
    if pd.isna(exposure):
        if bank_id == "STT":
            return (
                "State Street 10-K XBRL does not tag supplementary leverage ratio "
                "or total leverage exposure. The printed 10-K table is not used."
            )
        return (
            "No holding-company SLR exposure or SLR ratio is tagged in the "
            "10-K XBRL instances used here."
        )
    if bank_id == "BK":
        return (
            "BNY Mellon tags SLR exposure. As a custody bank it can exclude "
            "qualifying central-bank deposits, so exposure can sit below year-end assets."
        )
    if bank_id == "BAC" and year == 2020:
        return (
            "Bank of America 2020 SLR exposure is tagged and is slightly below "
            "year-end total assets. The 2020 SLR rule temporarily excluded some assets."
        )
    return (
        "Holding-company SLR denominator from the Form 10-K XBRL instance. "
        "SLR exposure is a quarterly average and includes off-balance-sheet items."
    )


def _coalesce_latest_leverage(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["bank_id", "year", "filing_fiscal_year"])
    prefer_cols = [
        "leverage_exposure",
        "leverage_exposure_tag",
        "leverage_exposure_method",
        "supplementary_leverage_ratio",
        "slr_tag",
        "tier1_capital",
        "tier1_capital_tag",
        "implied_slr",
        "slr_reconciliation_gap",
        "source_url",
        "filing_period",
        "filing_fiscal_year",
    ]
    rows = []
    for (_, _), grp in df.groupby(["bank_id", "year"], sort=False):
        out = {}
        with_exposure = grp.dropna(subset=["leverage_exposure"])
        source = with_exposure if len(with_exposure) else grp
        for col in grp.columns:
            series = source[col] if col in prefer_cols else grp[col]
            valid = series.dropna()
            out[col] = valid.iloc[-1] if len(valid) else pd.NA
        rows.append(out)
    return pd.DataFrame(rows)


def _ensure_us_bank_years(leverage: pd.DataFrame, panel: pd.DataFrame | None) -> pd.DataFrame:
    """Keep one row for every US bank-year, including years with no SLR tag."""
    banks = pd.DataFrame(US_BANKS)[["bank_id", "name", "country", "region"]].rename(
        columns={"name": "bank_name"}
    )
    years = pd.DataFrame({"year": list(US_FISCAL_YEARS)})
    grid = banks.merge(years, how="cross")
    if panel is not None and not panel.empty:
        us_years = panel.loc[panel["region"] == "US", ["bank_id", "year"]].drop_duplicates()
        grid = grid.merge(us_years, on=["bank_id", "year"], how="inner")
    out = grid.merge(leverage, on=["bank_id", "year"], how="left", suffixes=("", "_lev"))
    for col in ("bank_name", "country", "region"):
        lev_col = f"{col}_lev"
        if lev_col in out.columns:
            out[col] = out[lev_col].fillna(out[col])
            out = out.drop(columns=[lev_col])
    if "source" not in out.columns:
        out["source"] = "SEC EDGAR Form 10-K XBRL"
    else:
        out["source"] = out["source"].fillna("SEC EDGAR Form 10-K XBRL")
    return out


def _attach_assets_and_notes(leverage: pd.DataFrame, panel: pd.DataFrame | None) -> pd.DataFrame:
    out = leverage.copy()
    if panel is not None and not panel.empty:
        assets = panel.loc[panel["region"] == "US", ["bank_id", "year", "total_assets"]].copy()
        out = out.drop(columns=["total_assets"], errors="ignore")
        out = out.merge(assets, on=["bank_id", "year"], how="left")
    elif "total_assets" not in out.columns:
        out["total_assets"] = pd.NA
    exceeds = []
    notes = []
    for rec in out.to_dict("records"):
        exposure = rec.get("leverage_exposure")
        assets = rec.get("total_assets")
        if pd.notna(exposure) and pd.notna(assets) and float(assets) > 0:
            exceeds.append(bool(float(exposure) > float(assets)))
        else:
            exceeds.append(pd.NA)
        notes.append(_coverage_note(str(rec.get("bank_id") or ""), int(rec.get("year") or 0), exposure))
    out["exposure_exceeds_assets"] = exceeds
    out["coverage_note"] = notes
    return out


def build_us_leverage_panel(
    panel: pd.DataFrame | None = None,
    refresh: bool = True,
) -> pd.DataFrame:
    """Download or reuse 10-K instances and write the US leverage-exposure extract."""
    raw_dir = RAW_DIR / "sec"
    raw_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    if refresh:
        for bank in US_BANKS:
            filings = list_10k_filings(bank["cik"])
            for filing in filings:
                downloaded = _download_us_10k_instance(bank, filing, raw_dir)
                if downloaded is None:
                    continue
                dest, inst_url, period, fy = downloaded
                extracted = extract_leverage_year_rows(dest, bank, inst_url, period)
                for row in extracted:
                    row["filing_fiscal_year"] = fy
                rows.extend(extracted)
                print(
                    f"US leverage {bank['bank_id']} FY{fy}: {len(extracted)} rows "
                    f"from {Path(inst_url).name}"
                )
    else:
        rows = _extract_from_cached_instances(raw_dir)
    if not rows:
        raise RuntimeError("No US leverage-exposure rows extracted")
    leverage = _coalesce_latest_leverage(pd.DataFrame(rows)).reset_index(drop=True)
    leverage = _ensure_us_bank_years(leverage, panel)
    leverage["extraction_date"] = date.today().isoformat()
    leverage = _attach_assets_and_notes(leverage, panel)
    for col in LEVERAGE_KEEP_COLS:
        if col not in leverage.columns:
            leverage[col] = pd.NA
    leverage = leverage[LEVERAGE_KEEP_COLS].sort_values(["bank_id", "year"]).reset_index(drop=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    leverage.to_csv(PROCESSED_DIR / "us_leverage_exposure.csv", index=False)
    return leverage


def _extract_from_cached_instances(raw_dir: Path) -> list[dict]:
    extract_path = PROCESSED_DIR / "us_10k_extract.csv"
    if not extract_path.exists():
        return []
    extract = pd.read_csv(extract_path)
    banks = {bank["bank_id"]: bank for bank in US_BANKS}
    rows: list[dict] = []
    seen = set()
    for rec in extract.to_dict("records"):
        url = rec.get("source_url")
        bank_id = rec.get("bank_id")
        period = rec.get("filing_period")
        if not url or bank_id not in banks or url in seen:
            continue
        seen.add(url)
        dest = raw_dir / f"{bank_id}_{period}_{Path(str(url)).name}"
        if not dest.exists():
            continue
        fy = int(str(period)[:4]) if period else int(rec.get("filing_fiscal_year") or 0)
        extracted = extract_leverage_year_rows(dest, banks[bank_id], str(url), str(period))
        for row in extracted:
            row["filing_fiscal_year"] = fy
        rows.extend(extracted)
    return rows


def load_us_leverage_exposure(panel: pd.DataFrame | None = None) -> pd.DataFrame:
    path = PROCESSED_DIR / "us_leverage_exposure.csv"
    if not path.exists():
        raise FileNotFoundError(f"Processed leverage file not found: {path}")
    leverage = pd.read_csv(path)
    return _attach_assets_and_notes(leverage, panel)
