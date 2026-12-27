"""Build publication plots from the saved simulation results."""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MultipleLocator
import numpy as np

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
FIG = ROOT / "figures"
LABEL = {"self_use": "Self-use", "fixed": "Fixed reserve", "forecast": "Forecast reserve"}
COLORS = {"self_use": "#88532d", "fixed": "#1f568a", "forecast": "#7460a3"}
PLOT_BG = "#ffffff"
INK = "#192e50"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK,
    "axes.labelcolor": INK, "axes.titlecolor": INK, "xtick.color": INK,
    "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#b5c3c5", "axes.facecolor": PLOT_BG, "figure.facecolor": PLOT_BG,
    "grid.color": "#dce5f3", "grid.linewidth": .7, "figure.dpi": 110,
})


def read_csv(name):
    with (DATA / name).open(newline="") as file:
        return list(csv.DictReader(file))


def save(fig, name):
    fig.savefig(FIG / f"{name}.png", dpi=215, bbox_inches="tight", pad_inches=.12)
    fig.savefig(FIG / f"{name}.svg", bbox_inches="tight", pad_inches=.12,
                metadata={"Date": None})
    plt.close(fig)


def cost_chart(rows):
    fig, (mean, tail) = plt.subplots(1, 2, sharex=True, sharey=True, figsize=(10.2, 3.4), layout="constrained")
    for policy, color in COLORS.items():
        grp = [r for r in rows if r["policy"] == policy]
        cost = [r["capex_USD"] for r in grp]
        for ax, key in ((mean, "mean_backup_h"), (tail, "p10_backup_h")):
            ax.plot(cost, [r[key] for r in grp], "o-", linewidth=2, color=color,
                    label=LABEL[policy], markersize=6)
    mean.set_title("Mean across simulated events", loc="left", weight="bold")
    tail.set_title("10th percentile across events", loc="left", weight="bold")
    mean.set_ylabel("Continuous backup (h)")
    mean.legend(loc="upper left", frameon=False, fontsize=8.5)
    for ax in (mean, tail):
        ax.set(xlabel="Assumed upfront battery-system cost", xticks=[4300,6800,9300], ylim=(-.6,22))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"${x:,.0f}"))
        ax.yaxis.set_major_locator(MultipleLocator(5))
        ax.grid(axis="y")
        ax.set_axisbelow(True)
    save(fig, "cost_vs_backup")


def replay_chart(filename, output, cap=10):
    data = read_csv(filename)
    tracks = {p: [r for r in data if int(r["capacity_kWh"]) == cap and r["policy"] == p] for p in COLORS}
    ref = tracks["forecast"]
    col = lambda group, key: np.array([float(r[key]) for r in group])
    start = int(ref[0]["outage_hour"])
    finish = int(ref[0]["outage_duration_h"])
    t = col(ref,"hour") - start
    keep = (t >= -12) & (t <= finish+3)
    fig, axes = plt.subplots(3, 1, sharex=True, figsize=(9.6, 6.25),
                             gridspec_kw={"height_ratios": [1, 1.14, 1]}, layout="constrained")
    pv, soc, missed = axes
    for ax in axes:
        ax.axvspan(0, finish, color="#f3ead9", alpha=.8, zorder=0)
        ax.axvline(0, color="#8f673e", linewidth=.9)
        ax.axvline(finish, color="#8f673e", linewidth=.9)
        ax.grid(axis="y")
        ax.set_axisbelow(True)
    pv.step(t[keep], col(ref,"pv_kWh")[keep], where="post", color="#b1641c", label="Realized solar")
    pv.step(t[keep], col(ref,"essential_kWh")[keep], where="post", color="#20355a", label="Essential demand")
    pv.legend(loc="upper right", ncol=2, frameon=False, fontsize=8)
    pv.set_ylabel("Energy (kWh/h)")
    pv.set_title(f"Measured from grid loss · shaded area is the {finish} h outage", loc="left", weight="bold")
    for policy, group in tracks.items():
        color = COLORS[policy]
        charge = 100 * col(group,"soc_start_kWh") / cap
        soc.plot(t[keep],charge[keep],color=color,label=LABEL[policy], linewidth=2.0)
        missed.step((t+1)[keep],np.cumsum(col(group,"unmet_essential_kWh"))[keep],
                    where="post",color=color,label=LABEL[policy],linewidth=2.0)
    soc.axhline(20, color="#555c62", linewidth=1, linestyle=":")
    soc.set(ylabel=f"{cap} kWh battery SOC (%)", ylim=(15,95), yticks=[20,40,60,80])
    soc.legend(loc="upper right", ncol=3, frameon=False, fontsize=8)
    missed.set(xlabel="Hours from outage start", ylabel="Cumulative unmet\nessential (kWh)",
               xlim=(-12, finish+3))
    missed.xaxis.set_major_locator(MultipleLocator(6))
    save(fig, output)


def storage_tradeoff(cross):
    fig, ax = plt.subplots(figsize=(9.0,2.7), layout="constrained")
    names = ["Clear", "Broken cloud", "Overcast"]
    keys = ("clear", "broken_cloud", "overcast")
    values = [cross[k]["mean_delta_h"] for k in keys]
    y = np.arange(3)
    ax.barh(y, values, height=.56, color=["#995f38" if v<0 else "#705799" for v in values])
    for i, v in enumerate(values):
        ax.text(v+(.22 if v>=0 else -.22),i,f"{v:+.1f} h",ha="left" if v>=0 else "right",va="center",weight="bold")
    ax.set(yticks=y, yticklabels=names, xlim=(-12.2,6.3),
           xlabel="10 kWh forecast reserve minus 15 kWh self-use (mean backup hours)")
    ax.invert_yaxis()
    ax.axvline(0, color=INK, linewidth=1)
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    save(fig,"dispatch_or_storage")


if __name__ == "__main__":
    FIG.mkdir(exist_ok=True)
    result = json.loads((DATA/"results.json").read_text())
    cost_chart(result["summaries"])
    storage_tradeoff(result["crossover"]["10"]["by_weather"])
    replay_chart("worst_ensemble_replay.csv","worst_ensemble_outage", cap=5)
    replay_chart("worst_reference_replay.csv","worst_forecast_outage")
