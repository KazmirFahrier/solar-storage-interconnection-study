"""Figures for the report (results/figures/*.png): one-line diagram and plots.

Colors: blue = before the plant, orange = with the plant (categorical slots 1
and 2 of the reference palette); red is kept for limits only. Many-machine
traces are drawn in gray with the machines that matter highlighted.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from model import load_case39, plant_case  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "results" / "reference"
FIG = ROOT / "results" / "figures"
BLUE, ORANGE, RED, GRAY, INK, INK2 = "#257de0", "#f47230", "#dc3c3d", "#b8b8b8", "#191919", "#666666"
NOTE = "Portfolio study of a public test system and a fictional plant. Not a study of any real project."

plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": "#e6e6e6",
                     "grid.linewidth": 0.6, "legend.frameon": False, "savefig.dpi": 200})

POS = {1: (0, 8), 2: (2, 9.3), 3: (3.2, 7.6), 4: (3.6, 5.6), 5: (3, 4.2), 6: (3.8, 3.1),
       7: (2.2, 3), 8: (1.5, 4.3), 9: (0.4, 5.3), 39: (0, 6.6), 10: (5.3, 2.4), 11: (4.6, 3.6),
       12: (5.6, 4.2), 13: (6.3, 3.2), 14: (5.2, 5.6), 15: (6.2, 6.4), 16: (7.2, 7.1),
       17: (5.6, 8.1), 18: (4.2, 7.9), 19: (8.6, 5.6), 20: (8.6, 4.4), 21: (8.8, 8.3),
       22: (10.3, 8.6), 23: (10.3, 7), 24: (8.2, 6.9), 25: (2.6, 10.6), 26: (5.2, 10.6),
       27: (5.2, 9.2), 28: (7.8, 9.7), 29: (9.9, 10.6), 30: (1, 10.6), 31: (3.8, 1.8),
       32: (5.3, 1.2), 33: (9.9, 5.6), 34: (8.6, 3.2), 35: (11.5, 8.6), 36: (11.5, 7),
       37: (2.6, 12), 38: (9.9, 12), 888001: (5.2, 12), 888002: (5.2, 13.1),
       888003: (4.4, 14.1), 888004: (4.4, 15.1), 888005: (6.0, 14.1), 888006: (6.0, 15.1)}


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.text(0.99, 0.995, NOTE, fontsize=5.5, color=INK2, ha="right", va="bottom")
    fig.savefig(FIG / name, bbox_inches="tight")
    plt.close(fig)


def oneline():
    c = plant_case()
    over = {"L 2-25", "L 2-3"}
    fig, ax = plt.subplots(figsize=(8.5, 9.5))
    ax.set_axis_off()
    for br in c.branches:
        (x1, y1), (x2, y2) = POS[br.f], POS[br.t]
        col = RED if br.label in over else (ORANGE if br.f >= 888001 or br.t >= 888001 else INK2)
        lw = 2.2 if br.label in over else 1.0
        ls = "--" if br.label == "L 26-27" else "-"
        ax.plot([x1, x2], [y1, y2], color=col, lw=lw, ls=ls, zorder=1)
        if br.is_xfmr:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            for d in (-0.09, 0.09):
                ax.add_patch(plt.Circle((mx + d * (x2 - x1) / max(abs(x2 - x1) + abs(y2 - y1), 1e-6),
                                         my + d * (y2 - y1) / max(abs(x2 - x1) + abs(y2 - y1), 1e-6)),
                                        0.11, fill=False, color=col, lw=1, zorder=3))
    for n, b in c.buses.items():
        x, y = POS[n]
        plant = n >= 888001
        ax.plot([x - 0.3, x + 0.3], [y, y], color=ORANGE if plant else INK, lw=3, zorder=4,
                solid_capstyle="butt")
        lab = f"{n}" if not plant else f"{n}\n{b.name}"
        ax.text(x + 0.34, y + 0.08, lab, fontsize=6.5 if not plant else 6, color=INK, va="bottom")
    for g in c.gens:
        x, y = POS[g.bus]
        dy = 0.45 if g.bus in (37, 38, 888004, 888006) else -0.45
        ax.plot([x, x], [y, y + dy * 0.6], color=INK2, lw=1)
        ax.add_patch(plt.Circle((x, y + dy), 0.2, fill=True, fc="white",
                                ec=ORANGE if g.kind != "sync" else INK, lw=1.2, zorder=5))
        ax.text(x, y + dy, "~" if g.kind == "sync" else ("PV" if g.kind == "solar" else "ES"),
                ha="center", va="center", fontsize=6.5, zorder=6)
    ax.text(5.9, 11.6, "gen tie ~2 mi", fontsize=6.5, color=ORANGE)
    ax.text(5.9, 12.5, "PSU 345/34.5 kV\n135/180/225 MVA", fontsize=6.5, color=ORANGE)
    ax.text(0, 16.6, "IEEE 39-bus (MATPOWER case39) with the 200 MW solar-plus-storage plant at bus 26",
            fontsize=9, color=INK, weight="bold")
    ax.text(0, 16.15, "Red: branches over 120% of rate A with line 26-27 out (dashed), plant at 200 MW",
            fontsize=7.5, color=INK2)
    ax.set_xlim(-0.6, 12.4)
    ax.set_ylim(0.6, 17.0)
    ax.set_aspect("equal")
    save(fig, "oneline.png")


def read(name):
    return list(csv.DictReader(open(REF / name)))


def loading_bars():
    s = [r for r in read("n1_summary.csv") if r["converged"] == "True" and r["max_pct"]]
    pre = {r["contingency"]: float(r["max_pct"]) for r in s if r["case"] == "pre-plant"}
    post = {r["contingency"]: float(r["max_pct"]) for r in s if r["case"] == "plant, proportional"}
    keys = sorted(set(pre) & set(post), key=lambda k: -post[k])[:12]
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    x = range(len(keys))
    ax.bar([i - 0.2 for i in x], [pre[k] for k in keys], 0.38, color=BLUE, label="before the plant")
    ax.bar([i + 0.2 for i in x], [post[k] for k in keys], 0.38, color=ORANGE, label="plant at 200 MW")
    ax.axhline(120, color=RED, lw=1)
    ax.text(len(keys) - 0.5, 121.5, "120% of rate A (emergency)", color=RED, ha="right", fontsize=7)
    ax.axhline(100, color=INK2, lw=0.8, ls=":")
    ax.set_xticks(list(x))
    ax.set_xticklabels(keys, rotation=40, ha="right")
    ax.set_ylabel("highest branch loading, % of rate A")
    ax.set_title("Worst post-contingency loading, 12 worst outages with the plant", loc="left", pad=14)
    ax.legend(loc="upper right", bbox_to_anchor=(1, 0.92))
    save(fig, "n1_loading.png")


def runback_plot():
    rows = read("runback.csv")
    fig, axs = plt.subplots(1, 2, figsize=(7.5, 3.0), sharey=True)
    for ax, mode, ttl in ((axs[0], "proportional", "other machines scaled in proportion"),
                          (axs[1], "bus39", "reduction taken at bus 39")):
        r = [x for x in rows if x["mode"] == mode]
        mw = [float(x["plant_mw"]) for x in r]
        ax.plot(mw, [float(x["L 2-25 %"]) for x in r], color=BLUE, lw=2, label="line 2-25")
        ax.plot(mw, [float(x["L 2-3 %"]) for x in r], color=ORANGE, lw=2, label="line 2-3")
        ax.axhline(120, color=RED, lw=1)
        ax.set_title(ttl, loc="left", fontsize=8.5)
        ax.set_xlabel("plant output at the POI, MW")
        ax.invert_xaxis()
    axs[0].set_ylabel("% of rate A, line 26-27 out")
    axs[0].legend(loc="lower left")
    save(fig, "runback.png")


def stability_plot():
    pre = read("stability_trace_pre-plant_f26.csv")
    post = read("stability_trace_plant_f26.csv")
    fig, axs = plt.subplots(3, 1, figsize=(7.5, 7.0), sharex=True)
    t = [float(r["t"]) for r in post]
    for b in range(30, 40):
        k = f"ang_{b}"
        hl = b in (38, 37)
        axs[0].plot(t, [float(r[k]) for r in post],
                    color={38: ORANGE, 37: "#6a4ce2"}.get(b, GRAY),
                    lw=1.6 if hl else 0.8, label=f"bus {b}" if hl else None)
    axs[0].set_ylabel("rotor angle vs centre\nof inertia, deg")
    axs[0].set_title("Fault at bus 26 cleared in 5 cycles by opening line 26-27 (plant at 200 MW)",
                     loc="left", pad=14)
    axs[0].legend(loc="upper right", ncol=2)
    axs[1].plot([float(r["t"]) for r in pre], [float(r["v_26"]) for r in pre], color=BLUE, lw=1.6,
                label="before the plant")
    axs[1].plot(t, [float(r["v_26"]) for r in post], color=ORANGE, lw=1.6, label="plant at 200 MW")
    axs[1].axhline(0.9, color=RED, lw=0.8)
    axs[1].set_ylabel("POI voltage, pu")
    axs[1].legend(loc="lower right")
    axs[2].plot(t, [float(r["p_SOLAR"]) + float(r["p_BESS"]) for r in post], color=ORANGE, lw=1.6,
                label="plant P, MW")
    axs[2].plot(t, [float(r["q_SOLAR"]) + float(r["q_BESS"]) for r in post], color=BLUE, lw=1.6,
                label="plant Q, MVAr")
    axs[2].set_ylabel("at the inverters")
    axs[2].set_xlabel("time, s")
    axs[2].legend(loc="lower right")
    save(fig, "stability_f26.png")


def cct_plot():
    rows = read("stability_faults.csv")
    keys = []
    for r in rows:
        k = f"bus {r['fault_bus']} / {r['cleared_by']}"
        if k not in keys:
            keys.append(k)
    pre = {f"bus {r['fault_bus']} / {r['cleared_by']}": float(r["cct_cyc"]) for r in rows
           if r["case"] == "pre-plant"}
    post = {f"bus {r['fault_bus']} / {r['cleared_by']}": float(r["cct_cyc"]) for r in rows
            if r["case"] == "plant"}
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    x = range(len(keys))
    ax.bar([i - 0.2 for i in x], [pre[k] for k in keys], 0.38, color=BLUE, label="before the plant")
    ax.bar([i + 0.2 for i in x], [post[k] for k in keys], 0.38, color=ORANGE, label="plant at 200 MW")
    ax.axhline(5, color=RED, lw=1)
    ax.text(len(keys) - 0.5, 5.3, "normal clearing, 5 cycles (assumed)", color=RED, ha="right",
            fontsize=7)
    ax.set_xticks(list(x))
    ax.set_xticklabels(keys, rotation=35, ha="right")
    ax.set_ylabel("critical clearing time, cycles")
    ax.set_title("Critical clearing time, classical machines (reference model)", loc="left", pad=14)
    ax.legend(loc="upper left")
    save(fig, "cct.png")


def reactive_plot():
    rows = [r for r in read("reactive_check.csv") if r["where"] == "poi1.0"]
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    for cap, col in (("0.0", GRAY), ("10.0", BLUE), ("20.0", ORANGE)):
        r = [x for x in rows if x["cap_mvar"] == cap]
        ax.plot([float(x["psu_tap"]) for x in r], [float(x["lag_q_full_cap"]) for x in r],
                color=col, lw=2, marker="o", ms=4, label=f"{float(cap):.0f} MVAr collector capacitor")
    need = float(rows[0]["lag_q_needed"])
    ax.axhline(need, color=RED, lw=1)
    ax.text(0.951, need + 0.8, f"0.95 pf lagging needs {need:.1f} MVAr", color=RED, fontsize=7)
    ax.set_xlabel("main transformer no-load tap (high side ratio)")
    ax.set_ylabel("MVAr at PSU high side")
    ax.set_title("Lagging reactive capability at full output, POI held at 1.0 pu", loc="left", pad=14)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3)
    save(fig, "reactive.png")


def main() -> int:
    oneline()
    loading_bars()
    runback_plot()
    stability_plot()
    cct_plot()
    reactive_plot()
    print(sorted(p.name for p in FIG.glob("*.png")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
