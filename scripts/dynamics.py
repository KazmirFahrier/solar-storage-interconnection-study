"""Reference transient-stability check (TP-05, TP-06): classical machines.

A small, independent time-domain simulation to set expectations for the PSS/E
dynamics runs. It is deliberately simple and is not a substitute for them:

* synchronous machines: classical model (GENCLS): constant EMF behind X'd,
  swing equation with H from data/source/case39_machines.csv, no damping;
* loads: constant impedance at their solved power-flow voltage;
* plant: one current source per inverter group, a much-simplified stand-in for
  REGCA1/REECA1/REPCA1. Active current is P0/V up to the current limit; below
  0.9 pu terminal voltage the active current falls in proportion to voltage
  (low-voltage power logic) and reactive current of 2 x (0.9 - V) pu is added
  (the REECA1 Kqv = 2 default), all inside a 1.1 pu current limit with
  reactive priority; above 0.9 pu P is restored at 10 pu/s.
* network: algebraic, solved each step; integration by modified Euler.

Writes results/reference/stability_*.csv and plots to results/reference/plots.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

from model import BASE_MVA, POI, Case, load_case39, plant_case, test_system
from powerflow import solve

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "reference"
F0 = 60.0
W0 = 2 * np.pi * F0
DT = 1 / 240           # quarter cycle
NORMAL_CLEARING_CYC = 5.0   # 345 kV normal clearing assumed in TP-00

MACH = {}
with open(ROOT / "data" / "source" / "case39_machines.csv") as fh:
    for r in csv.DictReader(fh):
        MACH[int(r["bus"])] = (float(r["H_s_on_100MVA"]), float(r["Xd_prime_pu_on_100MVA"]))


class Sim:
    def __init__(self, case: Case, h_inf: float = 1e4, xd_inf: float = 1e-4):
        self.case = case
        res = solve(case)
        assert res.converged, "power flow did not converge"
        self.res = res
        buses = sorted(res.vm)
        self.buses = buses
        self.idx = {n: i for i, n in enumerate(buses)}
        nb = len(buses)
        V = np.array([res.vm[n] * np.exp(1j * np.radians(res.va[n])) for n in buses])
        self.V0 = V
        Y = np.zeros((nb, nb), complex)
        self.brs = []
        for br in case.branches:
            if not br.status or br.f not in self.idx or br.t not in self.idx:
                continue
            self.brs.append(br)
        self.Ynet = self._ybus(self.brs)
        # loads as constant admittance
        Yl = np.zeros(nb, complex)
        for n in buses:
            b = case.buses[n]
            Yl[self.idx[n]] = complex(b.pd, -b.qd) / BASE_MVA / abs(V[self.idx[n]]) ** 2
            Yl[self.idx[n]] += complex(b.gs, b.bs) / BASE_MVA
        self.Yload = Yl
        # machines
        self.sync, self.ibr = [], []
        for k, g in enumerate(case.gens):
            if not g.status or g.bus not in self.idx:
                continue
            i = self.idx[g.bus]
            S = complex(res.pg[k], res.qg[k]) / BASE_MVA
            I = np.conj(S / V[i])
            if g.kind == "sync":
                H, xd = MACH.get(g.bus, (h_inf, xd_inf))
                E = V[i] + 1j * xd * I
                self.sync.append(dict(bus=g.bus, i=i, H=H, xd=xd, E=abs(E), d=np.angle(E),
                                      w=0.0, pm=S.real, k=k))
            else:
                imax = 1.1 * g.mbase / BASE_MVA
                self.ibr.append(dict(bus=g.bus, i=i, p0=S.real, q0=S.imag, imax=imax,
                                     pfrac=1.0, k=k, name=g.name))
        self.Ygen = np.zeros(nb, complex)
        for m in self.sync:
            self.Ygen[m["i"]] += 1 / (1j * m["xd"])
        self.fault = None

    def _ybus(self, brs):
        nb = len(self.buses)
        Y = np.zeros((nb, nb), complex)
        for br in brs:
            ys = 1 / complex(br.r, br.x)
            t = br.tap
            f, to = self.idx[br.f], self.idx[br.t]
            Y[f, f] += (ys + 0.5j * br.b) / t ** 2
            Y[to, to] += ys + 0.5j * br.b
            Y[f, to] -= ys / t
            Y[to, f] -= ys / t
        return Y

    def set_network(self, brs, fault_bus=None):
        Y = self._ybus(brs) + np.diag(self.Yload + self.Ygen)
        if fault_bus is not None:
            Y[self.idx[fault_bus], self.idx[fault_bus]] += 1e7
        self.Yfull = Y
        self.Yinv = np.linalg.inv(Y)

    def network(self, state):
        d = state[: len(self.sync)]
        Inj = np.zeros(len(self.buses), complex)
        for m, dd in zip(self.sync, d):
            Inj[m["i"]] += m["E"] * np.exp(1j * dd) / (1j * m["xd"])
        V = self.Yinv @ Inj
        if self.ibr:
            for _ in range(6):
                Ii = np.zeros(len(self.buses), complex)
                for p in self.ibr:
                    Ii[p["i"]] += self._ibr_current(p, V[p["i"]])
                V = self.Yinv @ (Inj + Ii)
        return V

    def _ibr_current(self, p, v):
        vm = max(abs(v), 1e-3)
        ang = np.angle(v)
        ip = p["pfrac"] * p["p0"] / vm
        iq = p["q0"] / vm                      # + = injecting MVAr
        if vm < 0.9:
            ip = ip * vm / 0.9
            iq = iq + 2.0 * (0.9 - vm) * p["imax"] / 1.1
        iq = float(np.clip(iq, -p["imax"], p["imax"]))
        ip = float(np.clip(ip, 0 if p["p0"] >= 0 else -p["imax"],
                           (p["imax"] ** 2 - iq ** 2) ** 0.5))
        return (ip - 1j * iq) * np.exp(1j * ang)

    def deriv(self, state, V):
        n = len(self.sync)
        d, w = state[:n], state[n:]
        dd = W0 * w
        dw = np.zeros(n)
        for j, m in enumerate(self.sync):
            E = m["E"] * np.exp(1j * d[j])
            I = (E - V[m["i"]]) / (1j * m["xd"])
            pe = (E * np.conj(I)).real
            dw[j] = (m["pm"] - pe) / (2 * m["H"])
        return np.r_[dd, dw]

    def run(self, t_end, events):
        """events: list of (time, brs_in_service, fault_bus or None)."""
        n = len(self.sync)
        state = np.r_[[m["d"] for m in self.sync], np.zeros(n)]
        ev = sorted(events, key=lambda e: e[0])
        self.set_network(self.brs)
        t, k = 0.0, 0
        out = []
        while t <= t_end + 1e-9:
            while k < len(ev) and ev[k][0] <= t + 1e-9:
                self.set_network(ev[k][1], ev[k][2])
                k += 1
            V = self.network(state)
            # plant P recovery after voltage returns
            for p in self.ibr:
                vm = abs(V[p["i"]])
                if vm < 0.9:
                    p["pfrac"] = min(p["pfrac"], max(vm / 0.9, 0.0))
                else:
                    p["pfrac"] = min(1.0, p["pfrac"] + 10.0 * DT)
            out.append(self._record(t, state, V))
            f1 = self.deriv(state, V)
            pred = state + DT * f1
            V2 = self.network(pred)
            f2 = self.deriv(pred, V2)
            state = state + DT * 0.5 * (f1 + f2)
            t += DT
        return out

    def _record(self, t, state, V):
        n = len(self.sync)
        d = state[:n]
        Hs = np.array([m["H"] for m in self.sync])
        coi = (Hs * d).sum() / Hs.sum()
        row = {"t": round(t, 5)}
        for j, m in enumerate(self.sync):
            row[f"ang_{m['bus']}"] = np.degrees(d[j] - coi)
            E = m["E"] * np.exp(1j * d[j])
            I = (E - V[m["i"]]) / (1j * m["xd"])
            row[f"pe_{m['bus']}"] = (E * np.conj(I)).real * BASE_MVA
        for n_ in (POI, 25, 27, 888001, 888004, 888006):
            if n_ in self.idx:
                row[f"v_{n_}"] = abs(V[self.idx[n_]])
        for p in self.ibr:
            I = self._ibr_current(p, V[p["i"]])
            S = V[p["i"]] * np.conj(I) * BASE_MVA
            row[f"p_{p['name']}"] = S.real
            row[f"q_{p['name']}"] = S.imag
        return row


def stable(rows, sync_buses, limit=180.0):
    spread = max(max(r[f"ang_{b}"] for b in sync_buses) - min(r[f"ang_{b}"] for b in sync_buses)
                 for r in rows)
    return spread < limit, spread


def fault_run(case: Case, fault_bus: int, trip: str, t_clear_cyc: float, t_end=5.0):
    sim = Sim(case)
    pre = sim.brs
    post = [b for b in pre if b.label != trip]
    t0 = 0.1
    rows = sim.run(t_end, [(t0, pre, fault_bus), (t0 + t_clear_cyc / F0, post, None)])
    ok, spread = stable(rows, [m["bus"] for m in sim.sync])
    return ok, spread, rows


def cct(case: Case, fault_bus: int, trip: str, lo=1.0, hi=40.0):
    """Critical clearing time in cycles, by bisection to 0.25 cycle."""
    if not fault_run(case, fault_bus, trip, lo, 3.0)[0]:
        return lo
    if fault_run(case, fault_bus, trip, hi, 3.0)[0]:
        return hi
    while hi - lo > 0.25:
        mid = (lo + hi) / 2
        if fault_run(case, fault_bus, trip, mid, 3.0)[0]:
            lo = mid
        else:
            hi = mid
    return lo


FAULTS = [  # (fault bus, line opened to clear it): faults near the POI
    (26, "L 26-27"), (26, "L 26-28"), (26, "L 26-29"), (26, "L 25-26"),
    (27, "L 26-27"), (25, "L 25-26"), (28, "L 26-28"), (29, "L 26-29"),
    (25, "L 2-25"), (2, "L 2-25"),
]


def write(name, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / name, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def angle_spread(row):
    ang = [v for k, v in row.items() if k.startswith("ang_")]
    return max(ang) - min(ang)


def fault_row(tag, case, fault_bus, trip):
    """Result row and trace for one fault with normal clearing, with its critical clearing time."""
    ok, spread, rows = fault_run(case, fault_bus, trip, NORMAL_CLEARING_CYC)
    return dict(case=tag, fault_bus=fault_bus, cleared_by=trip, clearing_cyc=NORMAL_CLEARING_CYC, stable=ok,
                max_angle_spread_deg=round(spread, 1), cct_cyc=cct(case, fault_bus, trip),
                min_v_poi_after_1s=round(min(r[f"v_{POI}"] for r in rows if r["t"] > 1.0), 4)), rows


def main():
    pre = load_case39()
    post = plant_case("proportional")
    # flat runs (20 s, no disturbance): every machine's output within 0.1 MW
    flat = []
    for tag, c in (("pre-plant", pre), ("plant", post)):
        sim = Sim(c)
        rows = sim.run(20.0, [])
        drift = max(abs(rows[-1][k] - rows[0][k]) for k in rows[0] if k.startswith("pe_")
                    or k.startswith("p_"))
        flat.append(dict(case=tag, max_drift_mw=round(drift, 4), passes=drift < 0.1))
    write("stability_flat.csv", flat)
    # faults with normal clearing, and critical clearing times
    res = []
    for fb, trip in FAULTS:
        for tag, c in (("pre-plant", pre), ("plant", post)):
            row, rows = fault_row(tag, c, fb, trip)
            res.append(row)
            if (fb, trip) == (26, "L 26-27"):
                write(f"stability_trace_{tag.replace(' ', '_')}_f26.csv",
                      [{k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()}
                       for r in rows])
    write("stability_faults.csv", res)
    # dispatch check: is a change near the POI due to the plant, or to the machines turned down for it?
    # First without the plant but with machine 38 at its proportional-dispatch output, then with the
    # plant and the whole reduction at bus 39 (machine 38 stays at its original output).
    less38 = pre.copy()
    next(g for g in less38.gens if g.bus == 38).pg = next(g for g in post.gens if g.bus == 38).pg
    disp = []
    for fb, trip in FAULTS:
        for tag, c in (("no plant, machine 38 turned down", less38), ("plant, bus 39", plant_case("bus39"))):
            row, rows = fault_row(tag, c, fb, trip)
            row["t_180deg_s"] = next((r["t"] for r in rows if angle_spread(r) >= 180.0), "")
            disp.append(row)
    write("stability_dispatch.csv", disp)
    # TP-05 style test on the test system: 9-cycle fault at the POI, SCR 3 and 10
    usab = []
    for scr in (3.0, 10.0):
        c = test_system(scr)
        sim = Sim(c)
        # a fault on the POI with nothing tripped (the Thevenin source stays)
        rows = sim.run(10.0, [(1.0, sim.brs, POI), (1.0 + 9 / F0, sim.brs, None)])
        # recovery counts only if the voltage then stays at or above 0.9 pu (same rule as the PSS/E test)
        after = [r for r in rows if r["t"] > 1.0 + 9 / F0]
        low = [i for i, r in enumerate(after) if r[f"v_{POI}"] < 0.9]
        first = low[-1] + 1 if low else 0
        rec = after[first]["t"] - 1.0 - 9 / F0 if first < len(after) else None
        p_end = sum(r for k, r in rows[-1].items() if k.startswith("p_"))
        p0 = sum(r for k, r in rows[0].items() if k.startswith("p_"))
        usab.append(dict(scr=scr, fault_cyc=9, v_poi_back_to_0p9_s=round(rec, 3) if rec else "",
                         p_before_mw=round(p0, 1), p_after_10s_mw=round(p_end, 1),
                         passes=rec is not None and rec <= 5.0))
        write(f"usability_trace_scr{int(scr)}.csv",
              [{k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()}
               for r in rows])
    write("usability_tests.csv", usab)
    for r in flat + res + disp + usab:
        print(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
