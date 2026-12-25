"""Summary statistics and simple capital-profitability regressions."""

from __future__ import annotations

import pandas as pd
import statsmodels.formula.api as smf


def sample_summary(panel: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (region, year), grp in panel.groupby(["region", "year"]):
        rows.append(
            {
                "region": region,
                "year": year,
                "n_banks": grp["bank_id"].nunique(),
                "cet1_ratio_mean": grp["cet1_ratio"].mean(),
                "cet1_ratio_median": grp["cet1_ratio"].median(),
                "roe_mean": grp["roe"].mean(),
                "roa_mean": grp["roa"].mean(),
            }
        )
    return pd.DataFrame(rows).sort_values(["region", "year"])


def bank_window_summary(panel: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for bank_id, grp in panel.groupby("bank_id"):
        grp = grp.sort_values("year")
        first = grp.iloc[0]
        last = grp.iloc[-1]
        rows.append(
            {
                "bank_id": bank_id,
                "bank_name": first["bank_name"],
                "region": first["region"],
                "year_start": int(first["year"]),
                "year_end": int(last["year"]),
                "cet1_ratio_start": first["cet1_ratio"],
                "cet1_ratio_end": last["cet1_ratio"],
                "cet1_ratio_change_pp": (last["cet1_ratio"] - first["cet1_ratio"]) * 100,
                "roe_mean": grp["roe"].mean(),
                "roa_mean": grp["roa"].mean(),
            }
        )
    return pd.DataFrame(rows).sort_values(["region", "bank_id"])


def decomposition_summary(decomp: pd.DataFrame) -> pd.DataFrame:
    use = decomp.dropna(subset=["numerator_contribution", "denominator_contribution"])
    rows = []
    for region, grp in use.groupby("region"):
        rows.append(
            {
                "region": region,
                "n_changes": len(grp),
                "mean_dlog_cet1_ratio": grp["dlog_cet1_ratio"].mean(),
                "mean_numerator_contribution": grp["numerator_contribution"].mean(),
                "mean_denominator_contribution": grp["denominator_contribution"].mean(),
                "median_numerator_contribution": grp["numerator_contribution"].median(),
                "median_denominator_contribution": grp["denominator_contribution"].median(),
                "share_capital_driven": (grp["numerator_contribution"].abs() >= grp["denominator_contribution"].abs()).mean(),
            }
        )
    rows.append(
        {
            "region": "ALL",
            "n_changes": len(use),
            "mean_dlog_cet1_ratio": use["dlog_cet1_ratio"].mean(),
            "mean_numerator_contribution": use["numerator_contribution"].mean(),
            "mean_denominator_contribution": use["denominator_contribution"].mean(),
            "median_numerator_contribution": use["numerator_contribution"].median(),
            "median_denominator_contribution": use["denominator_contribution"].median(),
            "share_capital_driven": (use["numerator_contribution"].abs() >= use["denominator_contribution"].abs()).mean(),
        }
    )
    return pd.DataFrame(rows)


def _fit_ols(formula: str, data: pd.DataFrame):
    return smf.ols(formula, data=data).fit(cov_type="HC1")


def profitability_regressions(panel: pd.DataFrame) -> pd.DataFrame:
    use = panel.dropna(subset=["roe", "cet1_ratio", "roa"]).copy()
    use["cet1_ratio_pct"] = use["cet1_ratio"] * 100
    specs = [
        ("roe_on_cet1_ols", "roe ~ cet1_ratio_pct", use),
        ("roa_on_cet1_ols", "roa ~ cet1_ratio_pct", use),
        ("roe_on_cet1_bank_fe", "roe ~ cet1_ratio_pct + C(bank_id)", use),
        ("roa_on_cet1_bank_fe", "roa ~ cet1_ratio_pct + C(bank_id)", use),
        ("roe_on_cet1_bank_year_fe", "roe ~ cet1_ratio_pct + C(bank_id) + C(year)", use),
    ]
    rows = []
    for name, formula, data in specs:
        fit = _fit_ols(formula, data)
        rows.append(
            {
                "model": name,
                "formula": formula,
                "n": int(fit.nobs),
                "r_squared": float(fit.rsquared),
                "cet1_coef": float(fit.params.get("cet1_ratio_pct", float("nan"))),
                "cet1_se": float(fit.bse.get("cet1_ratio_pct", float("nan"))),
                "cet1_pvalue": float(fit.pvalues.get("cet1_ratio_pct", float("nan"))),
                "intercept": float(fit.params.get("Intercept", float("nan"))),
            }
        )
    return pd.DataFrame(rows)


def lagged_profitability_regressions(panel: pd.DataFrame) -> pd.DataFrame:
    """OLS of ROE and ROA on prior-year CET1, with HC1 and bank-clustered SEs.

    The lag is kept only when the previous row for the same bank is the
    previous calendar year. Year gaps are left as missing and dropped.
    """
    df = panel.sort_values(["bank_id", "year"]).copy()
    df["year_lag"] = df.groupby("bank_id")["year"].shift(1)
    df["cet1_ratio_lag"] = df.groupby("bank_id")["cet1_ratio"].shift(1)
    consecutive = df["year_lag"] == df["year"] - 1
    df["cet1_ratio_lag1_pct"] = (df["cet1_ratio_lag"] * 100).where(consecutive)

    use = df.dropna(subset=["roe", "roa", "cet1_ratio_lag1_pct"]).copy()
    specs = [
        ("roe_on_lag1_cet1_ols", "roe ~ cet1_ratio_lag1_pct"),
        ("roa_on_lag1_cet1_ols", "roa ~ cet1_ratio_lag1_pct"),
        ("roe_on_lag1_cet1_bank_fe", "roe ~ cet1_ratio_lag1_pct + C(bank_id)"),
        ("roa_on_lag1_cet1_bank_fe", "roa ~ cet1_ratio_lag1_pct + C(bank_id)"),
        ("roe_on_lag1_cet1_bank_year_fe", "roe ~ cet1_ratio_lag1_pct + C(bank_id) + C(year)"),
        ("roa_on_lag1_cet1_bank_year_fe", "roa ~ cet1_ratio_lag1_pct + C(bank_id) + C(year)"),
    ]
    rows = []
    n_banks = int(use["bank_id"].nunique())
    for name, formula in specs:
        fit_hc1 = smf.ols(formula, data=use).fit(cov_type="HC1")
        fit_cluster = smf.ols(formula, data=use).fit(
            cov_type="cluster",
            cov_kwds={"groups": use["bank_id"]},
        )
        rows.append(
            {
                "model": name,
                "formula": formula,
                "n": int(fit_hc1.nobs),
                "n_banks": n_banks,
                "r_squared": float(fit_hc1.rsquared),
                "cet1_lag1_coef": float(fit_hc1.params.get("cet1_ratio_lag1_pct", float("nan"))),
                "cet1_lag1_se_hc1": float(fit_hc1.bse.get("cet1_ratio_lag1_pct", float("nan"))),
                "cet1_lag1_pvalue_hc1": float(fit_hc1.pvalues.get("cet1_ratio_lag1_pct", float("nan"))),
                "cet1_lag1_se_cluster": float(fit_cluster.bse.get("cet1_ratio_lag1_pct", float("nan"))),
                "cet1_lag1_pvalue_cluster": float(
                    fit_cluster.pvalues.get("cet1_ratio_lag1_pct", float("nan"))
                ),
                "intercept": float(fit_hc1.params.get("Intercept", float("nan"))),
            }
        )
    return pd.DataFrame(rows)
