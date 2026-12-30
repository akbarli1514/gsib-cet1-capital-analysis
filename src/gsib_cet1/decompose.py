"""Log-change decomposition of CET1 ratio movements.

If the CET1 ratio is r = C / RWA, then

    log(r_t) - log(r_{t-1}) = log(C_t) - log(C_{t-1}) - (log(RWA_t) - log(RWA_{t-1})).

The first term on the right is the numerator (capital) contribution. The second
term, with the minus sign, is the denominator (RWA) contribution. This is the
standard accounting identity used in the Basel III capital-adjustment literature,
including Cohen and Scatigna (2016).

A three-way split uses total assets A and RWA density d = RWA / A:

    r = C / A / d

    d log(r) = d log(C) - d log(A) - d log(d)

The three terms are the capital, exposure and density contributions.

The same identity can use Basel III supplementary leverage exposure E in place
of total assets:

    r = C / E / (RWA / E)

    d log(r) = d log(C) - d log(E) - d log(RWA / E)
"""

from __future__ import annotations

import math
from itertools import permutations

import pandas as pd

THREE_WAY_SUBPERIODS = (
    ("2016-2019", 2016, 2019),
    ("2020-2021", 2020, 2021),
    ("2022-2025", 2022, 2025),
    ("full_sample", None, None),
)

_LOG_EPS = 1e-12


def log_change(new: float, old: float) -> float:
    if old is None or new is None:
        return float("nan")
    if old <= 0 or new <= 0:
        return float("nan")
    return math.log(new) - math.log(old)


def decompose_ratio_change(
    cet1_capital_t: float,
    cet1_capital_lag: float,
    rwa_t: float,
    rwa_lag: float,
) -> dict[str, float]:
    d_capital = log_change(cet1_capital_t, cet1_capital_lag)
    d_rwa = log_change(rwa_t, rwa_lag)
    ratio_t = cet1_capital_t / rwa_t if rwa_t else float("nan")
    ratio_lag = cet1_capital_lag / rwa_lag if rwa_lag else float("nan")
    d_ratio = log_change(ratio_t, ratio_lag)
    rwa_contribution = -d_rwa if pd.notna(d_rwa) else float("nan")
    residual = (
        d_ratio - d_capital - rwa_contribution
        if all(pd.notna(x) for x in (d_ratio, d_capital, rwa_contribution))
        else float("nan")
    )
    return {
        "cet1_ratio_computed_t": ratio_t,
        "cet1_ratio_computed_lag": ratio_lag,
        "dlog_cet1_ratio": d_ratio,
        "dlog_cet1_capital": d_capital,
        "dlog_rwa": d_rwa,
        "numerator_contribution": d_capital,
        "denominator_contribution": rwa_contribution,
        "decomposition_residual": residual,
    }


def add_decomposition(panel: pd.DataFrame) -> pd.DataFrame:
    df = panel.sort_values(["bank_id", "year"]).copy()
    rows = []
    for _, grp in df.groupby("bank_id", sort=False):
        grp = grp.sort_values("year")
        prev = None
        for rec in grp.to_dict("records"):
            out = dict(rec)
            can_decompose = (
                prev is not None
                and rec["year"] == prev["year"] + 1
                and pd.notna(rec.get("cet1_capital"))
                and pd.notna(rec.get("rwa"))
                and pd.notna(prev.get("cet1_capital"))
                and pd.notna(prev.get("rwa"))
            )
            if can_decompose:
                parts = decompose_ratio_change(
                    rec["cet1_capital"],
                    prev["cet1_capital"],
                    rec["rwa"],
                    prev["rwa"],
                )
                out.update(parts)
                out["year_lag"] = prev["year"]
            else:
                out.update(
                    {
                        "cet1_ratio_computed_t": (
                            rec["cet1_capital"] / rec["rwa"]
                            if pd.notna(rec.get("cet1_capital")) and pd.notna(rec.get("rwa")) and rec.get("rwa")
                            else float("nan")
                        ),
                        "cet1_ratio_computed_lag": float("nan"),
                        "dlog_cet1_ratio": float("nan"),
                        "dlog_cet1_capital": float("nan"),
                        "dlog_rwa": float("nan"),
                        "numerator_contribution": float("nan"),
                        "denominator_contribution": float("nan"),
                        "decomposition_residual": float("nan"),
                        "year_lag": float("nan"),
                    }
                )
            rows.append(out)
            prev = rec
    return pd.DataFrame(rows)


def _finite_positive(value) -> bool:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(number) and number > 0


def rwa_density(rwa, total_assets) -> float:
    if not _finite_positive(rwa) or not _finite_positive(total_assets):
        return float("nan")
    return float(rwa) / float(total_assets)


def _ratio_from_parts(capital: float, assets: float, density: float) -> float:
    return float(capital) / (float(assets) * float(density))


def shapley_pp_attribution(
    cet1_capital_t: float,
    cet1_capital_lag: float,
    total_assets_t: float,
    total_assets_lag: float,
    density_t: float,
    density_lag: float,
) -> dict[str, float]:
    """Shapley split of the CET1 ratio change, in percentage points.

    The ratio is capital / (total assets * RWA density). Each factor is
    switched from its lag value to its current value. The Shapley value
    averages the marginal contribution over the six orders.
    """
    lag = {
        "capital": float(cet1_capital_lag),
        "exposure": float(total_assets_lag),
        "density": float(density_lag),
    }
    now = {
        "capital": float(cet1_capital_t),
        "exposure": float(total_assets_t),
        "density": float(density_t),
    }
    contrib = {"capital": 0.0, "exposure": 0.0, "density": 0.0}
    orders = list(permutations(("capital", "exposure", "density")))
    for order in orders:
        state = dict(lag)
        previous = _ratio_from_parts(state["capital"], state["exposure"], state["density"])
        for player in order:
            state[player] = now[player]
            current = _ratio_from_parts(state["capital"], state["exposure"], state["density"])
            contrib[player] += (current - previous) * 100.0
            previous = current
    n_orders = float(len(orders))
    return {key: value / n_orders for key, value in contrib.items()}


def attribute_percentage_points(
    capital_contrib: float,
    exposure_contrib: float,
    density_contrib: float,
    delta_log_cet1_ratio: float,
    delta_cet1_ratio_pp: float,
    shapley: dict[str, float] | None = None,
) -> dict[str, float | str]:
    """Map log contributions onto CET1 percentage points.

    When the log change in the ratio is not zero, each log contribution is
    scaled by delta_cet1_ratio_pp / delta_log_cet1_ratio. When the log change
    is zero, the Shapley split of the level change is used if it is supplied.
    """
    missing = {
        "capital_contrib_pp": float("nan"),
        "exposure_contrib_pp": float("nan"),
        "density_contrib_pp": float("nan"),
        "pp_attribution_method": "",
        "pp_attribution_residual": float("nan"),
    }
    parts = (capital_contrib, exposure_contrib, density_contrib, delta_log_cet1_ratio, delta_cet1_ratio_pp)
    if any(pd.isna(x) for x in parts):
        return missing
    if abs(float(delta_log_cet1_ratio)) > _LOG_EPS:
        scale = float(delta_cet1_ratio_pp) / float(delta_log_cet1_ratio)
        capital_pp = float(capital_contrib) * scale
        exposure_pp = float(exposure_contrib) * scale
        density_pp = float(density_contrib) * scale
        method = "scale"
    elif shapley is not None:
        capital_pp = float(shapley["capital"])
        exposure_pp = float(shapley["exposure"])
        density_pp = float(shapley["density"])
        method = "shapley"
    elif abs(float(delta_cet1_ratio_pp)) <= _LOG_EPS:
        capital_pp = 0.0
        exposure_pp = 0.0
        density_pp = 0.0
        method = "zero"
    else:
        return missing
    residual = capital_pp + exposure_pp + density_pp - float(delta_cet1_ratio_pp)
    return {
        "capital_contrib_pp": capital_pp,
        "exposure_contrib_pp": exposure_pp,
        "density_contrib_pp": density_pp,
        "pp_attribution_method": method,
        "pp_attribution_residual": residual,
    }


def decompose_three_way_change(
    cet1_capital_t: float,
    cet1_capital_lag: float,
    rwa_t: float,
    rwa_lag: float,
    total_assets_t: float,
    total_assets_lag: float,
) -> dict[str, float | str]:
    """Exact three-way log decomposition of one annual CET1 ratio change."""
    empty = {
        "cet1_ratio_t": float("nan"),
        "cet1_ratio_lag": float("nan"),
        "rwa_density_t": float("nan"),
        "rwa_density_lag": float("nan"),
        "delta_cet1_ratio": float("nan"),
        "delta_cet1_ratio_pp": float("nan"),
        "delta_log_cet1_ratio": float("nan"),
        "delta_log_cet1_capital": float("nan"),
        "delta_log_total_assets": float("nan"),
        "delta_log_rwa": float("nan"),
        "delta_log_rwa_density": float("nan"),
        "capital_contrib": float("nan"),
        "exposure_contrib": float("nan"),
        "density_contrib": float("nan"),
        "decomposition_residual": float("nan"),
        "capital_contrib_pp": float("nan"),
        "exposure_contrib_pp": float("nan"),
        "density_contrib_pp": float("nan"),
        "pp_attribution_method": "",
        "pp_attribution_residual": float("nan"),
    }
    values = (
        cet1_capital_t,
        cet1_capital_lag,
        rwa_t,
        rwa_lag,
        total_assets_t,
        total_assets_lag,
    )
    if not all(_finite_positive(v) for v in values):
        return empty

    density_t = rwa_density(rwa_t, total_assets_t)
    density_lag = rwa_density(rwa_lag, total_assets_lag)
    ratio_t = float(cet1_capital_t) / float(rwa_t)
    ratio_lag = float(cet1_capital_lag) / float(rwa_lag)
    d_capital = log_change(float(cet1_capital_t), float(cet1_capital_lag))
    d_assets = log_change(float(total_assets_t), float(total_assets_lag))
    d_rwa = log_change(float(rwa_t), float(rwa_lag))
    d_density = log_change(density_t, density_lag)
    d_ratio = log_change(ratio_t, ratio_lag)
    capital_contrib = d_capital
    exposure_contrib = -d_assets if pd.notna(d_assets) else float("nan")
    density_contrib = -d_density if pd.notna(d_density) else float("nan")
    residual = (
        d_ratio - capital_contrib - exposure_contrib - density_contrib
        if all(pd.notna(x) for x in (d_ratio, capital_contrib, exposure_contrib, density_contrib))
        else float("nan")
    )
    delta_pp = (ratio_t - ratio_lag) * 100.0
    shapley = shapley_pp_attribution(
        cet1_capital_t,
        cet1_capital_lag,
        total_assets_t,
        total_assets_lag,
        density_t,
        density_lag,
    )
    pp = attribute_percentage_points(
        capital_contrib,
        exposure_contrib,
        density_contrib,
        d_ratio,
        delta_pp,
        shapley=shapley,
    )
    out = {
        "cet1_ratio_t": ratio_t,
        "cet1_ratio_lag": ratio_lag,
        "rwa_density_t": density_t,
        "rwa_density_lag": density_lag,
        "delta_cet1_ratio": ratio_t - ratio_lag,
        "delta_cet1_ratio_pp": delta_pp,
        "delta_log_cet1_ratio": d_ratio,
        "delta_log_cet1_capital": d_capital,
        "delta_log_total_assets": d_assets,
        "delta_log_rwa": d_rwa,
        "delta_log_rwa_density": d_density,
        "capital_contrib": capital_contrib,
        "exposure_contrib": exposure_contrib,
        "density_contrib": density_contrib,
        "decomposition_residual": residual,
    }
    out.update(pp)
    return out


def _coverage_note(region: str, year: int) -> str:
    if region == "US":
        return (
            "US 10-K XBRL: CET1 capital and RWA from the selected Standardized "
            "or Advanced approach; total assets from us-gaap:Assets."
        )
    if region in {"EU", "UK"}:
        if year < 2018:
            return (
                "EBA Transparency Exercise total assets are missing before 2018, "
                "so the three-way split is not computed."
            )
        return (
            "EBA Transparency Exercise: fully loaded CET1, total risk exposure "
            "amount, and total assets. Total assets are a balance-sheet proxy "
            "for leverage exposure."
        )
    return "Coverage note unavailable."


def add_three_way_decomposition(panel: pd.DataFrame) -> pd.DataFrame:
    """Annual three-way CET1 decomposition for consecutive bank-years."""
    df = panel.sort_values(["bank_id", "year"]).copy()
    rows = []
    for _, grp in df.groupby("bank_id", sort=False):
        grp = grp.sort_values("year")
        prev = None
        for rec in grp.to_dict("records"):
            out = {
                "bank_id": rec.get("bank_id"),
                "bank_name": rec.get("bank_name"),
                "country": rec.get("country"),
                "region": rec.get("region"),
                "year": rec.get("year"),
                "year_lag": float("nan"),
                "cet1_capital": rec.get("cet1_capital"),
                "rwa": rec.get("rwa"),
                "total_assets": rec.get("total_assets"),
                "total_assets_tag": rec.get("total_assets_tag"),
                "capital_approach": rec.get("capital_approach"),
                "source": rec.get("source"),
                "source_url": rec.get("source_url"),
                "extraction_date": rec.get("extraction_date"),
                "coverage_note": _coverage_note(str(rec.get("region") or ""), int(rec.get("year") or 0)),
            }
            consecutive = prev is not None and rec.get("year") == prev.get("year") + 1
            if consecutive:
                parts = decompose_three_way_change(
                    rec.get("cet1_capital"),
                    prev.get("cet1_capital"),
                    rec.get("rwa"),
                    prev.get("rwa"),
                    rec.get("total_assets"),
                    prev.get("total_assets"),
                )
                out.update(parts)
                out["year_lag"] = prev.get("year")
                out["cet1_capital_lag"] = prev.get("cet1_capital")
                out["rwa_lag"] = prev.get("rwa")
                out["total_assets_lag"] = prev.get("total_assets")
            else:
                out.update(
                    decompose_three_way_change(
                        float("nan"),
                        float("nan"),
                        float("nan"),
                        float("nan"),
                        float("nan"),
                        float("nan"),
                    )
                )
                if _finite_positive(rec.get("cet1_capital")) and _finite_positive(rec.get("rwa")):
                    out["cet1_ratio_t"] = float(rec["cet1_capital"]) / float(rec["rwa"])
                if _finite_positive(rec.get("rwa")) and _finite_positive(rec.get("total_assets")):
                    out["rwa_density_t"] = rwa_density(rec.get("rwa"), rec.get("total_assets"))
                out["cet1_capital_lag"] = float("nan")
                out["rwa_lag"] = float("nan")
                out["total_assets_lag"] = float("nan")
            rows.append(out)
            prev = rec
    return pd.DataFrame(rows)


LEVERAGE_SUBPERIODS = THREE_WAY_SUBPERIODS


def add_leverage_exposure_decomposition(
    panel: pd.DataFrame,
    leverage: pd.DataFrame,
) -> pd.DataFrame:
    """US three-way CET1 split using SLR leverage exposure instead of total assets."""
    us = panel[panel["region"] == "US"].copy()
    keep = [
        "bank_id",
        "year",
        "leverage_exposure",
        "leverage_exposure_tag",
        "leverage_exposure_method",
        "supplementary_leverage_ratio",
        "tier1_capital",
        "implied_slr",
        "slr_reconciliation_gap",
        "source_url",
        "extraction_date",
        "coverage_note",
    ]
    lev = leverage[[col for col in keep if col in leverage.columns]].copy()
    merged = us.merge(lev, on=["bank_id", "year"], how="left", suffixes=("", "_lev"))
    if "source_url_lev" in merged.columns:
        merged["source_url"] = merged["source_url_lev"].fillna(merged["source_url"])
    if "extraction_date_lev" in merged.columns:
        merged["extraction_date"] = merged["extraction_date_lev"].fillna(merged["extraction_date"])
    work = merged.copy()
    work["total_assets"] = work["leverage_exposure"]
    work["total_assets_tag"] = work.get("leverage_exposure_tag")
    decomp = add_three_way_decomposition(work)
    extra_cols = [
        "bank_id",
        "year",
        "leverage_exposure",
        "leverage_exposure_tag",
        "leverage_exposure_method",
        "supplementary_leverage_ratio",
        "tier1_capital",
        "implied_slr",
        "slr_reconciliation_gap",
        "total_assets",
        "coverage_note",
    ]
    extra = merged[[col for col in extra_cols if col in merged.columns]].rename(
        columns={"total_assets": "on_balance_sheet_assets", "coverage_note": "leverage_coverage_note"}
    )
    out = decomp.drop(columns=["total_assets", "total_assets_tag", "total_assets_lag"], errors="ignore")
    out = out.merge(extra, on=["bank_id", "year"], how="left")
    if "leverage_coverage_note" not in out.columns:
        out["leverage_coverage_note"] = pd.NA
    lag = extra.rename(
        columns={
            "year": "year_lag",
            "leverage_exposure": "leverage_exposure_lag",
            "on_balance_sheet_assets": "on_balance_sheet_assets_lag",
        }
    )[["bank_id", "year_lag", "leverage_exposure_lag"]]
    out = out.merge(lag, on=["bank_id", "year_lag"], how="left")
    out["rwa_density_t"] = [
        rwa_density(rwa, exposure)
        for rwa, exposure in zip(out["rwa"], out["leverage_exposure"])
    ]
    out["rwa_density_lag"] = [
        rwa_density(rwa, exposure)
        for rwa, exposure in zip(out["rwa_lag"], out["leverage_exposure_lag"])
    ]
    out["delta_log_leverage_exposure"] = out["delta_log_total_assets"]
    out["coverage_note"] = out["leverage_coverage_note"].fillna(
        "US 10-K XBRL: CET1 capital and RWA from the selected approach; "
        "exposure is the Basel III supplementary leverage exposure."
    )
    out["decomposition_basis"] = "leverage_exposure"
    return out.drop(columns=["delta_log_total_assets", "leverage_coverage_note"], errors="ignore")


def leverage_exposure_decomposition_summary(decomp: pd.DataFrame) -> pd.DataFrame:
    """Bank and US totals for the leverage-exposure three-way split."""
    summary = three_way_decomposition_summary(decomp)
    summary["coverage_note"] = (
        "US G-SIBs. Exposure is the Basel III supplementary leverage exposure "
        "from Form 10-K XBRL. State Street does not tag the SLR denominator. "
        "Coverage starts when each bank first tags the exposure."
    )
    summary["decomposition_basis"] = "leverage_exposure"
    return summary


def overlapping_driver_comparison(
    asset_decomp: pd.DataFrame,
    leverage_decomp: pd.DataFrame,
) -> pd.DataFrame:
    """Mean asset-based and exposure-based drivers on the same US bank-years."""
    asset = asset_decomp.dropna(
        subset=["capital_contrib_pp", "exposure_contrib_pp", "density_contrib_pp"]
    ).copy()
    lev = leverage_decomp.dropna(
        subset=["capital_contrib_pp", "exposure_contrib_pp", "density_contrib_pp"]
    ).copy()
    keys = ["bank_id", "year"]
    overlap = lev[keys].merge(asset[keys], on=keys, how="inner")
    asset_use = asset.merge(overlap, on=keys, how="inner")
    lev_use = lev.merge(overlap, on=keys, how="inner")

    def _block(basis: str, grp: pd.DataFrame) -> dict:
        return {
            "decomposition_basis": basis,
            "n_changes": int(len(grp)),
            "n_banks": int(grp["bank_id"].nunique()) if len(grp) else 0,
            "year_start": int(grp["year"].min()) if len(grp) else pd.NA,
            "year_end": int(grp["year"].max()) if len(grp) else pd.NA,
            "mean_delta_cet1_ratio_pp": float(grp["delta_cet1_ratio_pp"].mean()) if len(grp) else float("nan"),
            "mean_capital_contrib_pp": float(grp["capital_contrib_pp"].mean()) if len(grp) else float("nan"),
            "mean_exposure_contrib_pp": float(grp["exposure_contrib_pp"].mean()) if len(grp) else float("nan"),
            "mean_density_contrib_pp": float(grp["density_contrib_pp"].mean()) if len(grp) else float("nan"),
            "mean_delta_log_cet1_ratio": float(grp["delta_log_cet1_ratio"].mean()) if len(grp) else float("nan"),
            "mean_capital_contrib": float(grp["capital_contrib"].mean()) if len(grp) else float("nan"),
            "mean_exposure_contrib": float(grp["exposure_contrib"].mean()) if len(grp) else float("nan"),
            "mean_density_contrib": float(grp["density_contrib"].mean()) if len(grp) else float("nan"),
            "max_abs_log_residual": float(grp["decomposition_residual"].abs().max()) if len(grp) else float("nan"),
        }

    rows = [
        _block("total_assets_overlap", asset_use),
        _block("leverage_exposure", lev_use),
    ]
    return pd.DataFrame(rows)


def _window_mask(years: pd.Series, start: int | None, end: int | None) -> pd.Series:
    mask = pd.Series(True, index=years.index)
    if start is not None:
        mask &= years >= start
    if end is not None:
        mask &= years <= end
    return mask


def three_way_decomposition_summary(decomp: pd.DataFrame) -> pd.DataFrame:
    """Bank and group totals by sub-period, in log points and CET1 percentage points."""
    use = decomp.dropna(
        subset=["capital_contrib", "exposure_contrib", "density_contrib", "delta_log_cet1_ratio"]
    ).copy()
    rows: list[dict] = []

    def _append(block: str, bank_id: str, bank_name: str, region: str, subperiod: str, grp: pd.DataFrame, note: str):
        if grp.empty:
            rows.append(
                {
                    "block": block,
                    "bank_id": bank_id,
                    "bank_name": bank_name,
                    "region": region,
                    "subperiod": subperiod,
                    "year_start": pd.NA,
                    "year_end": pd.NA,
                    "n_changes": 0,
                    "n_banks": 0,
                    "sum_delta_log_cet1_ratio": float("nan"),
                    "sum_capital_contrib": float("nan"),
                    "sum_exposure_contrib": float("nan"),
                    "sum_density_contrib": float("nan"),
                    "mean_delta_log_cet1_ratio": float("nan"),
                    "mean_capital_contrib": float("nan"),
                    "mean_exposure_contrib": float("nan"),
                    "mean_density_contrib": float("nan"),
                    "sum_delta_cet1_ratio_pp": float("nan"),
                    "sum_capital_contrib_pp": float("nan"),
                    "sum_exposure_contrib_pp": float("nan"),
                    "sum_density_contrib_pp": float("nan"),
                    "mean_delta_cet1_ratio_pp": float("nan"),
                    "mean_capital_contrib_pp": float("nan"),
                    "mean_exposure_contrib_pp": float("nan"),
                    "mean_density_contrib_pp": float("nan"),
                    "max_abs_log_residual": float("nan"),
                    "max_abs_pp_residual": float("nan"),
                    "coverage_note": note,
                }
            )
            return
        rows.append(
            {
                "block": block,
                "bank_id": bank_id,
                "bank_name": bank_name,
                "region": region,
                "subperiod": subperiod,
                "year_start": int(grp["year"].min()),
                "year_end": int(grp["year"].max()),
                "n_changes": int(len(grp)),
                "n_banks": int(grp["bank_id"].nunique()),
                "sum_delta_log_cet1_ratio": float(grp["delta_log_cet1_ratio"].sum()),
                "sum_capital_contrib": float(grp["capital_contrib"].sum()),
                "sum_exposure_contrib": float(grp["exposure_contrib"].sum()),
                "sum_density_contrib": float(grp["density_contrib"].sum()),
                "mean_delta_log_cet1_ratio": float(grp["delta_log_cet1_ratio"].mean()),
                "mean_capital_contrib": float(grp["capital_contrib"].mean()),
                "mean_exposure_contrib": float(grp["exposure_contrib"].mean()),
                "mean_density_contrib": float(grp["density_contrib"].mean()),
                "sum_delta_cet1_ratio_pp": float(grp["delta_cet1_ratio_pp"].sum()),
                "sum_capital_contrib_pp": float(grp["capital_contrib_pp"].sum()),
                "sum_exposure_contrib_pp": float(grp["exposure_contrib_pp"].sum()),
                "sum_density_contrib_pp": float(grp["density_contrib_pp"].sum()),
                "mean_delta_cet1_ratio_pp": float(grp["delta_cet1_ratio_pp"].mean()),
                "mean_capital_contrib_pp": float(grp["capital_contrib_pp"].mean()),
                "mean_exposure_contrib_pp": float(grp["exposure_contrib_pp"].mean()),
                "mean_density_contrib_pp": float(grp["density_contrib_pp"].mean()),
                "max_abs_log_residual": float(grp["decomposition_residual"].abs().max()),
                "max_abs_pp_residual": float(grp["pp_attribution_residual"].abs().max()),
                "coverage_note": note,
            }
        )

    notes = {
        "US": (
            "US G-SIBs, 2015-2025 10-K XBRL. Total assets are us-gaap:Assets, "
            "a public balance-sheet proxy for Basel III leverage exposure."
        ),
        "EU": (
            "EU G-SIBs. EBA total assets start in 2018, so the first usable "
            "change is 2019. The EU window ends in 2024."
        ),
        "UK": (
            "UK G-SIBs. EBA total assets are available for 2018-2019 only, "
            "so the only usable change is 2019."
        ),
        "ALL": (
            "Pooled usable changes. US coverage is 2016-2025. EU coverage is "
            "2019-2024. UK coverage is 2019 only."
        ),
    }

    bank_meta = (
        decomp[["bank_id", "bank_name", "region"]]
        .drop_duplicates()
        .sort_values(["region", "bank_id"])
    )
    for rec in bank_meta.to_dict("records"):
        bank_use = use[use["bank_id"] == rec["bank_id"]]
        for name, start, end in THREE_WAY_SUBPERIODS:
            window = bank_use[_window_mask(bank_use["year"], start, end)]
            note = notes.get(rec["region"], "")
            if rec["region"] in {"EU", "UK"} and name == "2016-2019":
                note = notes[rec["region"]]
            _append("bank", rec["bank_id"], rec["bank_name"], rec["region"], name, window, note)

    for region, grp in use.groupby("region"):
        for name, start, end in THREE_WAY_SUBPERIODS:
            window = grp[_window_mask(grp["year"], start, end)]
            _append("region", "", "", region, name, window, notes.get(region, ""))

    for name, start, end in THREE_WAY_SUBPERIODS:
        window = use[_window_mask(use["year"], start, end)]
        _append("all", "", "", "ALL", name, window, notes["ALL"])

    return pd.DataFrame(rows)
