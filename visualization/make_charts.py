"""Charts for the Gold analytics tables (proposal questions 1 to 4).

Run from the repo root after GoldJob:  python3 visualization/make_charts.py
Reads data/gold/csv/*.csv and writes PNG charts to visualization/charts/.
Needs pandas and matplotlib.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

GOLD = Path(sys.argv[1] if len(sys.argv) > 1 else "data/gold/csv")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "visualization/charts")
OUT.mkdir(parents=True, exist_ok=True)

# Colors: categorical slots in fixed order, one sequential blue, recessive ink and grid
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
BLUE = "#257de0"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
PHASES = ["Early Phase 1", "Phase 1", "Phase 1/2", "Phase 2", "Phase 2/3", "Phase 3", "Phase 4"]

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2,
    "ytick.color": INK2, "axes.titlecolor": INK, "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.spines.top": False, "axes.spines.right": False,
    "figure.dpi": 150, "savefig.bbox": "tight", "savefig.facecolor": "white",
})


def read(name):
    """A Gold table, from the single CSV part file GoldJob writes to gold/csv/<name>/."""
    folder = GOLD / name
    path = next(folder.glob("part-*.csv")) if folder.is_dir() else GOLD / f"{name}.csv"
    return pd.read_csv(path)


def finish(fig, name, note):
    fig.text(0.0, -0.06, note, ha="left", va="top", fontsize=8, color=INK2, transform=fig.transFigure)
    fig.savefig(OUT / f"{name}.png")
    plt.close(fig)


def hbar(ax, labels, values, fmt):
    """Horizontal bars in one hue, largest at the top, with the value printed at each bar's end."""
    y = range(len(labels))
    ax.barh(list(y), values, color=BLUE, height=0.62)
    ax.set_yticks(list(y), labels)
    ax.invert_yaxis()
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    top = max(values)
    for i, v in enumerate(values):
        ax.text(v + top * 0.01, i, fmt(v), va="center", fontsize=9, color=INK)
    ax.set_xlim(0, top * 1.15)


# 1. Trials by start year for the five largest cancer types (question 1)
years = read("trials_by_cancer_year")
# "Other" (no specific cancer term) is left out so each line is one cancer type
by_cancer = years[years.cancer_type != "Other"].groupby("cancer_type")["trials"].sum().sort_values(ascending=False)
top5 = by_cancer.head(5).index.tolist()
fig, ax = plt.subplots(figsize=(8, 4.2))
ends = []
for color, cancer in zip(SERIES, top5):
    d = years[years.cancer_type == cancer].sort_values("start_year")
    ax.plot(d.start_year, d.trials, color=color, linewidth=2, label=cancer, marker="o", markersize=3.5)
    ends.append((d.trials.iloc[-1], cancer, color))
ends.sort()
last_y = -1e9
for value, cancer, color in ends:  # end labels, nudged apart so they never overlap
    y = max(value, last_y + 28)
    ax.text(2025.25, y, cancer, va="center", fontsize=9, color=INK)
    ax.plot([2025.05, 2025.2], [value, y], color=color, linewidth=1)
    last_y = y
ax.set_xticks(range(2016, 2026))
ax.set_xlim(2015.7, 2026.4)
ax.set_ylim(0, None)
ax.set_ylabel("Trials started")
ax.grid(axis="y", color=GRID, linewidth=0.8)
ax.set_axisbelow(True)
ax.set_title("Oncology trials started per year, five largest cancer types")
finish(fig, "1_trials_by_year",
       "Interventional cancer trials by start year, 2016-2025 (2026 is partial in the Dec 7, 2026 snapshot); trials with no specific cancer type (Other) left out. Source: Gold trials_by_cancer_year.")

# 2. Share of ended trials that stopped early, by phase (question 2)
status = read("status_by_phase").set_index("phase").reindex(PHASES).reset_index()
fig, ax = plt.subplots(figsize=(7, 3.6))
hbar(ax, status.phase.tolist(), status.stopped_pct.tolist(), lambda v: f"{v:.1f}%")
ax.set_xlabel("Terminated or withdrawn, % of ended trials")
ax.set_title("Phase 3 and 4 trials are the least likely to stop early")
finish(fig, "2_stopped_by_phase",
       "Ended trials = completed + terminated + withdrawn. Source: Gold status_by_phase.")

# 3. Why trials stopped, all phases (question 2)
reasons = read("stop_reasons_by_phase").groupby("reason")["trials"].sum().sort_values(ascending=False)
total = reasons.sum()
fig, ax = plt.subplots(figsize=(7, 4.0))
hbar(ax, reasons.index.tolist(), reasons.values.tolist(), lambda v: f"{v:,.0f} ({100 * v / total:.0f}%)")
ax.set_xlabel("Terminated or withdrawn trials")
ax.set_title("Low accrual is the most common reason trials stop")
finish(fig, "3_stop_reasons",
       f"{total:,} terminated or withdrawn trials; free-text why_stopped sorted into categories by StopReasons.classify. Source: Gold stop_reasons_by_phase.")

# 4. Enrollment, duration, and sites by phase: three panels, one measure each (question 3)
metrics = read("phase_metrics").set_index("phase").reindex(PHASES).reset_index()
panels = [("median_enrollment", "Median enrollment", "{:.0f}"),
          ("median_duration_months", "Median duration (months)", "{:.0f}"),
          ("avg_sites", "Average number of sites", "{:.1f}")]
fig, axes = plt.subplots(1, 3, figsize=(11, 3.6), sharey=True)
for ax, (column, title, fmt) in zip(axes, panels):
    hbar(ax, metrics.phase.tolist(), metrics[column].tolist(), lambda v, f=fmt: f.format(v))
    ax.set_title(title, fontsize=10.5)
fig.suptitle("Phase 3 trials are far larger and spread over many more sites", x=0.0, ha="left",
             fontsize=12, fontweight="bold", color=INK, y=1.03)
finish(fig, "4_phase_metrics",
       "Medians, because a few very large trials pull averages up; duration is for trials with an actual duration. Source: Gold phase_metrics.")

# 5. Top primary endpoint types for the four largest cancer types (question 4)
ep = read("endpoints_by_cancer")
ep = ep[ep.endpoint_type != "Other"]
big4 = by_cancer.head(4).index.tolist()
fig, axes = plt.subplots(2, 2, figsize=(12, 6.2))
for ax, cancer in zip(axes.flat, big4):
    d = ep[ep.cancer_type == cancer].sort_values("trials", ascending=False).head(5)
    hbar(ax, d.endpoint_type.tolist(), d.pct_of_trials.tolist(), lambda v: f"{v:.0f}%")
    ax.set_title(cancer, fontsize=10.5)
    ax.set_xlabel("% of trials with this primary endpoint", fontsize=8.5)
fig.suptitle("Most common primary endpoint types, four largest cancer types", x=0.0, ha="left",
             fontsize=12, fontweight="bold", color=INK, y=1.01)
fig.tight_layout()
finish(fig, "5_endpoints_by_cancer",
       "A trial can have several primary endpoints. Free-text endpoints with no standard term (Other) are left out. Source: Gold endpoints_by_cancer.")

print("charts written to", OUT)
