"""US G-SIB payout ratios and a simple check against RWA growth and CET1."""

from __future__ import annotations

import pandas as pd
import statsmodels.formula.api as smf

from gsib_cet1.decompose import log_change


def payout_ratio(common_dividends, common_buybacks, net_income) -> float:
    """Shareholder payout divided by net income.

    The ratio is left missing when net income is missing or not positive,
    because a payout share of a loss is not a usable capital-distribution
    measure.
    """
    if pd.isna(common_dividends) or pd.isna(common_buybacks) or pd.isna(net_income):
        return float("nan")
    if float(net_income) <= 0:
        return float("nan")
    payout = float(common_dividends) + float(common_buybacks)
    if payout < 0:
        return float("nan")
    return payout / float(net_income)


def rwa_log_growth(rwa_t, rwa_lag) -> float:
    if pd.isna(rwa_t) or pd.isna(rwa_lag):
        return float("nan")
    return log_change(float(rwa_t), float(rwa_lag))


def cet1_ratio_change(cet1_t, cet1_lag) -> float:
    if pd.isna(cet1_t) or pd.isna(cet1_lag):
        return float("nan")
    return float(cet1_t) - float(cet1_lag)


def build_payout_panel(panel: pd.DataFrame, payouts: pd.DataFrame) -> pd.DataFrame:
    """Join US panel rows to extracted payouts and add annual changes."""
    us = panel.loc[panel["region"] == "US"].copy()
    keep = [
        "bank_id",
        "year",
        "common_dividends",
        "common_buybacks",
        "common_dividends_tag",
        "common_buybacks_tag",
        "dividend_method",
        "buyback_method",
        "source_url",
    ]
    pay_cols = [col for col in keep if col in payouts.columns]
    pay = payouts[pay_cols].copy()
    if "source_url" in pay.columns:
        pay = pay.rename(columns={"source_url": "payout_source_url"})
    merged = us.merge(pay, on=["bank_id", "year"], how="left")
    merged = merged.sort_values(["bank_id", "year"]).reset_index(drop=True)

    merged["shareholder_payout"] = merged["common_dividends"] + merged["common_buybacks"]
    merged["payout_ratio"] = [
        payout_ratio(div, buy, ni)
        for div, buy, ni in zip(
            merged["common_dividends"],
            merged["common_buybacks"],
            merged["net_income"],
        )
    ]

    merged["year_lag"] = merged.groupby("bank_id")["year"].shift(1)
    merged["rwa_lag"] = merged.groupby("bank_id")["rwa"].shift(1)
    merged["cet1_ratio_lag"] = merged.groupby("bank_id")["cet1_ratio"].shift(1)
    consecutive = merged["year_lag"] == merged["year"] - 1
    merged["dlog_rwa"] = [
        rwa_log_growth(rwa, lag) if ok else float("nan")
        for rwa, lag, ok in zip(merged["rwa"], merged["rwa_lag"], consecutive)
    ]
    merged["delta_cet1_ratio"] = [
        cet1_ratio_change(cet1, lag) if ok else float("nan")
        for cet1, lag, ok in zip(merged["cet1_ratio"], merged["cet1_ratio_lag"], consecutive)
    ]
    return merged


def _safe_corr(x: pd.Series, y: pd.Series) -> float:
    use = pd.concat([x, y], axis=1).dropna()
    if len(use) < 3:
        return float("nan")
    if use.iloc[:, 0].std() == 0 or use.iloc[:, 1].std() == 0:
        return float("nan")
    return float(use.iloc[:, 0].corr(use.iloc[:, 1]))


def payout_analysis_table(payout_panel: pd.DataFrame) -> pd.DataFrame:
    """Summary statistics, correlations, and small-sample OLS results."""
    changes = payout_panel.dropna(subset=["delta_cet1_ratio", "dlog_rwa"]).copy()
    usable = changes.dropna(subset=["payout_ratio"]).copy()

    rows: list[dict] = []
    rows.append(
        {
            "block": "overall",
            "model": "us_gsib_payout_check",
            "bank_id": "",
            "n": int(len(usable)),
            "n_banks": int(usable["bank_id"].nunique()) if len(usable) else 0,
            "mean_payout_ratio": float(usable["payout_ratio"].mean()) if len(usable) else float("nan"),
            "median_payout_ratio": float(usable["payout_ratio"].median()) if len(usable) else float("nan"),
            "mean_dlog_rwa": float(usable["dlog_rwa"].mean()) if len(usable) else float("nan"),
            "mean_delta_cet1_ratio": float(usable["delta_cet1_ratio"].mean()) if len(usable) else float("nan"),
            "mean_common_dividends": float(usable["common_dividends"].mean()) if len(usable) else float("nan"),
            "mean_common_buybacks": float(usable["common_buybacks"].mean()) if len(usable) else float("nan"),
            "corr_delta_cet1_payout": _safe_corr(usable["delta_cet1_ratio"], usable["payout_ratio"]),
            "corr_delta_cet1_rwa_growth": _safe_corr(usable["delta_cet1_ratio"], usable["dlog_rwa"]),
            "corr_payout_rwa_growth": _safe_corr(usable["payout_ratio"], usable["dlog_rwa"]),
            "payout_coef": float("nan"),
            "payout_se": float("nan"),
            "payout_pvalue": float("nan"),
            "rwa_growth_coef": float("nan"),
            "rwa_growth_se": float("nan"),
            "rwa_growth_pvalue": float("nan"),
            "r_squared": float("nan"),
            "intercept": float("nan"),
            "notes": (
                "US banks only. Payout ratio uses common dividends plus common buybacks "
                "over net income. Changes require consecutive years. Small N."
            ),
        }
    )

    for bank_id, grp in usable.groupby("bank_id"):
        rows.append(
            {
                "block": "bank",
                "model": "bank_means",
                "bank_id": bank_id,
                "n": int(len(grp)),
                "n_banks": 1,
                "mean_payout_ratio": float(grp["payout_ratio"].mean()),
                "median_payout_ratio": float(grp["payout_ratio"].median()),
                "mean_dlog_rwa": float(grp["dlog_rwa"].mean()),
                "mean_delta_cet1_ratio": float(grp["delta_cet1_ratio"].mean()),
                "mean_common_dividends": float(grp["common_dividends"].mean()),
                "mean_common_buybacks": float(grp["common_buybacks"].mean()),
                "corr_delta_cet1_payout": _safe_corr(grp["delta_cet1_ratio"], grp["payout_ratio"]),
                "corr_delta_cet1_rwa_growth": _safe_corr(grp["delta_cet1_ratio"], grp["dlog_rwa"]),
                "corr_payout_rwa_growth": _safe_corr(grp["payout_ratio"], grp["dlog_rwa"]),
                "payout_coef": float("nan"),
                "payout_se": float("nan"),
                "payout_pvalue": float("nan"),
                "rwa_growth_coef": float("nan"),
                "rwa_growth_se": float("nan"),
                "rwa_growth_pvalue": float("nan"),
                "r_squared": float("nan"),
                "intercept": float("nan"),
                "notes": "Bank-level means over consecutive years with a usable payout ratio.",
            }
        )

    specs = [
        (
            "ols_pooled",
            "delta_cet1_ratio ~ payout_ratio + dlog_rwa",
            "Pooled OLS. Descriptive only. Small N.",
        ),
        (
            "ols_bank_fe",
            "delta_cet1_ratio ~ payout_ratio + dlog_rwa + C(bank_id)",
            "OLS with bank fixed effects, equivalent to within-bank demeaning. Small N.",
        ),
    ]
    for name, formula, notes in specs:
        if len(usable) < 6:
            fit_n = 0
            rows.append(
                {
                    "block": "ols",
                    "model": name,
                    "bank_id": "",
                    "n": fit_n,
                    "n_banks": int(usable["bank_id"].nunique()) if len(usable) else 0,
                    "mean_payout_ratio": float("nan"),
                    "median_payout_ratio": float("nan"),
                    "mean_dlog_rwa": float("nan"),
                    "mean_delta_cet1_ratio": float("nan"),
                    "mean_common_dividends": float("nan"),
                    "mean_common_buybacks": float("nan"),
                    "corr_delta_cet1_payout": float("nan"),
                    "corr_delta_cet1_rwa_growth": float("nan"),
                    "corr_payout_rwa_growth": float("nan"),
                    "payout_coef": float("nan"),
                    "payout_se": float("nan"),
                    "payout_pvalue": float("nan"),
                    "rwa_growth_coef": float("nan"),
                    "rwa_growth_se": float("nan"),
                    "rwa_growth_pvalue": float("nan"),
                    "r_squared": float("nan"),
                    "intercept": float("nan"),
                    "notes": "Too few usable bank-years to estimate the regression.",
                }
            )
            continue
        fit = smf.ols(formula, data=usable).fit(cov_type="HC1")
        rows.append(
            {
                "block": "ols",
                "model": name,
                "bank_id": "",
                "n": int(fit.nobs),
                "n_banks": int(usable["bank_id"].nunique()),
                "mean_payout_ratio": float("nan"),
                "median_payout_ratio": float("nan"),
                "mean_dlog_rwa": float("nan"),
                "mean_delta_cet1_ratio": float("nan"),
                "mean_common_dividends": float("nan"),
                "mean_common_buybacks": float("nan"),
                "corr_delta_cet1_payout": float("nan"),
                "corr_delta_cet1_rwa_growth": float("nan"),
                "corr_payout_rwa_growth": float("nan"),
                "payout_coef": float(fit.params.get("payout_ratio", float("nan"))),
                "payout_se": float(fit.bse.get("payout_ratio", float("nan"))),
                "payout_pvalue": float(fit.pvalues.get("payout_ratio", float("nan"))),
                "rwa_growth_coef": float(fit.params.get("dlog_rwa", float("nan"))),
                "rwa_growth_se": float(fit.bse.get("dlog_rwa", float("nan"))),
                "rwa_growth_pvalue": float(fit.pvalues.get("dlog_rwa", float("nan"))),
                "r_squared": float(fit.rsquared),
                "intercept": float(fit.params.get("Intercept", float("nan"))),
                "notes": notes,
            }
        )
    return pd.DataFrame(rows)
