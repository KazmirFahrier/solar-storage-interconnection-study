"""TP-01 validation: compare base-case solutions from independent solvers.

1. This study's reference solver (scripts/powerflow.py) on the MATPOWER file.
2. pandapower's own copy of the 39-bus case (pandapower.networks.case39),
   solved with reactive limits enforced.
3. The solution stored in the MATPOWER file itself (MATPOWER without limits).
4. PSS/E, once results/psse/pre_buses.csv exists.

Gate (plan, end of week 3): voltages within 0.001 pu, losses within 0.5 MW.
Writes results/validation_buses.csv and results/validation_summary.csv.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

from model import load_case39
from powerflow import solve

ROOT = Path(__file__).resolve().parents[1]


def pandapower_solution():
    import warnings
    warnings.filterwarnings("ignore")
    import pandapower as pp
    import pandapower.networks as pn
    net = pn.case39()
    pp.runpp(net, enforce_q_lims=True, numba=False)
    vm = {int(net.bus.name.iloc[i]) if str(net.bus.name.iloc[i]).isdigit() else i + 1:
          net.res_bus.vm_pu.iloc[i] for i in range(len(net.bus))}
    va = {k: net.res_bus.va_degree.iloc[i] for i, k in enumerate(vm)}
    loss = net.res_line.pl_mw.sum() + net.res_trafo.pl_mw.sum()
    return vm, va, loss, float(net.res_ext_grid.p_mw.iloc[0])


def psse_solution():
    f = ROOT / "results" / "psse" / "pre_buses.csv"
    if not f.exists():
        return None
    rows = list(csv.DictReader(open(f)))
    log = (f.parent / "run_log.txt").read_text()
    m = re.search(r"^pre N-0 converged=True losses=([\d.]+) MW", log, re.M)
    return ({int(r["bus"]): float(r["vm"]) for r in rows}, {int(r["bus"]): float(r["va"]) for r in rows},
            float(m.group(1)) if m else None)


def main() -> int:
    c = load_case39()
    ref = solve(c)
    pvm, pva, ploss, pswing = pandapower_solution()
    ps = psse_solution()
    rows = []
    for n in sorted(ref.vm):
        r = dict(bus=n, vm_ref=round(ref.vm[n], 5), va_ref=round(ref.va[n], 4),
                 vm_pandapower=round(pvm[n], 5), va_pandapower=round(pva[n], 4),
                 vm_matpower_file=round(c.buses[n].vm, 5), va_matpower_file=round(c.buses[n].va, 4))
        if ps:
            r.update(vm_psse=ps[0].get(n, ""), va_psse=ps[1].get(n, ""))
        rows.append(r)
    out = ROOT / "results" / "validation_buses.csv"
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    dv_pp = max(abs(r["vm_ref"] - r["vm_pandapower"]) for r in rows)
    da_pp = max(abs(r["va_ref"] - r["va_pandapower"]) for r in rows)
    dv_mp = max(abs(r["vm_ref"] - r["vm_matpower_file"]) for r in rows)
    summ = [
        dict(comparison="reference vs pandapower", max_dv_pu=round(dv_pp, 6),
             max_dangle_deg=round(da_pp, 4), loss_ref_mw=round(ref.losses_mw, 3),
             loss_other_mw=round(ploss, 3), swing_ref_mw=round(ref.pg[1], 2),
             swing_other_mw=round(pswing, 2),
             gate_pass=dv_pp <= 0.001 and abs(ref.losses_mw - ploss) <= 0.5),
        dict(comparison="reference vs MATPOWER file (no Q limits)", max_dv_pu=round(dv_mp, 6),
             max_dangle_deg=round(max(abs(r["va_ref"] - r["va_matpower_file"]) for r in rows), 4),
             loss_ref_mw=round(ref.losses_mw, 3), loss_other_mw="", swing_ref_mw=round(ref.pg[1], 2),
             swing_other_mw=677.871, gate_pass=dv_mp <= 0.001),
    ]
    if ps:
        dv = max(abs(r["vm_ref"] - float(r["vm_psse"])) for r in rows if r.get("vm_psse") != "")
        da = max(abs(r["va_ref"] - float(r["va_psse"])) for r in rows if r.get("va_psse") != "")
        loss = ps[2]
        summ.append(dict(comparison="reference vs PSS/E", max_dv_pu=round(dv, 6), max_dangle_deg=round(da, 4),
                         loss_ref_mw=round(ref.losses_mw, 3), loss_other_mw="" if loss is None else loss,
                         swing_ref_mw="", swing_other_mw="",
                         gate_pass=dv <= 0.001 and loss is not None and abs(ref.losses_mw - loss) <= 0.5))
    with open(ROOT / "results" / "validation_summary.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summ[0]))
        w.writeheader()
        w.writerows(summ)
    for s in summ:
        print(s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
