"""
Shared plotting helpers. Kept deliberately simple (matplotlib only) so
they work headlessly in any environment (agent sandbox, CI, notebook).
"""
from __future__ import annotations
from typing import Dict, List, Optional
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def plot_species(results: Dict[str, "SimulationResult"], species: str, ylog: bool = False,
                  title: Optional[str] = None, ylabel: Optional[str] = None,
                  xlabel: str = "Time", savepath: Optional[str] = None):
    """Overlay one species across multiple simulation runs (e.g. dose levels
    or variants), keyed by a label -> SimulationResult dict."""
    fig, ax = plt.subplots(figsize=(7, 5))
    for label, res in results.items():
        y = res.get(species)
        ax.plot(res.t, y, label=str(label), linewidth=2)
    if ylog:
        ax.set_yscale("log")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel or species)
    ax.set_title(title or species)
    ax.legend(title="Run", fontsize=8)
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    if savepath:
        fig.savefig(savepath, dpi=150)
        plt.close(fig)
        return savepath
    return fig


def plot_grid(results: Dict[str, "SimulationResult"], species_list: List[str], ylogs: Optional[List[bool]] = None,
              titles: Optional[List[str]] = None, ncols: int = 2, savepath: Optional[str] = None):
    """Multi-panel grid, one panel per species, all runs overlaid per panel."""
    ylogs = ylogs or [False] * len(species_list)
    titles = titles or species_list
    n = len(species_list)
    nrows = int(np.ceil(n / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(6 * ncols, 4.5 * nrows), squeeze=False)
    for i, sp in enumerate(species_list):
        ax = axes[i // ncols][i % ncols]
        for label, res in results.items():
            ax.plot(res.t, res.get(sp), label=str(label), linewidth=2)
        if ylogs[i]:
            ax.set_yscale("log")
        ax.set_title(titles[i])
        ax.set_xlabel("Time")
        ax.grid(alpha=0.3, which="both")
        if i == 0:
            ax.legend(fontsize=7)
    # hide any unused axes
    for j in range(n, nrows * ncols):
        axes[j // ncols][j % ncols].axis("off")
    fig.tight_layout()
    if savepath:
        fig.savefig(savepath, dpi=150)
        plt.close(fig)
        return savepath
    return fig


def plot_prcc_tornado(prcc: Dict[str, "PRCCResult"], title: Optional[str] = None, savepath: Optional[str] = None):
    """Horizontal bar ("tornado") chart of PRCC values, sorted by
    magnitude, colored by sign, with non-significant parameters hatched
    and dimmed so the significant drivers are visually obvious at a
    glance -- the standard way to present a PRCC sensitivity result."""
    items = sorted(prcc.items(), key=lambda kv: abs(kv[1].prcc))
    names = [k for k, _ in items]
    values = [v.prcc for _, v in items]
    sig = [v.significant for _, v in items]

    fig, ax = plt.subplots(figsize=(7, max(2.5, 0.45 * len(names) + 1)))
    colors = ["#4C72B0" if v >= 0 else "#C44E52" for v in values]
    for i, (name, val, s) in enumerate(zip(names, values, sig)):
        ax.barh(i, val, color=colors[i], alpha=1.0 if s else 0.35,
                hatch=None if s else "//", edgecolor="black", linewidth=0.5)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names)
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlim(-1.05, 1.05)
    ax.set_xlabel("PRCC")
    ax.set_title(title or "Partial Rank Correlation Coefficients")
    ax.grid(alpha=0.3, axis="x")
    # legend distinguishing significant vs not, without relying on a second series
    from matplotlib.patches import Patch
    handles = [
        Patch(facecolor="gray", alpha=1.0, label="significant (corrected p < alpha)"),
        Patch(facecolor="gray", alpha=0.35, hatch="//", label="not significant"),
    ]
    ax.legend(handles=handles, fontsize=7, loc="lower right")
    fig.tight_layout()
    if savepath:
        fig.savefig(savepath, dpi=150)
        plt.close(fig)
        return savepath
    return fig


def plot_prcc_over_time(prcc_over_time: Dict[str, List[float]], time_points: List[float],
                         title: Optional[str] = None, savepath: Optional[str] = None):
    """Line plot of PRCC(t) per parameter across several simulation times
    -- shows which parameters drive the outcome early vs. late (e.g.
    distribution-phase volumes dominating shortly after a bolus, handing
    off to clearance as the terminal phase takes over)."""
    fig, ax = plt.subplots(figsize=(7, 5))
    for name, series in prcc_over_time.items():
        ax.plot(time_points, series, marker="o", linewidth=2, label=name)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_ylim(-1.05, 1.05)
    ax.set_xlabel("Time")
    ax.set_ylabel("PRCC")
    ax.set_title(title or "PRCC over time")
    ax.legend(title="Parameter", fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    if savepath:
        fig.savefig(savepath, dpi=150)
        plt.close(fig)
        return savepath
    return fig
