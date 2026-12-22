import sys, os, csv
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "scr3.py")).read().split('if __name__ == "__main__":')[0]
exec(src)
def nudge(scr, kp, mvar, delt=None):
    d.setup("smib_scr%d" % scr, "smib.dyr"); n = 1
    if delt:
        i, g = d.rs._i, d.rs._f; p.dynamics_solution_param_2([99] + [i] * 7, [g, g, delt] + [g] * 5); n = 2
    set_con("Kp", float(kp)); f = os.path.join(work, "n.out"); d.check("strt", p.strt_2([0, 0], f))
    d.check("run", p.run(0, 1.0, 9999, n, 0)); d.check("f", p.dist_bus_fault(26, 1, 0.0, [0.0, -float(mvar)]))
    d.check("run", p.run(0, 1.1, 9999, n, 0)); d.check("c", p.dist_clear_fault(1)); d.check("run", p.run(0, 20.0, 9999, n, 0))
    _, ids, x = d.dyntools.CHNF(f).get_data(); x = {str(ids[k]).strip() if k != "time" else "t": x[k] for k in x}
    v, t = x["V26"], x["t"]
    pp = lambda a, b: max(q for s, q in zip(t, v) if a < s < b) - min(q for s, q in zip(t, v) if a < s < b)
    P = [100 * (a + b) for a, b in zip(x["POWR 888004"], x["POWR 888006"])]
    back = abs(v[-1] - v[0]) < 0.002 and abs(P[-1] - P[0]) < 2.0 and pp(18, 20) < 0.001
    verdict = "returns" if back else ("keeps oscillating" if pp(18, 20) >= 0.001 else "locks at a wrong operating point")
    return dict(scr=scr, Kp=kp, reactor_mvar=mvar, step="1/%d" % round(1 / (delt or 1 / 240.)), v_start=round(v[0], 4), v_end=round(v[-1], 4),
                p_start=round(P[0], 1), p_end=round(P[-1], 1), swing_1p2_1p6=round(pp(1.2, 1.6), 5), swing_2_2p4=round(pp(2.0, 2.4), 5), swing_18_20=round(pp(18, 20), 5), verdict=verdict)
rows = []
if group == "nudge":
    for scr in (3, 10):
        for kp in (18, 12, 9, 8, 7.5, 7, 6, 5, 4, 3, 2): rows.append(nudge(scr, kp, 1.0))
    for kp in (18, 9, 8, 7, 5, 3): rows.append(nudge(3, kp, 20.0))
    for kp in (18, 8, 7, 3): rows.append(nudge(3, kp, 1.0, 1 / 480.))
    name = "kp_small_disturbance.csv"
else:
    for kp in (18, 3):
        r = dict(run="smib fault", Kp=kp)
        for scr in (3, 10):
            _, x = run("k%d_%d" % (kp, scr), "smib_scr%d" % scr, "smib.dyr", dict(Kp=float(kp)), save=(kp == 3))
        for fb, (a, b) in d.FAULTS:
            d.setup("case39_plant", "case39_plant.dyr"); set_con("Kp", float(kp))
            f = os.path.join(work, "f.out"); d.check("strt", p.strt_2([0, 0], f))
            d.check("run", p.run(0, .1, 9999, 4, 0)); p.dist_bus_fault(fb, 1, 0., [0., -2e11]); d.check("run", p.run(0, .1 + 5 / 60., 9999, 4, 0))
            p.dist_clear_fault(1); p.dist_branch_trip(a, b, "1"); d.check("run", p.run(0, 5., 9999, 4, 0))
            _, ids, x = d.dyntools.CHNF(f).get_data(); sp = d.angle_spread(ids, x); y = {str(ids[k]).strip() if k != "time" else "t": x[k] for k in x}
            rows.append(dict(Kp=kp, fault_bus=fb, opened="%d-%d" % (a, b), spread_deg=round(sp, 1), stable=sp < 180, v_poi_5s=round(y["V26"][-1], 4),
                             p_plant_5s=round(100 * (y["POWR 888004"][-1] + y["POWR 888006"][-1]), 1), v_poi_max=round(max(y["V26"]), 4)))
    name = "kp_39bus_faults.csv"
for r in rows: print(list(r.values()), flush=True)
with open(os.path.join(out, name), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print("DONE")
