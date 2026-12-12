"""Reference N-0 / N-1 screening (TP-02, TP-04) and plant checks (TP-03).

Writes results/reference/*.csv. PSS/E's own runs (scripts/psse/) write the same
tables into results/psse/, and scripts/compare.py sets the two side by side.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

from model import (EMERGENCY_RATING, NORMAL_RATING, PLANT_MW_AT_POI, POI, PSU_TAPS,
                   VMAX, VMIN, Case, load_case39, plant_case)
from powerflow import solve, solved_case

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "reference"


def contingencies(case: Case, include_plant: bool = True):
    """Every single branch and every non-swing machine, one at a time."""
    for i, br in enumerate(case.branches):
        if not include_plant and br.f >= 888001 and br.t >= 888001:
            continue
        yield ("branch", i, br.label + (f" ckt {br.ckt}" if br.ckt != "1" else ""))
    for k, g in enumerate(case.gens):
        if g.bus == case.swing or g.bus == 39:
            # bus 39's machine is the equivalent of the rest of the Eastern
            # Interconnection, not a unit that can trip; the source file says so.
            continue
        yield ("gen", k, f"G {g.bus} {g.name}")


def outage(case: Case, kind: str, i: int) -> Case:
    c = case.copy()
    if kind == "branch":
        c.branches[i].status = 0
    else:
        lost = c.gens[i].pg
        c.gens[i].status = 0
        bus = c.gens[i].bus
        if not any(g.status for g in c.gens if g.bus == bus):
            c.buses[bus].type = 1
        # Governor pickup: the lost MW is shared by the remaining synchronous
        # machines (swing included) in proportion to Pmax, so a 1,000 MW unit
        # trip is not loaded onto the bus 31 swing machine alone.
        pick = [g for g in c.gens if g.status and g.kind == "sync" and g.bus != c.swing]
        tot = sum(g.pmax for g in pick) + c.gens[next(k for k, g in enumerate(c.gens)
                                                     if g.bus == c.swing)].pmax
        for g in pick:
            g.pg += lost * g.pmax / tot
    return c


def screen(case: Case, tag: str, monitor_plant: bool = True) -> tuple[list[dict], list[dict]]:
    """Run N-0 and N-1 and return (summary rows, violation rows)."""
    base = solve(case)
    start = solved_case(case, base)
    summary, viol = [], []

    def record(name, kind, res, limit):
        if not res.converged:
            summary.append(dict(case=tag, contingency=name, type=kind, converged=False,
                                islanded="", max_pct="", max_branch="", vmin="", vmin_bus="",
                                vmax="", vmax_bus="", n_over=""))
            return
        mon = [f for f in res.flows if monitor_plant or f["t"] < 888001]
        worst = max(mon, key=lambda f: f["pct"])
        # lowest/highest network voltage: buses 1-29 (30-39 are machine terminals
        # held by their own regulators); limits are still checked on every bus below
        vbus = {n: v for n, v in res.vm.items() if n < 30}
        vall = res.vm
        lo = min(vbus, key=vbus.get)
        hi = max(vbus, key=vbus.get)
        over = [f for f in mon if f["pct"] > 100 * limit + 1e-6]
        summary.append(dict(case=tag, contingency=name, type=kind, converged=True,
                            islanded=" ".join(map(str, res.islanded)),
                            max_pct=round(worst["pct"], 1), max_branch=worst["label"],
                            vmin=round(vbus[lo], 4), vmin_bus=lo, vmax=round(vbus[hi], 4),
                            vmax_bus=hi, n_over=len(over)))
        for f in over:
            viol.append(dict(case=tag, contingency=name, kind="thermal", element=f["label"],
                             value=round(f["pct"], 1), limit=round(100 * limit),
                             mva=round(f["mva"], 1), rate_a=f["rate_a"]))
        for n, v in vall.items():
            # 345 kV network: 0.94-1.06 pu. Plant-internal buses: inverter
            # ride-through range 0.90-1.10 pu (checked, reported separately).
            lo_lim, hi_lim = (VMIN, VMAX) if n < 888001 else (0.90, 1.10)
            if v < lo_lim - 1e-6 or v > hi_lim + 1e-6:
                viol.append(dict(case=tag, contingency=name,
                                 kind="voltage" if n < 888001 else "plant voltage",
                                 element=f"bus {n}", value=round(v, 4),
                                 limit=lo_lim if v < lo_lim else hi_lim, mva="", rate_a=""))

    record("N-0 (base)", "base", base, NORMAL_RATING)
    for kind, i, name in contingencies(case):
        c = outage(start, kind, i)
        res = solve(c)
        if res.message:
            summary.append(dict(case=tag, contingency=name, type=kind, converged=False,
                                islanded=res.message, max_pct="", max_branch="",
                                vmin="", vmin_bus="", vmax="", vmax_bus="", n_over=""))
            continue
        record(name, kind, res, EMERGENCY_RATING)
    return summary, viol


_pre_names: set[str] = set()


def plant_caused(pre: list[dict], post: list[dict], tag: str) -> list[dict]:
    """Violations in the plant case that are new, or worse than before the plant
    by more than 1 point of loading or 0.005 pu of voltage (TP-04)."""
    before = {(r["contingency"], r["element"]): r["value"] for r in pre}
    pre_ctg = {r["contingency"] for r in pre} | {"N-0 (base)"}
    rows = []
    for r in post:
        if r["case"] != tag:
            continue
        # outages of plant elements have no pre-plant twin: compare with N-0
        ctg = r["contingency"] if any(r["contingency"] == c for c in _pre_names) else "N-0 (base)"
        b = before.get((ctg, r["element"]))
        if r["kind"] == "thermal":
            caused = b is None or r["value"] - b > 1.0
        else:   # worse = further past the limit it breaks
            sign = 1 if r["value"] > r["limit"] else -1
            caused = b is None or sign * (r["value"] - b) > 0.005
        rows.append(dict(r, before=b if b is not None else "", plant_caused=caused))
    return rows


def write(name: str, rows: list[dict]):
    OUT.mkdir(parents=True, exist_ok=True)
    if not rows:
        (OUT / name).write_text("")
        return
    with open(OUT / name, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def base_tables(case: Case, res, prefix: str):
    write(f"{prefix}_buses.csv", [dict(bus=n, name=case.buses[n].name, kv=case.buses[n].kv,
                                       vm=round(res.vm[n], 5), va=round(res.va[n], 4))
                                  for n in sorted(res.vm)])
    write(f"{prefix}_branches.csv", [dict(element=f["label"], ckt=f["ckt"], f=f["f"], t=f["t"],
                                          p_from=round(f["pf"], 2), q_from=round(f["qf"], 2),
                                          p_to=round(f["pt"], 2), q_to=round(f["qt"], 2),
                                          mva=round(f["mva"], 1), rate_a=f["rate_a"],
                                          pct=round(f["pct"], 1)) for f in res.flows])
    write(f"{prefix}_gens.csv", [dict(bus=g.bus, name=g.name, pg=round(res.pg[k], 2),
                                      qg=round(res.qg[k], 2), qmax=g.qmax, qmin=g.qmin,
                                      at_q_limit=k in res.q_limited)
                                 for k, g in enumerate(case.gens) if k in res.pg])


def _plant_q(where, tap, cap, frac):
    """Solve with both inverters at frac x their Q capability (+ = producing)."""
    from model import test_system
    c = (plant_case(psu_tap=tap, col_cap_mvar=cap, vreg=False) if where == "system"
         else test_system(None, psu_tap=tap, col_cap_mvar=cap))
    for g in c.gens:
        if g.kind != "sync":
            g.qmax = g.qmin = frac * (g.qmax if frac >= 0 else -g.qmin)
    res = solve(c)
    tie = next(f for f in res.flows if f["label"] == "GEN TIE 26-888001")
    return res, tie["pt"], tie["qt"]       # P, Q leaving 888001 toward the POI


def reactive_check(tap: float, cap: float = 0.0, where: str = "system") -> dict:
    """Can the plant reach 0.95 pf lagging and leading at the PSU high side? (TP-03)

    For each side the inverter Q is set (both inverters at the same fraction of
    their capability) so the high-side Q just meets 0.95 pf; if even the full
    capability falls short, the shortfall is reported. Inverter terminal
    voltages are read at that operating point. where="poi1.0" holds the POI at
    1.0 pu; "system" uses the 39-bus case. The collector capacitor is switched
    off for the leading side.
    """
    out = {"where": where, "psu_tap": tap, "cap_mvar": cap}
    for side, sign in (("lag", 1), ("lead", -1)):
        capx = cap if side == "lag" else 0.0
        res, p, q = _plant_q(where, tap, capx, sign * 1.0)
        need = sign * p * (1 / 0.95**2 - 1) ** 0.5
        out[f"{side}_q_full_cap"] = round(q, 1)
        out[f"{side}_q_needed"] = round(need, 1)
        if sign * q < sign * need:
            frac = sign * 1.0
            out[f"{side}_shortfall_mvar"] = round(sign * (need - q), 1)
        else:
            lo, hi = 0.0, 1.0
            for _ in range(40):
                mid = (lo + hi) / 2
                res, p, q = _plant_q(where, tap, capx, sign * mid)
                if sign * q >= sign * need:
                    hi = mid
                else:
                    lo = mid
            frac = sign * hi
            res, p, q = _plant_q(where, tap, capx, frac)
            out[f"{side}_shortfall_mvar"] = 0.0
        out[f"{side}_inverter_q_frac"] = round(frac, 3)
        out[f"{side}_v_pv_term"] = round(res.vm[888004], 4)
        out[f"{side}_v_es_term"] = round(res.vm[888006], 4)
        out[f"{side}_v_poi"] = round(res.vm[POI], 4)
        term = (res.vm[888004], res.vm[888006])
        out[f"{side}_terminals_ok"] = max(term) <= 1.10 and min(term) >= 0.90
    out["meets_095"] = (out["lag_shortfall_mvar"] == 0 and out["lead_shortfall_mvar"] == 0
                        and out["lag_terminals_ok"] and out["lead_terminals_ok"])
    return out


def runback(trigger: str, elements: list[str], mode: str = "proportional") -> list[dict]:
    """Plant output that clears a post-contingency overload (TP-04 mitigation).

    The plant is run back in 10 MW steps (solar and storage in proportion) and
    the MW it gives up goes back onto the machines that made room for it.
    """
    from model import add_plant, redispatch
    rows = []
    for mw in range(200, -1, -10):
        c = add_plant(redispatch(load_case39(), mw, mode))
        for g in c.gens:
            if g.kind != "sync":
                g.pg *= mw / PLANT_MW_AT_POI
        start = solved_case(c, solve(c))
        i = next(i for i, b in enumerate(c.branches) if b.label == trigger)
        res = solve(outage(start, "branch", i))
        pct = {f["label"]: f["pct"] for f in res.flows}
        rows.append(dict(mode=mode, plant_mw=mw, contingency=trigger,
                         **{f"{e} %": round(pct[e], 1) for e in elements}))
    return rows


def main():
    pre = load_case39()
    b0 = solve(pre)
    base_tables(pre, b0, "pre_base")
    s1, v1 = screen(pre, "pre-plant")
    _pre_names.update(r["contingency"] for r in s1)
    p1 = plant_case("proportional")
    b1 = solve(p1)
    base_tables(p1, b1, "post_base")
    s2, v2 = screen(p1, "plant, proportional")
    p2 = plant_case("bus39")
    s3, v3 = screen(p2, "plant, bus 39")
    # mitigation candidate for the small high-voltage items: lower POI schedule
    p4 = plant_case("proportional")
    for g in p4.gens:
        if g.vreg_bus:
            g.vsched = 1.04
    s4, v4 = screen(p4, "plant, proportional, POI 1.04")
    s3 += s4
    v3 += v4
    write("n1_summary.csv", s1 + s2 + s3)
    write("n1_violations.csv", v1 + v2 + v3)
    write("n1_plant_effect.csv", plant_caused(v1, v2, "plant, proportional")
          + plant_caused(v1, v3, "plant, bus 39")
          + plant_caused(v1, v3, "plant, proportional, POI 1.04"))
    write("reactive_check.csv", [reactive_check(t, cap, w) for w in ("system", "poi1.0")
                                 for cap in (0.0, 5.0, 10.0, 15.0, 20.0) for t in PSU_TAPS])
    rb = runback("L 26-27", ["L 2-25", "L 2-3"]) + runback("L 26-27", ["L 2-25", "L 2-3"], "bus39")
    write("runback.csv", rb)

    def nover(s, kind="branch"):
        return sum(1 for r in s if r["type"] == kind and r["n_over"] not in ("", 0))
    print(f"base: load {pre.load_mw():.1f} MW, losses {b0.losses_mw:.2f} MW, "
          f"swing {b0.pg[1]:.1f} MW")
    over100 = [r for r in v1 if r["kind"] == "thermal"]
    ctg100 = {r["contingency"] for r in v1 if r["kind"] == "thermal" and r["value"] > 100}
    print("pre-plant: thermal violation rows", len(over100))
    _report_rate_a(pre)
    print("post rows", len([r for r in v2 if r['kind'] == 'thermal']),
          [ (r['contingency'], r['element'], r['value']) for r in v2 if r['contingency'].startswith('L 26-27')])
    for r in [r for r in s1 if not r["converged"] or r["islanded"]]:
        print("  island/nc:", r["contingency"], r["islanded"])
    print(min((r for r in s1 if r["converged"] and r["vmin"] != ""), key=lambda r: r["vmin"]))


def _report_rate_a(case: Case):
    """Counts against rate A and 120% for comparison with the plan's pre-check."""
    start = solved_case(case, solve(case))
    a100 = a120 = 0
    for i, br in enumerate(case.branches):
        res = solve(outage(start, "branch", i))
        if res.message or not res.converged:
            print("   ", br.label, "islands", res.islanded[:6])
            continue
        mx = max(f["pct"] for f in res.flows)
        a100 += mx > 100
        a120 += mx > 120
    print(f"   branch outages loading another branch >100%: {a100}, >120%: {a120}")


if __name__ == "__main__":
    sys.exit(main())
