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
