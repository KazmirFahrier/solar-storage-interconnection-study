"""Dynamics in PSS/E (TP-05 model usability tests, TP-06 stability study).

Runs after run_studies.py (it reuses its PSS/E set-up):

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


CHAN_BUSES = (26, 25, 27, 888001, 888004, 888006)


def check(what, ierr):
    """Stop on any API error instead of writing results from a broken run."""
    if isinstance(ierr, (tuple, list)):
        ierr = ierr[0]
    if ierr and ierr > 0:
        raise RuntimeError("%s ierr=%d" % (what, ierr))


def setup(stem, dyr):
    rs.read(stem)
    if not rs.fnsl() and not rs.fnsl(flat=True):
        raise RuntimeError("%s did not solve" % stem)
    check("cong", psspy.cong(0))
    # loads: constant impedance for P and Q (same as the reference model)
    check("conl 1", psspy.conl(0, 1, 1, [0, 0], [0.0, 100.0, 0.0, 100.0]))
    check("conl 2", psspy.conl(0, 1, 2, [0, 0], [0.0, 100.0, 0.0, 100.0]))
    check("conl 3", psspy.conl(0, 1, 3, [0, 0], [0.0, 100.0, 0.0, 100.0]))
    check("ordr", psspy.ordr(0))
    check("fact", psspy.fact())
    check("tysl", psspy.tysl(0))
    # channels outlive dyre_new; without this they pile up from run to run
    check("delete channels", psspy.delete_all_plot_channels())
    ierr = psspy.dyre_new([1, 1, 1, 1], os.path.join(RAW, dyr), "", "", "")
    if ierr:
        raise RuntimeError("dyre_new %s ierr=%d" % (dyr, ierr))
    psspy.dynamics_solution_param_2([99, rs._i, rs._i, rs._i, rs._i, rs._i, rs._i, rs._i],
                                    [rs._f, rs._f, 1.0 / (4 * F0), rs._f, rs._f, rs._f, rs._f,
                                     rs._f])
    # one call per machine and quantity: the API has no "all machines" form
    _, (mach,) = psspy.amachint(-1, 1, ["NUMBER"])
    for code, label in ((1, "ANGL"), (2, "POWR"), (3, "VARS")):
        for b in mach:
            check("machine channel %s %d" % (label, b),
                  psspy.machine_array_channel([-1, code, b], "1", "%s %d" % (label, b)))
    _, (present,) = psspy.abusint(-1, 1, ["NUMBER"])
    for b in CHAN_BUSES:
        if b in present:                                 # the SMIB cases have no 25 or 27
            check("voltage channel %d" % b,
                  psspy.voltage_channel([-1, -1, -1, b], "V%d" % b))


INIT_OK = {}


def simulate(tag, stem, dyr, events, t_end):
    setup(stem, dyr)
    out = os.path.join(OUT, "dyn_%s.out" % tag)
    # option 2 = 0: a machine without a model is an error, never netted silently
    check("strt_2", psspy.strt_2([0, 0], out))
    init = psspy.okstrt()
    INIT_OK[tag] = init == 0
    if init:
        log(tag, "initial conditions suspect, okstrt =", init)
    for (te, kind, arg) in events:
        check("run", psspy.run(0, te, 1000, 4, 0))
        if kind == "fault":
            check("fault", psspy.dist_bus_fault(arg, 1, 0.0, [0.0, -2.0e11]))
        elif kind == "clear":
            check("clear", psspy.dist_clear_fault(1))
        elif kind == "trip":
            check("trip", psspy.dist_branch_trip(arg[0], arg[1], "1"))
    check("run", psspy.run(0, t_end, 1000, 4, 0))
    chn = dyntools.CHNF(out)
    _sh, ids, data = chn.get_data()
    keys = sorted(k for k in data if k != "time")
    with open(os.path.join(OUT, "dyn_%s.csv" % tag), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t"] + [ids[k] for k in keys])
        for i, tt in enumerate(data["time"]):
            w.writerow(["%.7g" % x for x in [tt] + [data[k][i] for k in keys]])
    return ids, data


def angle_spread(ids, data):
    """Largest angle between synchronous machines; inverters have no rotor angle."""
    angs = [k for k in ids if str(ids[k]).upper().startswith("ANGL")
            and int(str(ids[k]).split()[1]) < 888001]
    spread = 0.0
    for i in range(len(data["time"])):
        vals = [data[k][i] for k in angs]
        spread = max(spread, max(vals) - min(vals))
    return spread


def drift(ids, data):
    pel = [k for k in ids if str(ids[k]).upper().startswith("POWR")]
    if not pel:
        raise RuntimeError("no machine power channels were recorded")
    # largest departure from the starting output at any time, not only at the end
    return max(abs(v - data[k][0]) for k in pel for v in data[k]) * 100.0


def recovery(time, volt, t_clear, level=0.9):
    """Seconds after clearing until the voltage is at or above `level` for the rest
    of the run; None if it ends below. A brief spike through `level` does not count."""
    if volt[-1] < level:
        return None
    below = [t for t, v in zip(time, volt) if t > t_clear + 1e-4 and v < level]
    return max(below) - t_clear if below else 0.0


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
        rec = recovery(data["time"], data[vk], 1.0 + 9 / F0)
        pel = [k for k in ids if str(ids[k]).upper().startswith("POWR 888")]
        p0, p1 = (100.0 * sum(data[k][i] for k in pel) for i in (0, -1))
        res = "POI voltage %s; at 20 s V %.3f pu, plant %.1f MW (%.1f before)" % (
            "stays below 0.9 pu" if rec is None else "back above 0.9 pu for good %.3f s after clearing" % rec,
            data[vk][-1], p1, p0)
        rows.append(dict(run=name, result=res, passes=rec is not None and rec <= 5.0))
        log(name, res)
    for r in rows:
        r["init_ok"] = INIT_OK.get(r["run"], "")
    rs.write("dyn_summary.csv", rows)
    log("dynamics finished")


if __name__ == "__main__":
    main()
