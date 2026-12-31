"""Compare US G-SIB Advanced and Standardized RWA and a 72.5% output floor.

US Advanced-approaches banks report CET1 RWA under both the Standardized and
Advanced approaches. The Collins Amendment makes the higher of the two binding,
which is in effect a 100% floor. The Basel III final reform instead floors
internal-model RWA at 72.5% of Standardized RWA.

The Advanced/Standardized ratio is a public indicator of how much internal
models lower measured risk. It is a measurement-layer comparison. It is not a
measure of portfolio change.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from gsib_cet1.config import OUTPUT_DIR, PROCESSED_DIR, RAW_DIR, US_BANKS, US_FISCAL_YEARS
from gsib_cet1.sec_extract import (
    CAPITAL_TAGS,
    RATIO_TAGS,
    RWA_TAGS,
    _classify,
    _download_us_10k_instance,
    _is_holding_company,
    _phase,
    _to_float,
    _year_end,
    list_10k_filings,
    parse_instance,
)

BASEL_III_OUTPUT_FLOOR = 0.725

COMPONENT_TOKENS = (
    "concentrationrisk",
    "creditconcentrationrisk",
    "marketconcentrationrisk",
    "operationalrisk",
    "commonstockmember",
)

APPROACH_KEEP_COLS = [
    "bank_id",
    "bank_name",
    "country",
    "region",
    "year",
    "rwa_advanced",
    "rwa_standardized",
    "rwa_advanced_over_standardized",
    "binding_approach",
    "collins_binding_rwa",
    "cet1_capital_advanced",
    "cet1_capital_standardized",
    "cet1_ratio_advanced",
    "cet1_ratio_standardized",
    "cet1_ratio_advanced_reported",
    "cet1_ratio_standardized_reported",
    "rwa_floor_72_5",
    "floor_72_5_binds",
    "rwa_advanced_tag",
    "rwa_standardized_tag",
    "cet1_capital_advanced_tag",
    "cet1_capital_standardized_tag",
    "rwa_advanced_phase",
    "rwa_standardized_phase",
    "source",
    "source_url",
    "filing_period",
    "filing_fiscal_year",
    "extraction_date",
]


def advanced_over_standardized(rwa_advanced, rwa_standardized) -> float:
    if pd.isna(rwa_advanced) or pd.isna(rwa_standardized):
        return float("nan")
    if float(rwa_standardized) <= 0:
        return float("nan")
    return float(rwa_advanced) / float(rwa_standardized)


def collins_binding_approach(rwa_advanced, rwa_standardized) -> str | None:
    """Return the approach with the higher RWA. Collins makes that figure bind."""
    if pd.isna(rwa_advanced) or pd.isna(rwa_standardized):
        return None
    advanced = float(rwa_advanced)
    standardized = float(rwa_standardized)
    if advanced > standardized:
        return "advanced"
    if standardized > advanced:
        return "standardized"
    return "equal"


def collins_binding_rwa(rwa_advanced, rwa_standardized) -> float:
    if pd.isna(rwa_advanced) or pd.isna(rwa_standardized):
        return float("nan")
    return max(float(rwa_advanced), float(rwa_standardized))


def hypothetical_floor_rwa(
    rwa_advanced,
    rwa_standardized,
    floor: float = BASEL_III_OUTPUT_FLOOR,
) -> float:
    """RWA under a hypothetical output floor: max(Advanced, floor x Standardized)."""
    if pd.isna(rwa_advanced) or pd.isna(rwa_standardized):
        return float("nan")
    return max(float(rwa_advanced), float(floor) * float(rwa_standardized))


def floor_binds_against_advanced(
    rwa_advanced,
    rwa_standardized,
    floor: float = BASEL_III_OUTPUT_FLOOR,
) -> bool | None:
    """True when floor x Standardized RWA is above Advanced RWA."""
    if pd.isna(rwa_advanced) or pd.isna(rwa_standardized):
        return None
    return bool(float(floor) * float(rwa_standardized) > float(rwa_advanced))


def cet1_ratio_from_capital(cet1_capital, rwa) -> float:
    if pd.isna(cet1_capital) or pd.isna(rwa) or float(rwa) <= 0:
        return float("nan")
    return float(cet1_capital) / float(rwa)


def approach_from_members(ctx: dict) -> str:
    """Classify Standardized vs Advanced from dimension members, not axis names.

    Some banks put the word Standard in the axis name, for example Wells Fargo
    `CapitalStandardRequirementsAxis`. The member name is the reliable label.
    Wells Fargo 2015-2016 uses `AdvanceApproachUnderBaselThreeMember`.
    """
    members = " ".join((member or "").lower() for _dim, member in (ctx.get("dims") or []))
    if "advanced" in members or "advanceapproach" in members:
        return "advanced"
    if "standardized" in members or "standardised" in members or "standardapproach" in members:
        return "standardized"
    if "standard" in members:
        return "standardized"
    return "unspecified"


def _is_component_fact(ctx: dict) -> bool:
    blob = " ".join(f"{d} {m}" for d, m in (ctx.get("dims") or [])).lower()
    return any(tok in blob for tok in COMPONENT_TOKENS)


def _as_ratio(value: float | None) -> float | None:
    if value is None:
        return None
    if value > 1:
        return value / 100.0
    return value


def _pick_total_fact(candidates: list[dict]) -> dict | None:
    """Keep the holding-company total: fully phased if tagged, then fewest dims, then larger value."""
    if not candidates:
        return None
    fully = [fact for fact in candidates if fact["phase"] != "transitional"]
    pool = fully or candidates
    ranked = sorted(pool, key=lambda fact: (fact["n_dims"], -float(fact["value"])))
    return ranked[0]


def extract_approach_year_rows(path: Path, bank: dict, source_url: str, filing_period: str) -> list[dict]:
    """Pull holding-company Standardized and Advanced RWA, and CET1 capital, from one instance."""
    contexts, facts = parse_instance(path)
    buckets: dict[tuple[int, str, str], list[dict]] = {}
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
        kind = _classify(fact["norm"])
        if kind not in {"rwa", "cet1_capital", "cet1_ratio"}:
            continue
        if fact["norm"] not in RWA_TAGS | CAPITAL_TAGS | RATIO_TAGS:
            continue
        if not _is_holding_company(ctx):
            continue
        if _is_component_fact(ctx):
            continue
        rec = {
            "value": value,
            "tag": fact["tag"],
            "approach": approach_from_members(ctx),
            "phase": _phase(ctx),
            "n_dims": len(ctx.get("dims") or []),
        }
        buckets.setdefault((year, kind, rec["approach"]), []).append(rec)

    rows = []
    years = sorted({year for year, _kind, _approach in buckets})
    for year in years:
        rwa_adv = _pick_total_fact(buckets.get((year, "rwa", "advanced"), []))
        rwa_std = _pick_total_fact(buckets.get((year, "rwa", "standardized"), []))
        if rwa_adv is None or rwa_std is None:
            continue
        cap_adv = _pick_total_fact(buckets.get((year, "cet1_capital", "advanced"), []))
        cap_std = _pick_total_fact(buckets.get((year, "cet1_capital", "standardized"), []))
        cap_any = _pick_total_fact(buckets.get((year, "cet1_capital", "unspecified"), []))
        if cap_adv is None:
            cap_adv = cap_any
        if cap_std is None:
            cap_std = cap_any
        ratio_adv = _pick_total_fact(buckets.get((year, "cet1_ratio", "advanced"), []))
        ratio_std = _pick_total_fact(buckets.get((year, "cet1_ratio", "standardized"), []))
        ratio_adv_reported = _as_ratio(ratio_adv["value"] if ratio_adv else None)
        ratio_std_reported = _as_ratio(ratio_std["value"] if ratio_std else None)
        cet1_adv = cet1_ratio_from_capital(cap_adv["value"] if cap_adv else None, rwa_adv["value"])
        cet1_std = cet1_ratio_from_capital(cap_std["value"] if cap_std else None, rwa_std["value"])
        rows.append(
            {
                "bank_id": bank["bank_id"],
                "bank_name": bank["name"],
                "country": bank["country"],
                "region": bank["region"],
                "year": year,
                "rwa_advanced": float(rwa_adv["value"]),
                "rwa_standardized": float(rwa_std["value"]),
                "cet1_capital_advanced": float(cap_adv["value"]) if cap_adv else None,
                "cet1_capital_standardized": float(cap_std["value"]) if cap_std else None,
                "cet1_ratio_advanced": None if pd.isna(cet1_adv) else cet1_adv,
                "cet1_ratio_standardized": None if pd.isna(cet1_std) else cet1_std,
                "cet1_ratio_advanced_reported": ratio_adv_reported,
                "cet1_ratio_standardized_reported": ratio_std_reported,
                "rwa_advanced_tag": rwa_adv["tag"],
                "rwa_standardized_tag": rwa_std["tag"],
                "cet1_capital_advanced_tag": cap_adv["tag"] if cap_adv else None,
                "cet1_capital_standardized_tag": cap_std["tag"] if cap_std else None,
                "rwa_advanced_phase": rwa_adv["phase"],
                "rwa_standardized_phase": rwa_std["phase"],
                "source": "SEC EDGAR Form 10-K XBRL",
                "source_url": source_url,
                "filing_period": filing_period,
            }
        )
    return rows


def add_output_floor_fields(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["rwa_advanced_over_standardized"] = [
        advanced_over_standardized(adv, std)
        for adv, std in zip(out["rwa_advanced"], out["rwa_standardized"])
    ]
    out["binding_approach"] = [
        collins_binding_approach(adv, std)
        for adv, std in zip(out["rwa_advanced"], out["rwa_standardized"])
    ]
    out["collins_binding_rwa"] = [
        collins_binding_rwa(adv, std)
        for adv, std in zip(out["rwa_advanced"], out["rwa_standardized"])
    ]
    out["rwa_floor_72_5"] = [
        hypothetical_floor_rwa(adv, std)
        for adv, std in zip(out["rwa_advanced"], out["rwa_standardized"])
    ]
    out["floor_72_5_binds"] = [
        floor_binds_against_advanced(adv, std)
        for adv, std in zip(out["rwa_advanced"], out["rwa_standardized"])
    ]
    if "cet1_ratio_advanced" not in out.columns and "cet1_capital_advanced" in out.columns:
        out["cet1_ratio_advanced"] = [
            cet1_ratio_from_capital(cap, rwa)
            for cap, rwa in zip(out["cet1_capital_advanced"], out["rwa_advanced"])
        ]
    if "cet1_ratio_standardized" not in out.columns and "cet1_capital_standardized" in out.columns:
        out["cet1_ratio_standardized"] = [
            cet1_ratio_from_capital(cap, rwa)
            for cap, rwa in zip(out["cet1_capital_standardized"], out["rwa_standardized"])
        ]
    return out


def _coalesce_latest_approaches(df: pd.DataFrame) -> pd.DataFrame:
    """Keep the latest filing that tags both approaches for a bank-year."""
    df = df.sort_values(["bank_id", "year", "filing_fiscal_year"])
    rows = []
    for (_, _), grp in df.groupby(["bank_id", "year"], sort=False):
        dual = grp.dropna(subset=["rwa_advanced", "rwa_standardized"])
        source = dual if len(dual) else grp
        out = {}
        for col in grp.columns:
            valid = source[col].dropna()
            out[col] = valid.iloc[-1] if len(valid) else pd.NA
        rows.append(out)
    return pd.DataFrame(rows)


def _extract_from_cached_instances(raw_dir: Path, skip_files: set[str] | None = None) -> list[dict]:
    banks = {bank["bank_id"]: bank for bank in US_BANKS}
    skip_files = skip_files or set()
    rows: list[dict] = []
    for dest in sorted(raw_dir.glob("*")):
        name = dest.name
        bank_id = name.split("_", 1)[0]
        if bank_id not in banks or dest.stat().st_size < 100_000:
            continue
        if name in skip_files:
            continue
        parts = name.split("_", 2)
        period = parts[1] if len(parts) > 1 else ""
        fy = int(period[:4]) if period[:4].isdigit() else 0
        source_url = ""
        extracted = extract_approach_year_rows(dest, banks[bank_id], source_url, period)
        for row in extracted:
            row["filing_fiscal_year"] = fy
        rows.extend(extracted)
    return rows


def _attach_source_urls(df: pd.DataFrame) -> pd.DataFrame:
    """Fill source URLs from the existing US 10-K extract when the cache has no URL."""
    extract_path = PROCESSED_DIR / "us_10k_extract.csv"
    if not extract_path.exists():
        return df
    extract = pd.read_csv(extract_path)
    urls = (
        extract.dropna(subset=["source_url"])
        .sort_values(["bank_id", "filing_fiscal_year"])
        .drop_duplicates(["bank_id", "filing_period"], keep="last")
        [["bank_id", "filing_period", "source_url"]]
        .rename(columns={"source_url": "extract_source_url"})
    )
    out = df.merge(urls, on=["bank_id", "filing_period"], how="left")
    missing = out["source_url"].isna() | (out["source_url"].astype(str).str.len() == 0)
    out.loc[missing, "source_url"] = out.loc[missing, "extract_source_url"]
    return out.drop(columns=["extract_source_url"])


def build_us_rwa_approach_panel(refresh: bool = True) -> pd.DataFrame:
    """Download or reuse 10-K instances and write the Advanced vs Standardized extract."""
    raw_dir = RAW_DIR / "sec"
    raw_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    seen_files: set[str] = set()
    if refresh:
        for bank in US_BANKS:
            try:
                filings = list_10k_filings(bank["cik"])
            except Exception as exc:  # noqa: BLE001
                print(f"US RWA approaches {bank['bank_id']}: filing list failed ({exc})")
                continue
            for filing in filings:
                try:
                    downloaded = _download_us_10k_instance(bank, filing, raw_dir)
                except Exception as exc:  # noqa: BLE001
                    print(f"US RWA approaches {bank['bank_id']}: download failed ({exc})")
                    continue
                if downloaded is None:
                    continue
                dest, inst_url, period, fy = downloaded
                extracted = extract_approach_year_rows(dest, bank, inst_url, period)
                for row in extracted:
                    row["filing_fiscal_year"] = fy
                rows.extend(extracted)
                seen_files.add(dest.name)
                print(
                    f"US RWA approaches {bank['bank_id']} FY{fy}: {len(extracted)} dual-tagged rows "
                    f"from {Path(inst_url).name}"
                )
    cached_rows = _extract_from_cached_instances(raw_dir, skip_files=seen_files)
    if cached_rows:
        cached = _attach_source_urls(pd.DataFrame(cached_rows))
        rows.extend(cached.to_dict("records"))
    if not rows:
        raise RuntimeError("No US Advanced and Standardized RWA rows extracted")
    panel = _coalesce_latest_approaches(pd.DataFrame(rows)).reset_index(drop=True)
    panel = add_output_floor_fields(panel)
    panel["extraction_date"] = date.today().isoformat()
    banks_with_both = panel["bank_id"].nunique()
    if banks_with_both < 3:
        raise RuntimeError(
            f"Fewer than 3 banks tag both Standardized and Advanced RWA ({banks_with_both})"
        )
    for col in APPROACH_KEEP_COLS:
        if col not in panel.columns:
            panel[col] = pd.NA
    panel = panel[APPROACH_KEEP_COLS].sort_values(["bank_id", "year"]).reset_index(drop=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    panel.to_csv(PROCESSED_DIR / "us_advanced_standardized_rwa.csv", index=False)
    return panel


def load_us_rwa_approach_panel() -> pd.DataFrame:
    path = PROCESSED_DIR / "us_advanced_standardized_rwa.csv"
    if not path.exists():
        raise FileNotFoundError(f"Processed Advanced vs Standardized RWA file not found: {path}")
    panel = pd.read_csv(path)
    return add_output_floor_fields(panel)


def write_output_floor_results(panel: pd.DataFrame) -> pd.DataFrame:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    table = add_output_floor_fields(panel).sort_values(["bank_id", "year"]).reset_index(drop=True)
    table.to_csv(OUTPUT_DIR / "advanced_vs_standardized_rwa.csv", index=False)
    return table
