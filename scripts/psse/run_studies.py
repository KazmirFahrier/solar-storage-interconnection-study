"""Run the steady-state studies in PSS/E (TP-01, TP-02, TP-03, TP-04, TP-07).

Runs on Windows with a Python that the installed PSS/E release supports (3.13 or
3.14 x64 for PSS/E 36.7). Usage:

    python run_studies.py <study folder>

<study folder> holds data\\psse\\*.raw (pushed from the Mac) and receives
results\\psse\\*.csv and results\\psse\\run_log.txt. The tables have the same
columns as results/reference/*.csv so scripts/compare.py can set them side by
side.

Portfolio study of a public test system and a fictional plant.
Not a study of any real project.
"""
from __future__ import annotations

import csv
import glob
import os
import re
import sys
import time

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
RAW = os.path.join(ROOT, "data", "psse")
OUT = os.path.join(ROOT, "results", "psse")
os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, "run_log.txt"), "a")


def log(*a):
    msg = " ".join(str(x) for x in a)
    print(msg)
    LOG.write(msg + "\n")
    LOG.flush()


# ------------------------------------------------------------ find PSS/E
def _find_psse():
    pats = [r"C:\Program Files\PTI\PSSE*\*\PSSPY*",      # 35 and later: PSSE36\36.7\PSSPY314
            r"C:\Program Files\PTI\PSSE*\PSSPY*", r"C:\Program Files (x86)\PTI\PSSE*\PSSPY*",
            r"C:\Program Files\PTI\PSSE*\PSSBIN", r"C:\Program Files (x86)\PTI\PSSE*\PSSBIN",
            r"C:\Program Files\Siemens\PSSE*\PSSPY*", r"C:\Program Files\PTI\PSSEXplore*\PSSPY*",
            r"C:\Program Files (x86)\PTI\PSSEXplore*\PSSPY*"]
    hits = []
    for p in pats:
        hits += glob.glob(p)
    # only the folder built for this Python: another version's .pyc files do not load
    ver = "PSSPY%d%d" % sys.version_info[:2]
    hits = [h for h in hits if os.path.basename(h).upper() == ver]
    hits.sort(key=lambda h: [int(x) for x in re.findall(r"\d+", os.path.dirname(h))], reverse=True)
    return hits[:1]


for h in _find_psse():
    sys.path.insert(0, h)
    binp = os.path.join(os.path.dirname(h), "PSSBIN")
    for d in (h, binp):
        if os.path.isdir(d):
            os.environ["PATH"] = d + ";" + os.environ["PATH"]
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(d)

try:
    import psse36  # noqa: F401
except ImportError:
    try:
        import psse35  # noqa: F401
    except ImportError:
        pass
import psspy  # noqa: E402
import redirect  # noqa: E402

redirect.psse2py()
psspy.psseinit(0)            # default size level of the installed licence
psspy.progress_output(6, "", [0, 0])     # quiet
_i, _f, _s = psspy.getdefaultint(), psspy.getdefaultreal(), psspy.getdefaultchar()

log("Portfolio study of a public test system and a fictional plant. Not a study of any real project.")
log("PSS/E version:", psspy.psseversion())
log("Python:", sys.version.replace("\n", " "))
log("started", time.strftime("%Y-%m-%d %H:%M:%S"))

NORMAL, EMERG, VMIN, VMAX = 100.0, 120.0, 0.94, 1.06
PLANT_VMIN, PLANT_VMAX = 0.90, 1.10      # plant-internal buses, as in the reference
SWING = 31


def write(name, rows):
    if not rows:
        open(os.path.join(OUT, name), "w").close()
        return
    with open(os.path.join(OUT, name), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def read(stem):
    ierr = psspy.readrawversion(0, "33", os.path.join(RAW, stem + ".raw"))
    if ierr:
        raise RuntimeError("readrawversion %s ierr=%d" % (stem, ierr))


def fnsl(flat=False):
    # options: tap adj off, area interchange off, phase shift off, dc tap off,
    # switched shunt off, flat start, var limits applied immediately, non-div stop
    ierr = psspy.fnsl([0, 0, 0, 0, 0, 1 if flat else 0, 0, 0])
    return ierr == 0 and psspy.solved() == 0


def buses():
    """In-service buses only, so islanded buses do not count as voltage violations."""
    _, (num,) = psspy.abusint(-1, 1, ["NUMBER"])
    _, (vm, va) = psspy.abusreal(-1, 1, ["PU", "ANGLED"])
    _, (name,) = psspy.abuschar(-1, 1, ["NAME"])
    return [dict(bus=n, name=nm.strip(), vm=round(v, 5), va=round(a, 4))
            for n, nm, v, a in zip(num, name, vm, va)]


def _labels():
    """Branch names used by the reference tables (plant branches have their own names)."""
    out = {}
    for f in ("pre_base_branches.csv", "post_base_branches.csv"):
        p = os.path.join(ROOT, "results", "reference", f)
        if os.path.exists(p):
            with open(p) as fh:
                for r in csv.DictReader(fh):
                    out[(frozenset((int(r["f"]), int(r["t"]))), r["ckt"].strip())] = r["element"]
    return out


LABELS = _labels()


def branches():
    """In-service lines and two-winding transformers, MVA at both ends, % of rate A."""
    rows = []
    for kind, f_int, f_real, f_char in (
            ("L", psspy.abrnint, psspy.abrnreal, psspy.abrnchar),
            ("T", psspy.atrnint, psspy.atrnreal, psspy.atrnchar)):
        _, (fb, tb) = f_int(-1, 1, 1, 1, 1, ["FROMNUMBER", "TONUMBER"])
        _, (ckt,) = f_char(-1, 1, 1, 1, 1, ["ID"])
        _, (p, q, mva, rate) = f_real(-1, 1, 1, 1, 1, ["P", "Q", "MVA", "RATEA"])
        # flows at the other end: swap orientation (ties=1 owner=1 flag=1 entry=2 = both ends)
        _, (fb2, tb2) = f_int(-1, 1, 1, 1, 2, ["FROMNUMBER", "TONUMBER"])
        _, (ckt2,) = f_char(-1, 1, 1, 1, 2, ["ID"])
        _, (mva2,) = f_real(-1, 1, 1, 1, 2, ["MVA"])
        other = {(a, b, c.strip()): m for a, b, c, m in zip(fb2, tb2, ckt2, mva2)}
        for a, b, c, pp, qq, m, r in zip(fb, tb, ckt, p, q, mva, rate):
            m2 = other.get((b, a, c.strip()), m)
            big = max(m, m2)
            name = LABELS.get((frozenset((a, b)), c.strip()), "%s %d-%d" % (kind, a, b))
            rows.append(dict(element=name, kind=kind, ckt=c.strip(), f=a, t=b,
                             p_from=round(pp, 2), q_from=round(qq, 2), mva=round(big, 1),
                             rate_a=r, pct=round(100 * big / r, 1) if r else ""))
    return rows


def machines():
    _, (bus,) = psspy.amachint(-1, 4, ["NUMBER"])
    _, (pg, qg, qmax, qmin) = psspy.amachreal(-1, 4, ["PGEN", "QGEN", "QMAX", "QMIN"])
    return [dict(bus=b, pg=round(p, 2), qg=round(q, 2), qmax=x, qmin=n)
            for b, p, q, x, n in zip(bus, pg, qg, qmax, qmin)]


def losses():
    _, cmpl = psspy.systot("LOSS")
    return cmpl.real


def snapshot(tag):
    path = os.path.join(OUT, tag + ".sav")
    psspy.save(path)
    return path


def open_element(kind, a, b=None, ckt="1"):
    if kind == "L":
        return psspy.branch_chng_3(a, b, ckt, [0, _i, _i, _i, _i, _i], [_f] * 12, [_f] * 12, _s)
    if kind == "T":
        # 16 integers, 21 reals, 12 ratings; returns (ierr, realaro)
        return psspy.two_winding_chng_6(a, b, ckt, [0] + [_i] * 15, [_f] * 21, [_f] * 12,
                                        _s, _s)[0]
    # machine
    ierr = psspy.machine_chng_3(a, "1", [0] + [_i] * 6, [_f] * 17)
    return ierr or pickup(a)


def pickup(tripped):
    """Share the lost MW over the synchronous machines in proportion to Pmax.

    Same governor pickup as scripts/contingency.py: the swing machine's share is
    left to the solution, and inverter-based machines (888xxx) do not respond.
    """
    _, (bus, st) = psspy.amachint(-1, 4, ["NUMBER", "STATUS"])
    _, (pg, pmax) = psspy.amachreal(-1, 4, ["PGEN", "PMAX"])
    lost = next(p for b, p in zip(bus, pg) if b == tripped)
    pick = [(b, p, m) for b, s, p, m in zip(bus, st, pg, pmax)
            if s and b != tripped and b < 888001]
    tot = sum(m for _b, _p, m in pick)
    for b, p, m in pick:
        if b == SWING:
            continue
        ierr = psspy.machine_chng_3(b, "1", [_i] * 7, [p + lost * m / tot] + [_f] * 16)
        if ierr > 0:
            return ierr
    return 0


def drop_islands():
    """Disconnect islands that have no swing bus (activity TREE)."""
    ierr, n = psspy.tree(1, -1)
    while ierr == 0 and n > 0:
        ierr, n = psspy.tree(2, 1)
    return ierr


def screen(stem, tag):
    """N-0 and N-1 by explicit loop (same method as the reference)."""
    read(stem)
    ok = fnsl() or fnsl(flat=True)
    log("%s N-0 converged=%s losses=%.2f MW" % (tag, ok, losses()))
    base = snapshot(stem + "_solved")
    write("%s_buses.csv" % tag, buses())
    write("%s_branches.csv" % tag, branches())
    write("%s_gens.csv" % tag, machines())
    summary, viol = [], []

    def record(name, br, bs, islanded, limit):
        worst = max(br, key=lambda r: r["pct"] or 0)
        # lowest/highest voltage on buses 1-29, as in the reference summary; the
        # limits are still checked on every in-service bus below
        net = [r for r in bs if r["bus"] < 30]
        lo, hi = min(net, key=lambda r: r["vm"]), max(net, key=lambda r: r["vm"])
        summary.append(dict(case=tag, contingency=name, converged=True, islanded=islanded,
                            max_pct=worst["pct"], max_branch=worst["element"],
                            vmin=round(lo["vm"], 4), vmin_bus=lo["bus"],
                            vmax=round(hi["vm"], 4), vmax_bus=hi["bus"]))
        for r in br:
            if r["pct"] and r["pct"] > limit:
                viol.append(dict(case=tag, contingency=name, kind="thermal",
                                 element=r["element"], value=r["pct"], limit=limit))
        for r in bs:
            plant = r["bus"] >= 888001
            lo_lim, hi_lim = (PLANT_VMIN, PLANT_VMAX) if plant else (VMIN, VMAX)
            if r["vm"] < lo_lim - 1e-6 or r["vm"] > hi_lim + 1e-6:
                viol.append(dict(case=tag, contingency=name,
                                 kind="plant voltage" if plant else "voltage",
                                 element="bus %d" % r["bus"], value=round(r["vm"], 4),
                                 limit=lo_lim if r["vm"] < lo_lim else hi_lim))

    def failed(name, why):
        log("  %s %s: %s" % (tag, name, why))
        summary.append(dict(case=tag, contingency=name, converged=False, islanded=why,
                            max_pct="", max_branch="", vmin="", vmin_bus="", vmax="", vmax_bus=""))

    if not ok:
        failed("N-0 (base)", "base case did not solve")
        return summary, viol
    br0, bs0 = branches(), buses()
    all_buses = {r["bus"] for r in bs0}
    record("N-0 (base)", br0, bs0, "", NORMAL)
    gens = [m["bus"] for m in machines() if m["bus"] not in (SWING, 39)]
    ctgs = [(r["element"] + (" ckt " + r["ckt"] if r["ckt"] != "1" else ""),
             (r["kind"], r["f"], r["t"], r["ckt"])) for r in br0]
    ctgs += [("G %d" % g, ("G", g, None, "1")) for g in gens]
    for name, (kind, a, b, ckt) in ctgs:
        ierr = psspy.case(base)
        if ierr:
            raise RuntimeError("case %s ierr=%d" % (base, ierr))
        ierr = open_element(kind, a, b, ckt)
        if ierr > 0:
            raise RuntimeError("could not open %s, ierr=%d" % (name, ierr))
        drop_islands()
        _, (left,) = psspy.abusint(-1, 1, ["NUMBER"])
        lost = sorted(all_buses - set(left))
        if len(left) < len(all_buses) / 2.0:
            failed(name, "swing bus islanded")
            continue
        if not fnsl():
            failed(name, "did not converge")
            continue
        record(name, branches(), buses(), " ".join(map(str, lost)), EMERG)
    return summary, viol


def main():
    s_all, v_all = [], []
    for stem, tag in (("case39_pre", "pre"), ("case39_plant", "post"),
                      ("case39_plant_bus39", "post_bus39")):
        s, v = screen(stem, tag)
        s_all += s
        v_all += v
    write("n1_summary.csv", s_all)
    write("n1_violations.csv", v_all)
    log("finished", time.strftime("%Y-%m-%d %H:%M:%S"))


if __name__ == "__main__":
    main()
