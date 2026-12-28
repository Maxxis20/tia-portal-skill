# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib"]
# ///
"""uv run plot.py : the set value steps before and after tuning, results/offline/T6.json and T13.json -> img/*.png"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).parent
PV, SP, OUT = "#2f6fd0", "#2e9e4f", "#b8620a"


def picture(name, columns, unit):
    fig, ax = plt.subplots(2, len(columns), figsize=(5 * len(columns), 5), sharex="col", squeeze=False, gridspec_kw={"height_ratios": [2, 1]})
    for i, (title, sets) in enumerate(columns):
        for rows, style, label in sets:
            t = [r[0] for r in rows]
            ax[0][i].plot(t, [r[1] for r in rows], style, color=PV, label="PV " + label)
            ax[1][i].plot(t, [r[3] for r in rows], style, color=OUT, label="output " + label)
        ax[0][i].plot(t, [r[2] for r in rows], color=SP, lw=1, label="set value")
        ax[0][i].set_title(title, fontsize=11)
        ax[0][i].set_ylabel(unit)
        ax[1][i].set_ylabel("Output, %")
        ax[1][i].set_xlabel("s after the step")
        for a in (ax[0][i], ax[1][i]):
            a.grid(color="#e2e8ee")
            a.legend(fontsize=8, loc="lower right" if a is ax[0][i] else "upper right")
    fig.tight_layout()
    fig.savefig(HERE / "img" / name, dpi=110)


r = json.loads((HERE / "results/offline/T6.json").read_text())
picture("T6.png", [("Model B, set value 50 to 60 %", [(r["data"]["before"], "--", "before"), (r["data"]["after"], "-", "after")])], "PV, %")
d = json.loads((HERE / "results/offline/T13.json").read_text())["data"]
picture("T13.png", [(n, [(d[k + " before"], "--", "before"), (d[k + " after"], "-", "after")]) for k, n in (("T1", "TC1 hot water, 5 K more"), ("T2", "TC2 heating, 5 K more"))], "PV, °C")
