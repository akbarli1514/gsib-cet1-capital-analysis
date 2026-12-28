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
    path = path or (OUTPUT_DIR / "cet1_decomposition.png")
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
