import sys, os, csv
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "scr3.py")).read().split('if __name__ == "__main__":')[0]
exec(src)
AUX.update(emax=9, emin=10)
if group == "kpfault":
    rows = []
    for kp in (18, 12, 9, 7, 6, 5, 4, 3, 2, 1):
        r = smib("kp_%d" % kp, "plant Kp -> %d" % kp, dict(Kp=float(kp))); r["flat20_max_mw"] = flat(dict(Kp=float(kp))); rows.append(r)
    for n, c in (("ki_1", dict(Ki=1.0)), ("ki_0", dict(Ki=0.0)), ("kc_0.05", dict(Kc=0.05)), ("dbd_0.10", dict(dbd1=-0.1, dbd2=0.1))):
        r = smib(n, str(c), c); r["flat20_max_mw"] = flat(c); rows.append(r)
    for r in rows: print({k: v for k, v in r.items() if any(s in k for s in ("case", "recov", "v_poi_end", "p_end", "swing", "max_mw"))}, flush=True)
    name = "sensitivity_c.csv"
with open(os.path.join(out, name), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print("DONE", group)
