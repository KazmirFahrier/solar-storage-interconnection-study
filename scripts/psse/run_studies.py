"""Run the steady-state studies in PSS/E (TP-01, TP-02, TP-03, TP-04, TP-07).

Runs inside the Windows VM with the Python that the installed PSS/E release
supports. Usage:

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
    pats = [r"C:\Program Files\PTI\PSSE*\PSSPY*", r"C:\Program Files (x86)\PTI\PSSE*\PSSPY*",
            r"C:\Program Files\PTI\PSSE*\PSSBIN", r"C:\Program Files (x86)\PTI\PSSE*\PSSBIN",
            r"C:\Program Files\Siemens\PSSE*\PSSPY*", r"C:\Program Files\PTI\PSSEXplore*\PSSPY*",
            r"C:\Program Files (x86)\PTI\PSSEXplore*\PSSPY*"]
    hits = []
    for p in pats:
        hits += glob.glob(p)
    ver = "%d%d" % sys.version_info[:2]
    hits.sort(key=lambda h: (ver in h, h), reverse=True)
    return hits


for h in _find_psse():
    if h not in sys.path:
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
psspy.psseinit(150)
psspy.progress_output(6, "", [0, 0])     # quiet
_i, _f, _s = psspy.getdefaultint(), psspy.getdefaultreal(), psspy.getdefaultchar()

log("Portfolio study of a public test system and a fictional plant. Not a study of any real project.")
log("PSS/E version:", psspy.psseversion())
log("Python:", sys.version.replace("\n", " "))
log("started", time.strftime("%Y-%m-%d %H:%M:%S"))

NORMAL, EMERG, VMIN, VMAX = 100.0, 120.0, 0.94, 1.06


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
    _, (num,) = psspy.abusint(-1, 2, ["NUMBER"])
    _, (vm, va) = psspy.abusreal(-1, 2, ["PU", "ANGLED"])
    _, (name,) = psspy.abuschar(-1, 2, ["NAME"])
    return [dict(bus=n, name=nm.strip(), vm=round(v, 5), va=round(a, 4))
            for n, nm, v, a in zip(num, name, vm, va)]


def branches():
    """In-service lines and two-winding transformers, MVA at both ends, % of rate A."""
    rows = []
    for kind, f_int, f_real, f_char in (
            ("L", psspy.abrnint, psspy.abrnreal, psspy.abrnchar),
            ("T", psspy.atrnint, psspy.atrnreal, psspy.atrnchar)):
        _, (fb, tb) = f_int(-1, 1, 1, 1 if kind == "L" else 1, 1, ["FROMNUMBER", "TONUMBER"])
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
            rows.append(dict(element="%s %d-%d" % (kind, a, b), ckt=c.strip(), f=a, t=b,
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
        return psspy.two_winding_chng_6(a, b, ckt, [0] + [_i] * 15, [_f] * 24, [_f] * 12,
                                        _s, _s)
    # machine
    return psspy.machine_chng_3(a, "1", [0, _i, _i, _i, _i, _i, _i], [_f] * 17, _s)


def screen(stem, tag):
    """N-0 and N-1 by explicit loop (same method as the reference)."""
    read(stem)
    ok = fnsl() or fnsl(flat=True)
    log("%s N-0 converged=%s losses=%.2f MW" % (tag, ok, losses()))
    base = snapshot(stem + "_solved")
    write("%s_buses.csv" % tag, buses())
    write("%s_branches.csv" % tag, branches())
    write("%s_gens.csv" % tag, machines())
    elems = [(r["element"][0], r["f"], r["t"], r["ckt"]) for r in branches()]
    gens = [m["bus"] for m in machines() if m["bus"] not in (31, 39)]
    summary, viol = [], []
    ctgs = [("%s %d-%d" % e[:3], e) for e in elems] + [("G %d" % g, ("G", g, None, "1"))
                                                      for g in gens]
    for name, (kind, a, b, ckt) in ctgs:
        psspy.case(base)
        open_element(kind, a, b, ckt)
        conv = fnsl()
        if not conv:
            summary.append(dict(case=tag, contingency=name, converged=False))
            continue
        br = branches()
        bs = [r for r in buses() if r["bus"] < 888001]
        worst = max(br, key=lambda r: r["pct"] or 0)
        lo = min(bs, key=lambda r: r["vm"])
        hi = max(bs, key=lambda r: r["vm"])
        summary.append(dict(case=tag, contingency=name, converged=True,
                            max_pct=worst["pct"], max_branch=worst["element"],
                            vmin=lo["vm"], vmin_bus=lo["bus"], vmax=hi["vm"], vmax_bus=hi["bus"]))
        for r in br:
            if r["pct"] and r["pct"] > EMERG:
                viol.append(dict(case=tag, contingency=name, kind="thermal",
                                 element=r["element"], value=r["pct"], limit=EMERG))
        for r in bs:
            if r["vm"] < VMIN or r["vm"] > VMAX:
                viol.append(dict(case=tag, contingency=name, kind="voltage",
                                 element="bus %d" % r["bus"], value=r["vm"],
                                 limit=VMIN if r["vm"] < VMIN else VMAX))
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
