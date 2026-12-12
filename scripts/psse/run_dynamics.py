"""Dynamics in PSS/E (TP-05 model usability tests, TP-06 stability study).

Runs inside the VM after run_studies.py (it reuses its PSS/E set-up):

    python run_dynamics.py <study folder>

Writes results\\psse\\dyn_*.csv (channel traces), dyn_summary.csv and adds to
run_log.txt. Events mirror scripts/dynamics.py so the two can be compared.

Portfolio study of a public test system and a fictional plant.
Not a study of any real project.
"""
from __future__ import annotations

import csv
import os
import sys

sys.argv = sys.argv[:2]
import run_studies as rs  # noqa: E402  (finds PSS/E, opens the log)

psspy, log, RAW, OUT = rs.psspy, rs.log, rs.RAW, rs.OUT
import dyntools  # noqa: E402

F0 = 60.0
NORMAL_CYC = 5.0
FAULTS = [(26, (26, 27)), (26, (26, 28)), (26, (26, 29)), (26, (25, 26)), (27, (26, 27)),
          (25, (25, 26)), (28, (26, 28)), (29, (26, 29)), (25, (2, 25)), (2, (2, 25))]


def setup(stem, dyr):
    rs.read(stem)
    if not rs.fnsl():
        rs.fnsl(flat=True)
    psspy.cong(0)
    # loads: constant impedance for P and Q (same as the reference model)
    psspy.conl(0, 1, 1, [0, 0], [0.0, 100.0, 0.0, 100.0])
    psspy.conl(0, 1, 2, [0, 0], [0.0, 100.0, 0.0, 100.0])
    psspy.conl(0, 1, 3, [0, 0], [0.0, 100.0, 0.0, 100.0])
    psspy.ordr(0)
    psspy.fact()
    psspy.tysl(0)
    ierr = psspy.dyre_new([1, 1, 1, 1], os.path.join(RAW, dyr), "", "", "")
    if ierr:
        raise RuntimeError("dyre_new %s ierr=%d" % (dyr, ierr))
    psspy.dynamics_solution_param_2([99, rs._i, rs._i, rs._i, rs._i, rs._i, rs._i, rs._i],
                                    [rs._f, rs._f, 1.0 / (4 * F0), rs._f, rs._f, rs._f, rs._f,
                                     rs._f])
    psspy.machine_array_channel([-1, 1, 0], "", "")      # angle
    psspy.machine_array_channel([-1, 2, 0], "", "")      # PELEC
    psspy.machine_array_channel([-1, 3, 0], "", "")      # QELEC
    for b in (26, 25, 27, 888001, 888004, 888006):
        psspy.voltage_channel([-1, -1, -1, b], "V%d" % b)


def simulate(tag, stem, dyr, events, t_end):
    setup(stem, dyr)
    out = os.path.join(OUT, "dyn_%s.out" % tag)
    psspy.strt_2([0, 1], out)
    t = 0.0
    for (te, kind, arg) in events:
        psspy.run(0, te, 1000, 4, 0)
        if kind == "fault":
            psspy.dist_bus_fault(arg, 1, 0.0, [0.0, -2.0e11])
        elif kind == "clear":
            psspy.dist_clear_fault(1)
        elif kind == "trip":
            psspy.dist_branch_trip(arg[0], arg[1], "1")
        t = te
    psspy.run(0, t_end, 1000, 4, 0)
    chn = dyntools.CHNF(out)
    _sh, ids, data = chn.get_data()
    keys = sorted(k for k in data if k != "time")
    with open(os.path.join(OUT, "dyn_%s.csv" % tag), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t"] + [ids[k] for k in keys])
        for i, tt in enumerate(data["time"]):
            w.writerow([tt] + [data[k][i] for k in keys])
    return ids, data


def angle_spread(ids, data):
    angs = [k for k in ids if str(ids[k]).upper().startswith("ANGL")]
    spread = 0.0
    for i in range(len(data["time"])):
        vals = [data[k][i] for k in angs]
        spread = max(spread, max(vals) - min(vals))
    return spread


def drift(ids, data):
    pel = [k for k in ids if str(ids[k]).upper().startswith("POWR")]
    return max(abs(data[k][-1] - data[k][0]) for k in pel) * 100.0 if pel else float("nan")


def main():
    rows = []
    for tag, stem, dyr in (("flat_pre", "case39_pre", "case39_pre.dyr"),
                           ("flat_plant", "case39_plant", "case39_plant.dyr")):
        ids, data = simulate(tag, stem, dyr, [], 20.0)
        d = drift(ids, data)
        rows.append(dict(run=tag, result="max drift %.4f MW" % d, passes=d < 0.1))
        log(tag, "drift MW", d)
    for fb, (a, b) in FAULTS:
        for tag, stem, dyr in (("pre", "case39_pre", "case39_pre.dyr"),
                               ("plant", "case39_plant", "case39_plant.dyr")):
            name = "%s_f%d_%d_%d" % (tag, fb, a, b)
            t0, tc = 0.1, 0.1 + NORMAL_CYC / F0
            ids, data = simulate(name, stem, dyr, [(t0, "fault", fb), (tc, "clear", None),
                                                   (tc, "trip", (a, b))], 5.0)
            sp = angle_spread(ids, data)
            rows.append(dict(run=name, result="max angle spread %.1f deg" % sp, passes=sp < 180))
            log(name, "spread", sp)
    for scr in (3, 10):
        name = "usability_scr%d" % scr
        ids, data = simulate(name, "smib_scr%d" % scr, "smib.dyr",
                             [(1.0, "fault", 26), (1.0 + 9 / F0, "clear", None)], 20.0)
        vk = [k for k in ids if "V26" in str(ids[k]).upper()][0]
        rec = next((t - 1.0 - 9 / F0 for t, v in zip(data["time"], data[vk])
                    if t > 1.0 + 9 / F0 and v >= 0.9), None)
        rows.append(dict(run=name, result="V back to 0.9 pu after %s s" % rec,
                         passes=rec is not None and rec <= 5.0))
    rs.write("dyn_summary.csv", rows)
    log("dynamics finished")


if __name__ == "__main__":
    main()
