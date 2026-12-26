"""Summarize scalar fits and compare active searches at matched virtual loads."""

import csv
import sys

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def read(path):
    with open(path) as stream:
        return list(csv.DictReader(stream))


data = read(sys.argv[1])
with open(sys.argv[2], "x", newline="") as out:
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        [
            "group",
            "mode",
            "valid",
            "rejected",
            "median_ohm",
            "p95_ohm",
            "maximum_ohm",
            "wrong_sign",
        ]
    )
    for group in ("TR0003", "synthetic"):
        for mode in ("exact", "quiet", "noisy", "lossy", "calibrated"):
            cases = [r for r in data if r["group"] == group and r["mode"] == mode]
            valid = [r for r in cases if r["error_ohms"]]
            values = [float(r["error_ohms"]) for r in valid]
            w.writerow(
                [
                    group,
                    mode,
                    len(valid),
                    len(cases) - len(valid),
                    *[round(float(x), 4) for x in np.percentile(values, [50, 95, 100])],
                    sum(float(r["X"]) * float(r["estimate_X"]) < 0 for r in valid),
                ]
            )

rows = read(sys.argv[3])
assert len(rows) == 36 and all(
    r["fault"] == "0" and r["spe_state"] == "9" for r in rows
)
fig, axes = plt.subplots(1, 2, figsize=(11.6, 5.2))
fig.subplots_adjust(left=0.08, right=0.97, bottom=0.18, top=0.77, wspace=0.28)
fig.text(
    0.055,
    0.91,
    "Three scalar measurements as a starting point",
    fontsize=18,
    color="#173151",
    weight="bold",
)
fig.text(
    0.055,
    0.85,
    "Virtual 1.3K-FA   /   18 TR0003 loads   /   June 2026 V3 versus the C guest",
    fontsize=11,
    color="#34546a",
)
for ax, profile, title, limit in zip(
    axes,
    ["quiet", "nominal"],
    ["Ideal components, quiet ADC", "Losses, tolerances and noise"],
    [31, 13],
):
    points = [r for r in rows if r["profile"] == profile]
    ax.plot([0, limit], [1, 1], lw=1, color="#dee3e7")
    for r in points:
        x = [float(r["guest_ms"]) / 1000, float(r["spe_active_ms"]) / 1000]
        y = [float(r["guest_swr"]), float(r["spe_swr"])]
        ax.plot(x, y, c="#c9d4da", lw=1, zorder=1)
        for j, c in enumerate(("#007d79", "#c55b20")):
            ax.scatter(x[j], y[j], color=c, s=28, zorder=3, alpha=0.87)
    ax.set(
        xlim=(0, limit),
        ylim=(0.94, 2.52 if profile == "quiet" else 1.65),
        xlabel="Active search (simulated seconds)",
        ylabel="Final modeled SWR",
    )
    ax.set_title(title, loc="left", weight="bold", fontsize=11)
    ax.spines[["right", "top"]].set_visible(False)
    ax.grid(axis="y", alpha=0.18)
fig.text(0.08, 0.035, "●   C guest", color="#007d79", weight="bold")
fig.text(0.215, 0.035, "●   SPE firmware", color="#c55b20", weight="bold")
fig.text(
    0.42,
    0.035,
    "Lines connect the same load. Lower and further left is better.",
    color="#34546a",
    fontsize=10,
)
fig.savefig(sys.argv[4], dpi=115)
