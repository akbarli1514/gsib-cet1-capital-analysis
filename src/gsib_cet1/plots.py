"""Charts for the CET1 panel."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from gsib_cet1.config import OUTPUT_DIR


def _style():
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.grid": True,
            "grid.alpha": 0.25,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "font.size": 10,
        }
    )


def plot_cet1_trajectory(panel: pd.DataFrame, path: Path | None = None) -> Path:
    _style()
    path = path or (OUTPUT_DIR / "cet1_trajectory.png")
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 5.6), sharey=True)
    groups = [
        (panel["region"] == "US", "US G-SIBs, Standardized CET1"),
        (panel["region"].isin(["EU", "UK"]), "EU and UK G-SIBs, fully loaded CET1"),
    ]
    for ax, (mask, title) in zip(axes, groups):
        sub = panel[mask]
        for bank_id, grp in sub.groupby("bank_id"):
            grp = grp.sort_values("year")
            ax.plot(grp["year"], grp["cet1_ratio"] * 100, marker="o", linewidth=1.5, label=bank_id)
        mean = sub.groupby("year")["cet1_ratio"].mean() * 100
        ax.plot(mean.index, mean.values, color="black", linewidth=2.2, linestyle="--", label="Mean")
        ax.set_title(title)
        ax.set_xlabel("Year")
        ax.legend(fontsize=8, frameon=False, ncol=2)
    axes[0].set_ylabel("CET1 ratio (%)")
    fig.suptitle("CET1 capital ratios, year-end")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_decomposition(decomp: pd.DataFrame, path: Path | None = None) -> Path:
    _style()
    path = path or (OUTPUT_DIR / "cet1_capital_rwa_decomposition.png")
    use = decomp.dropna(subset=["numerator_contribution", "denominator_contribution"]).copy()
    bank = (
        use.groupby(["bank_id", "region"], as_index=False)[
            ["numerator_contribution", "denominator_contribution", "dlog_cet1_ratio"]
        ]
        .mean()
        .sort_values(["region", "bank_id"])
    )
    fig, ax = plt.subplots(figsize=(10.8, 6.0))
    x = np.arange(len(bank))
    width = 0.38
    ax.bar(x - width / 2, bank["numerator_contribution"] * 100, width, label="Capital accumulation (numerator)", color="#1f4e79")
    ax.bar(x + width / 2, bank["denominator_contribution"] * 100, width, label="RWA change (denominator)", color="#c47b2b")
    ax.plot(x, bank["dlog_cet1_ratio"] * 100, color="black", marker="o", linewidth=1, label="Log change in CET1 ratio")
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xticks(list(x))
    ax.set_xticklabels(bank["bank_id"], rotation=45, ha="right")
    ax.set_ylabel("Average annual contribution (log points x 100)")
    ax.set_title("Average annual CET1 ratio change: capital vs RWA")
    ax.legend(frameon=False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def _diverging_stack(ax, x, series_map, width=0.72):
    """Stack positive and negative contributions separately so mixed signs stay readable."""
    pos_bottom = np.zeros(len(x))
    neg_bottom = np.zeros(len(x))
    handles = []
    for label, values, color in series_map:
        values = np.asarray(values, dtype=float)
        pos = np.where(values > 0, values, 0.0)
        neg = np.where(values < 0, values, 0.0)
        bars_pos = ax.bar(x, pos, width, bottom=pos_bottom, color=color, label=label, zorder=2)
        ax.bar(x, neg, width, bottom=neg_bottom, color=color, zorder=2)
        pos_bottom = pos_bottom + pos
        neg_bottom = neg_bottom + neg
        handles.append(bars_pos)
    return handles


def plot_three_way_decomposition(decomp: pd.DataFrame, path: Path | None = None) -> Path:
    """Stacked bars of cumulative CET1 ratio drivers by bank."""
    _style()
    path = path or (OUTPUT_DIR / "cet1_decomposition.png")
    use = decomp.dropna(
        subset=["capital_contrib_pp", "exposure_contrib_pp", "density_contrib_pp"]
    ).copy()
    us = (
        use[use["region"] == "US"]
        .groupby(["bank_id", "bank_name"], as_index=False)[
            ["capital_contrib_pp", "exposure_contrib_pp", "density_contrib_pp", "delta_cet1_ratio_pp"]
        ]
        .sum()
        .sort_values("bank_id")
    )
    eu = (
        use[use["region"] == "EU"]
        .groupby(["bank_id", "bank_name"], as_index=False)[
            ["capital_contrib_pp", "exposure_contrib_pp", "density_contrib_pp", "delta_cet1_ratio_pp"]
        ]
        .sum()
        .sort_values("bank_id")
    )

    n_panels = 1 + int(not eu.empty)
    fig, axes = plt.subplots(
        1,
        n_panels,
        figsize=(12.4 if n_panels == 2 else 10.6, 6.4),
        sharey=False,
    )
    if n_panels == 1:
        axes = [axes]

    colors = {
        "capital": "#1f4e79",
        "exposure": "#c47b2b",
        "density": "#2e7d4f",
    }
    panels = [
        (axes[0], us, "US G-SIBs, 2016-2025", "Change from 2015 to 2025"),
    ]
    if n_panels == 2:
        panels.append((axes[1], eu, "EU G-SIBs, 2019-2024", "Change from 2018 to 2024"))

    for ax, bank, title, subtitle in panels:
        x = np.arange(len(bank))
        series_map = [
            ("CET1 capital", bank["capital_contrib_pp"], colors["capital"]),
            ("Total assets (exposure)", bank["exposure_contrib_pp"], colors["exposure"]),
            ("RWA density", bank["density_contrib_pp"], colors["density"]),
        ]
        _diverging_stack(ax, x, series_map)
        ax.plot(
            x,
            bank["delta_cet1_ratio_pp"],
            color="black",
            marker="o",
            linewidth=1.2,
            markersize=5,
            label="CET1 ratio change",
            zorder=3,
        )
        ax.axhline(0, color="black", linewidth=0.8, zorder=1)
        ax.set_xticks(list(x))
        ax.set_xticklabels(bank["bank_id"], rotation=0)
        ax.set_title(f"{title}\n{subtitle}", fontsize=11)
        ax.set_xlabel("Bank")
        ymin = min(
            0.0,
            float(
                np.nanmin(
                    [
                        bank["capital_contrib_pp"].min(),
                        bank["exposure_contrib_pp"].min(),
                        bank["density_contrib_pp"].min(),
                        bank["delta_cet1_ratio_pp"].min(),
                        (
                            bank[["capital_contrib_pp", "exposure_contrib_pp", "density_contrib_pp"]]
                            .clip(upper=0)
                            .sum(axis=1)
                            .min()
                        ),
                    ]
                )
            ),
        )
        ymax = max(
            0.0,
            float(
                np.nanmax(
                    [
                        bank["capital_contrib_pp"].max(),
                        bank["exposure_contrib_pp"].max(),
                        bank["density_contrib_pp"].max(),
                        bank["delta_cet1_ratio_pp"].max(),
                        (
                            bank[["capital_contrib_pp", "exposure_contrib_pp", "density_contrib_pp"]]
                            .clip(lower=0)
                            .sum(axis=1)
                            .max()
                        ),
                    ]
                )
            ),
        )
        pad = 0.18 * max(abs(ymin), abs(ymax), 1.0)
        ax.set_ylim(ymin - pad, ymax + pad)

    axes[0].set_ylabel("Cumulative contribution (CET1 percentage points)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="upper center",
        ncol=4,
        frameon=False,
        bbox_to_anchor=(0.5, 1.02),
    )
    fig.suptitle("Cumulative CET1 ratio drivers: capital, assets, and RWA density", y=1.08)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_leverage_vs_assets_decomposition(
    comparison: pd.DataFrame,
    path: Path | None = None,
) -> Path:
    """Compare mean CET1 drivers under total assets and SLR leverage exposure."""
    _style()
    path = path or (OUTPUT_DIR / "cet1_leverage_vs_assets.png")
    labels = {
        "total_assets_overlap": "Total assets",
        "leverage_exposure": "SLR leverage exposure",
    }
    use = comparison.copy()
    use["label"] = use["decomposition_basis"].map(labels).fillna(use["decomposition_basis"])
    fig, ax = plt.subplots(figsize=(9.6, 5.8))
    x = np.arange(len(use))
    width = 0.24
    ax.bar(x - width, use["mean_capital_contrib_pp"], width, label="CET1 capital", color="#1f4e79")
    ax.bar(x, use["mean_exposure_contrib_pp"], width, label="Exposure", color="#c47b2b")
    ax.bar(x + width, use["mean_density_contrib_pp"], width, label="RWA density", color="#2e7d4f")
    ax.plot(
        x,
        use["mean_delta_cet1_ratio_pp"],
        color="black",
        marker="o",
        linewidth=1.2,
        label="CET1 ratio change",
    )
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xticks(list(x))
    ax.set_xticklabels(use["label"])
    ax.set_ylabel("Mean annual contribution (CET1 percentage points)")
    n_changes = int(use["n_changes"].iloc[0]) if len(use) else 0
    ax.set_title(
        "US CET1 drivers on the same bank-years:\n"
        f"total assets versus supplementary leverage exposure ({n_changes} changes)"
    )
    ax.legend(frameon=False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_payout_vs_rwa(payout_panel: pd.DataFrame, path: Path | None = None) -> Path:
    _style()
    path = path or (OUTPUT_DIR / "payout_vs_rwa.png")
    use = payout_panel.dropna(subset=["payout_ratio", "dlog_rwa", "delta_cet1_ratio"]).copy()
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 5.4))
    colors = {
        "JPM": "#1f4e79",
        "BAC": "#c47b2b",
        "C": "#2e7d4f",
        "GS": "#8c3a3a",
        "MS": "#5b4b8a",
        "WFC": "#3d6b8c",
        "BK": "#6b6b6b",
        "STT": "#b85c38",
    }
    for bank_id, grp in use.groupby("bank_id"):
        axes[0].scatter(
            grp["payout_ratio"] * 100,
            grp["delta_cet1_ratio"] * 100,
            label=bank_id,
            color=colors.get(bank_id, "gray"),
            alpha=0.85,
        )
        axes[1].scatter(
            grp["dlog_rwa"] * 100,
            grp["delta_cet1_ratio"] * 100,
            label=bank_id,
            color=colors.get(bank_id, "gray"),
            alpha=0.85,
        )
    axes[0].axhline(0, color="black", linewidth=0.8)
    axes[1].axhline(0, color="black", linewidth=0.8)
    axes[0].set_xlabel("Payout ratio, dividends + buybacks / net income (%)")
    axes[0].set_ylabel("Change in CET1 ratio (percentage points)")
    axes[0].set_title("Payout ratio and CET1 change")
    axes[1].set_xlabel("RWA log growth (log points x 100)")
    axes[1].set_ylabel("Change in CET1 ratio (percentage points)")
    axes[1].set_title("RWA growth and CET1 change")
    axes[0].legend(fontsize=8, frameon=False, ncol=2)
    axes[1].legend(fontsize=8, frameon=False, ncol=2)
    fig.suptitle("US G-SIB payout, RWA growth, and CET1 ratio changes")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_advanced_vs_standardized_rwa(panel: pd.DataFrame, path: Path | None = None) -> Path:
    """Plot Advanced/Standardized RWA by bank, with the 72.5% and 100% reference lines."""
    _style()
    path = path or (OUTPUT_DIR / "advanced_vs_standardized_rwa.png")
    use = panel.dropna(subset=["rwa_advanced_over_standardized"]).copy()
    fig, ax = plt.subplots(figsize=(10.4, 5.8))
    colors = {
        "JPM": "#1f4e79",
        "BAC": "#c47b2b",
        "C": "#2e7d4f",
        "GS": "#8c3a3a",
        "MS": "#5b4b8a",
        "WFC": "#3d6b8c",
        "BK": "#6b6b6b",
        "STT": "#b85c38",
    }
    for bank_id, grp in use.groupby("bank_id"):
        grp = grp.sort_values("year")
        ax.plot(
            grp["year"],
            grp["rwa_advanced_over_standardized"],
            marker="o",
            linewidth=1.5,
            label=bank_id,
            color=colors.get(bank_id, "gray"),
        )
    ax.axhline(0.725, color="#8c3a3a", linewidth=1.2, linestyle="--", label="72.5% floor")
    ax.axhline(1.0, color="black", linewidth=1.0, linestyle=":", label="Advanced = Standardized")
    ax.set_xlabel("Year")
    ax.set_ylabel("Advanced RWA / Standardized RWA")
    ax.set_title("US G-SIB Advanced RWA relative to Standardized RWA")
    ax.legend(fontsize=8, frameon=False, ncol=3)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_eba_rwa_composition(panel: pd.DataFrame, path: Path | None = None) -> Path:
    """Stacked risk-type shares for each bank's latest available year-end."""
    _style()
    path = path or (OUTPUT_DIR / "eba_rwa_composition.png")
    use = panel.dropna(subset=["share_credit", "share_cva", "share_market", "share_operational", "share_other"]).copy()
    latest = use.sort_values("year").groupby("bank_id", as_index=False).tail(1)
    latest = latest.sort_values(["region", "bank_id"]).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(10.8, 5.8))
    x = range(len(latest))
    bottoms = [0.0] * len(latest)
    series = [
        ("Credit risk", "share_credit", "#1f4e79"),
        ("CVA", "share_cva", "#c47b2b"),
        ("Market risk", "share_market", "#2e7d4f"),
        ("Operational risk", "share_operational", "#8c3a3a"),
        ("Other", "share_other", "#6b6b6b"),
    ]
    for label, col, color in series:
        values = (latest[col] * 100).tolist()
        ax.bar(list(x), values, bottom=bottoms, color=color, label=label, width=0.72)
        bottoms = [b + v for b, v in zip(bottoms, values)]
    labels = [
        f"{bank}\n{int(year)}"
        for bank, year in zip(latest["bank_id"], latest["year"])
    ]
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels)
    ax.set_ylabel("Share of total RWA (%)")
    ax.set_ylim(0, 100)
    ax.set_title("EU and UK G-SIB RWA by risk type, latest EBA year-end")
    ax.legend(frameon=False, ncol=3)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_cet1_roe(panel: pd.DataFrame, path: Path | None = None) -> Path:
    _style()
    path = path or (OUTPUT_DIR / "cet1_vs_roe.png")
    use = panel.dropna(subset=["cet1_ratio", "roe"])
    fig, ax = plt.subplots(figsize=(8.8, 6.2))
    colors = {"US": "#1f4e79", "EU": "#2e7d4f", "UK": "#8c3a3a"}
    for region, grp in use.groupby("region"):
        ax.scatter(
            grp["cet1_ratio"] * 100,
            grp["roe"] * 100,
            label=region,
            alpha=0.8,
            color=colors.get(region, "gray"),
        )
    ax.set_xlabel("CET1 ratio (%)")
    ax.set_ylabel("ROE (%)")
    ax.set_title("CET1 ratio and ROE across the G-SIB panel")
    ax.legend(frameon=False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
