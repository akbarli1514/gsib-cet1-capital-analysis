"""Log-change decomposition of CET1 ratio movements.

If the CET1 ratio is r = C / RWA, then

    log(r_t) - log(r_{t-1}) = log(C_t) - log(C_{t-1}) - (log(RWA_t) - log(RWA_{t-1})).

The first term on the right is the numerator (capital) contribution. The second
term, with the minus sign, is the denominator (RWA) contribution. This is the
standard accounting identity used in the Basel III capital-adjustment literature,
including Cohen and Scatigna (2016).
"""

from __future__ import annotations

import math

import pandas as pd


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
