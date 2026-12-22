"""SCR 3 recovery: sensitivity runs. Scratch copy; the study's own files are only read.

usage: scr3.py <repo> <work folder> <out folder> <group>
"""
import csv
import os
import re
import shutil
import sys

repo, work, out, group = [os.path.abspath(a) for a in sys.argv[1:4]] + [sys.argv[4]]
os.makedirs(os.path.join(work, "data", "psse"), exist_ok=True)
os.makedirs(out, exist_ok=True)
for f in os.listdir(os.path.join(repo, "data", "psse")):
    shutil.copy(os.path.join(repo, "data", "psse", f), os.path.join(work, "data", "psse", f))
sys.path.insert(0, os.path.join(repo, "scripts", "psse"))
sys.argv = ["x", work]
import run_dynamics as d  # noqa: E402

p, F0 = d.psspy, 60.0
PV, ES = 888004, 888006
TC = 1.0 + 9 / F0
# CON offsets (Model Library 36.7.1): model type, offset for REECA1 / REECC1
EL = dict(Vdip=(0, 0), Vup=(1, 1), dbd1=(3, 3), dbd2=(4, 4), Kqv=(5, 5), Imax=(27, 23), Tpord=(28, 24))
GEN = dict(Rrpwr=1, Volim=5, Khv=10, Iqrmax=11, Iqrmin=12)
AUX = dict(Kp=1, Ki=2, Vfrz=5, Kc=8)


def idx(bus, kind, what):
    ierr, v = p.windmind(bus, "1", kind, what)
    if ierr:
        raise RuntimeError("windmind %s %s %s %d" % (bus, kind, what, ierr))
    return v


def set_con(name, val):
    for col, bus in enumerate((PV, ES)):
        if name in EL:
            i = idx(bus, "WELEC", "CON") + EL[name][col]
        elif name in GEN:
            i = idx(bus, "WGEN", "CON") + GEN[name]
        else:
            i = idx(bus, "WAUX", "CON") + AUX[name]
        d.check("change_con", p.change_con(i, val))


def edit_raw(stem, raw):
    """Write a changed copy of a test-system RAW file; returns the new stem."""
    if not raw or not stem.startswith("smib"):
        return stem
    t = open(os.path.join(work, "data", "psse", stem + ".raw")).read()
    if "vs" in raw:                                   # inverter terminal schedule
        t, n = re.subn(r"(888004|888006)(,'1 ',(?:[^,]*,){4})1\.00000,", r"\g<1>\g<2>%.5f," % raw["vs"], t)
        assert n == 2, n
    if "tap" in raw:                                  # main transformer, high side
        a = t.index("888001,888002,")
        b = t.index("1.00000,0.000,0.000,", a)
        t = t[:b] + "%.5f" % raw["tap"] + t[b + 7:]
    if "cap" in raw:                                  # fixed shunt at the collector bus
        k = "BEGIN FIXED SHUNT DATA\n"
        assert t.count(k) == 1
        t = t.replace(k, k + "888002,'1 ',1,0.000,%.3f\n" % raw["cap"])
    new = stem + "_" + "_".join("%s%g" % kv for kv in raw.items())
    open(os.path.join(work, "data", "psse", new + ".raw"), "w").write(t)
    return new


def run(tag, stem, dyr, cons, raw=None, fault=True, t_end=20.0, mid=(), delt=None, save=False):
    d.setup(edit_raw(stem, raw), dyr)
    if delt:
        i, f = d.rs._i, d.rs._f
        p.dynamics_solution_param_2([99] + [i] * 7, [f, f, delt] + [f] * 5)
    for k, v in cons.items():
        set_con(k, v)
    if save:
        for bus, lab in ((PV, "PV"), (ES, "ES")):
            s = idx(bus, "WGEN", "STATE")
            e = idx(bus, "WELEC", "STATE")
            a = idx(bus, "WAUX", "STATE")
            v = idx(bus, "WAUX", "VAR")
            for n, i in (("Ip %s" % lab, s), ("Iq %s" % lab, s + 1), ("Vfilt %s" % lab, e),
                         ("Q_PI %s" % lab, e + 2), ("Iqbase %s" % lab, e + 4), ("Pord %s" % lab, e + 5),
                         ("PlantQ_PI %s" % lab, a + 2), ("PlantP_PI %s" % lab, a + 5)):
                d.check("state " + n, p.state_channel([-1, i], n))
            for n, i in (("Qcmd %s" % lab, v + 1), ("Pref %s" % lab, v + 6)):
                d.check("var " + n, p.var_channel([-1, i], n))
        v = idx(ES, "WELEC", "VAR")
        d.check("var", p.var_channel([-1, v + 2], "Ipcmd ES"))
        d.check("var", p.var_channel([-1, v + 3], "Iqcmd ES"))
    f = os.path.join(work, tag + ".out")
    d.check("strt", p.strt_2([0, 0], f))
    init = p.okstrt()
    nplt = 4 if not delt else int(round(1 / 60.0 / delt))
    ev = [(1.0, lambda: p.dist_bus_fault(26, 1, 0.0, [0.0, -2.0e11])), (TC, lambda: p.dist_clear_fault(1))] if fault else []
    ev += [(t, (lambda k=k, v=v: set_con(k, v))) for t, k, v in mid]
    for t, fn in sorted(ev, key=lambda e: e[0]):
        d.check("run", p.run(0, t, 9999, nplt, 0))
        d.check("event", fn() or 0)
    d.check("run", p.run(0, t_end, 9999, nplt, 0))
    _, ids, data = d.dyntools.CHNF(f).get_data()
    data = {str(ids[k]).strip() if k != "time" else "t": data[k] for k in data}
    if save:
        keys = ["t"] + [k for k in data if k != "t"]
        with open(os.path.join(out, tag + ".csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(keys + ["dip flag PV", "dip flag ES"])
            for n in range(len(data["t"])):
                flag = [int(not (0.9 < data[x][n] < 1.1)) for x in ("V888004", "V888006")]
                w.writerow(["%.6g" % data[k][n] for k in keys] + flag)
    return init, data


def smib(name, change, cons, raw=None, **kw):
    row = dict(case=name, change=change)
    for scr in (3, 10):
        try:
            init, x = run("%s_scr%d" % (name, scr), "smib_scr%d" % scr, "smib.dyr", cons, raw, **kw)
        except RuntimeError as e:
            row["scr%d_result" % scr] = "error: %s" % e
            continue
        rec = d.recovery(x["t"], x["V26"], TC)
        tot = [100 * (a + b) for a, b in zip(x["POWR 888004"], x["POWR 888006"])]
        n20 = [v for t, v in zip(x["t"], x["V26"]) if t > 15]
        row.update({"scr%d_init_ok" % scr: init == 0, "scr%d_v_poi_pre" % scr: round(x["V26"][0], 4),
                    "scr%d_recovery_s" % scr: "never" if rec is None else round(rec, 3),
                    "scr%d_v_poi_end" % scr: round(x["V26"][-1], 4),
                    "scr%d_vt_pv_end" % scr: round(x["V888004"][-1], 4),
                    "scr%d_p_pre" % scr: round(tot[0], 1), "scr%d_p_end" % scr: round(tot[-1], 1),
                    "scr%d_v_max_after" % scr: round(max(v for t, v in zip(x["t"], x["V26"]) if t > TC + .001), 3),
                    "scr%d_v_swing_last5s" % scr: round(max(n20) - min(n20), 5),
                    "scr%d_passes" % scr: rec is not None and rec <= 5.0})
    return row


def flat(cons):
    _, x = run("flat", "case39_plant", "case39_plant.dyr", cons, fault=False)
    return round(max(abs(v - x[k][0]) for k in x if k.startswith("POWR") for v in x[k]) * 100, 4)


if __name__ == "__main__":
    rows = []
    if group == "mechanism":
        # full histories of the unchanged case, then the release test
        run("trace_scr3", "smib_scr3", "smib.dyr", {}, save=True)
        run("trace_scr10", "smib_scr10", "smib.dyr", {}, save=True)
        run("release_scr3", "smib_scr3", "smib.dyr", {}, save=True,
            mid=((6.0, "Vdip", 0.8), (10.0, "Vdip", 0.9)))
    else:
        V = [
            ("base", "none", {}, None, {}),
            ("half_step", "time step 1/480 s (numerical check)", {}, None, dict(delt=1 / 480.0)),
            ("vup_1.2", "Vup 1.1 -> 1.2", dict(Vup=1.2), None, {}),
            ("vdip_0.88", "Vdip 0.9 -> 0.88", dict(Vdip=0.88), None, {}),
            ("vdip_0.85", "Vdip 0.9 -> 0.85", dict(Vdip=0.85), None, {}),
            ("vdip_0.80", "Vdip 0.9 -> 0.80", dict(Vdip=0.80), None, {}),
            ("vdip_0.50", "Vdip 0.9 -> 0.50", dict(Vdip=0.50), None, {}),
            ("kqv_0", "Kqv 2 -> 0", dict(Kqv=0.0), None, {}),
            ("kqv_1", "Kqv 2 -> 1", dict(Kqv=1.0), None, {}),
            ("kqv_4", "Kqv 2 -> 4", dict(Kqv=4.0), None, {}),
        ] if group == "a" else [
            ("rrpwr_1.4", "Rrpwr 10 -> 1.4", dict(Rrpwr=1.4), None, {}),
            ("volim_1.3", "Volim 1.2 -> 1.3", dict(Volim=1.3), None, {}),
            ("vfrz_0.7", "Vfrz 0 -> 0.7", dict(Vfrz=0.7), None, {}),
            ("vfrz_0.9", "Vfrz 0 -> 0.9", dict(Vfrz=0.9), None, {}),
            ("plant_kp_2", "plant Kp 18 -> 2", dict(Kp=2.0), None, {}),
            ("vs_1.03", "inverter terminal schedule 1.00 -> 1.03", {}, dict(vs=1.03), {}),
            ("vs_1.05", "inverter terminal schedule 1.00 -> 1.05", {}, dict(vs=1.05), {}),
            ("tap_1.05", "main transformer tap 1.00 -> 1.05", {}, dict(tap=1.05), {}),
            ("cap_20", "20 MVAr collector capacitor in service", {}, dict(cap=20.0), {}),
        ]
        for name, change, cons, raw, kw in V:
            r = smib(name, change, cons, raw, **kw)
            r["flat20_max_mw"] = flat(cons) if cons or name == "base" else "unchanged (test system only)"
            rows.append(r)
            print(name, {k: v for k, v in r.items() if k.split("_", 1)[-1] in ("recovery_s", "v_poi_end", "p_end", "passes", "result", "max_mw")}, flush=True)
        keys = []
        for r in rows:
            keys += [k for k in r if k not in keys]
        with open(os.path.join(out, "sensitivity_%s.csv" % group), "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
    print("DONE", group)
