"""Reference AC power flow (full Newton-Raphson, polar form) for TP-01..TP-04.

An independent check on PSS/E: same pi-branch model and off-nominal tap on the
from side as MATPOWER, generator reactive limits enforced by PV->PQ switching,
the swing machine covering losses and any lost generation. Buses cut off from
the swing bus by an outage are dropped and reported as an island.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from model import BASE_MVA, Case


@dataclass
class Result:
    converged: bool
    iterations: int
    vm: dict[int, float]
    va: dict[int, float]            # degrees
    pg: dict[int, float]            # per generator index in case.gens
    qg: dict[int, float]
    flows: list[dict]               # per in-service branch
    losses_mw: float
    islanded: list[int]
    q_limited: list[int]            # gen indices held at a Q limit
    message: str = ""


def _islands(case: Case) -> set[int]:
    adj: dict[int, set[int]] = {b: set() for b in case.buses}
    for br in case.branches:
        if br.status:
            adj[br.f].add(br.t)
            adj[br.t].add(br.f)
    seen, stack = {case.swing}, [case.swing]
    while stack:
        for n in adj[stack.pop()]:
            if n not in seen:
                seen.add(n)
                stack.append(n)
    return set(case.buses) - seen


def _solve(case: Case, enforce_q: bool = True, tol: float = 1e-8,
          max_iter: int = 30, flat: bool = False) -> Result:
    dead = _islands(case)
    if len(dead) > len(case.buses) / 2:
        return Result(False, 0, {}, {}, {}, {}, [], 0.0, sorted(set(case.buses) - dead),
                      [], "swing bus islanded")
    buses = [n for n in sorted(case.buses) if n not in dead]
    idx = {n: i for i, n in enumerate(buses)}
    nb = len(buses)
    brs = [b for b in case.branches if b.status and b.f in idx and b.t in idx]
    gens = [(k, g) for k, g in enumerate(case.gens) if g.status and g.bus in idx]

    Y = np.zeros((nb, nb), complex)
    for br in brs:
        ys = 1 / complex(br.r, br.x)
        t = br.tap
        f, to = idx[br.f], idx[br.t]
        Y[f, f] += (ys + 0.5j * br.b) / t**2
        Y[to, to] += ys + 0.5j * br.b
        Y[f, to] -= ys / t
        Y[to, f] -= ys / t
    for n in buses:
        b = case.buses[n]
        Y[idx[n], idx[n]] += complex(b.gs, b.bs) / BASE_MVA

    btype = np.array([case.buses[n].type for n in buses])
    gen_bus = {g.bus for _, g in gens}
    for i, n in enumerate(buses):
        if btype[i] == 2 and n not in gen_bus:
            btype[i] = 1
    V = np.array([1.0 if flat else case.buses[n].vm for n in buses])
    th = np.array([0.0 if flat else np.radians(case.buses[n].va) for n in buses])
    for _, g in gens:
        if btype[idx[g.bus]] in (2, 3):
            V[idx[g.bus]] = g.vg
    Pd = np.array([case.buses[n].pd for n in buses]) / BASE_MVA
    Qd = np.array([case.buses[n].qd for n in buses]) / BASE_MVA

    fixed_q: dict[int, float] = {}   # gen index -> Q (MVAr) when held at a limit
    total_it = 0
    for _outer in range(20):
        Pg = np.zeros(nb)
        Qfix = np.zeros(nb)
        for k, g in gens:
            Pg[idx[g.bus]] += g.pg / BASE_MVA
            if k in fixed_q:
                Qfix[idx[g.bus]] += fixed_q[k] / BASE_MVA
        Psp = Pg - Pd
        Qsp = Qfix - Qd
        pv = np.where(btype == 2)[0]
        pq = np.where(btype == 1)[0]
        ref = np.where(btype == 3)[0]
        nref = np.r_[pv, pq]
        converged = False
        for it in range(max_iter):
            Vc = V * np.exp(1j * th)
            S = Vc * np.conj(Y @ Vc)
            mis = np.r_[S.real[nref] - Psp[nref], S.imag[pq] - Qsp[pq]]
            if np.max(np.abs(mis)) < tol:
                converged = True
                break
            Ibus = Y @ Vc
            dS_dVa = 1j * np.diag(Vc) @ np.conj(np.diag(Ibus) - Y @ np.diag(Vc))
            dS_dVm = np.diag(Vc) @ np.conj(Y @ np.diag(Vc / V)) + np.diag(Vc / V) @ np.conj(np.diag(Ibus))
            J = np.block([
                [dS_dVa.real[np.ix_(nref, nref)], dS_dVm.real[np.ix_(nref, pq)]],
                [dS_dVa.imag[np.ix_(pq, nref)], dS_dVm.imag[np.ix_(pq, pq)]],
            ])
            dx = np.linalg.solve(J, -mis)
            th[nref] += dx[:len(nref)]
            V[pq] += dx[len(nref):]
        total_it += it
        if not converged:
            break
        Vc = V * np.exp(1j * th)
        S = Vc * np.conj(Y @ Vc)
        # reactive output of each machine at PV / swing buses
        qbus = (S.imag + Qd) * BASE_MVA
        qg = {}
        for i in np.r_[pv, ref]:
            ks = [k for k, g in gens if idx[g.bus] == i]
            free = [k for k in ks if k not in fixed_q]
            rem = qbus[i] - sum(fixed_q.get(k, 0) for k in ks)
            span = sum(case.gens[k].qmax - case.gens[k].qmin for k in free) or 1.0
            for k in free:  # share in proportion to Q range, as PSS/E does
                g = case.gens[k]
                qg[k] = rem * (g.qmax - g.qmin) / span if len(free) > 1 else rem
        if not enforce_q:
            break
        viol = False
        for i in pv:
            for k, g in gens:
                if idx[g.bus] != i or k in fixed_q:
                    continue
                if qg[k] > g.qmax + 1e-4:
                    fixed_q[k] = g.qmax
                    viol = True
                elif qg[k] < g.qmin - 1e-4:
                    fixed_q[k] = g.qmin
                    viol = True
            if viol and all(k in fixed_q for k, g in gens if idx[g.bus] == i):
                btype[i] = 1
        if not viol:
            break

    Vc = V * np.exp(1j * th)
    S = Vc * np.conj(Y @ Vc)
    qbus = (S.imag + Qd) * BASE_MVA
    pbus = (S.real + Pd) * BASE_MVA
    pg, qgen = {}, {}
    for k, g in gens:
        i = idx[g.bus]
        pg[k] = pbus[i] if btype[i] == 3 else g.pg
        qgen[k] = fixed_q.get(k, qg.get(k, qbus[i]) if converged else np.nan)
    flows = []
    loss = 0.0
    for br in brs:
        f, to = idx[br.f], idx[br.t]
        ys = 1 / complex(br.r, br.x)
        t = br.tap
        If = ((ys + 0.5j * br.b) / t**2) * Vc[f] - ys / t * Vc[to]
        It = (ys + 0.5j * br.b) * Vc[to] - ys / t * Vc[f]
        Sf = Vc[f] * np.conj(If) * BASE_MVA
        St = Vc[to] * np.conj(It) * BASE_MVA
        loss += (Sf + St).real
        mva = max(abs(Sf), abs(St))
        flows.append(dict(label=br.label, f=br.f, t=br.t, ckt=br.ckt, xfmr=br.is_xfmr,
                          pf=Sf.real, qf=Sf.imag, pt=St.real, qt=St.imag,
                          mva=mva, rate_a=br.rate_a, pct=100 * mva / br.rate_a))
    return Result(converged, total_it,
                  {n: V[idx[n]] for n in buses},
                  {n: np.degrees(th[idx[n]] - th[idx[case.swing]]) for n in buses},
                  pg, qgen, flows, loss, sorted(dead), sorted(fixed_q))


def solved_case(case: Case, res: Result) -> Case:
    """Copy of case with the solution written back as the starting point."""
    c = case.copy()
    for n, v in res.vm.items():
        c.buses[n].vm = v
        c.buses[n].va = res.va[n]
    return c


def solve(case: Case, enforce_q: bool = True, **kw) -> Result:
    """Power flow with the plant's voltage control.

    Machines with vreg_bus set (the plant inverters) regulate that remote bus to
    vsched by sharing Q in proportion to capability, as PSS/E does with a remote
    regulated bus. Solved here by an outer secant loop on the shared Q fraction,
    clamped to the inverters' limits.
    """
    regs = [g for g in case.gens if g.status and getattr(g, "vreg_bus", 0)]
    if not regs:
        return _solve(case, enforce_q, **kw)
    target_bus, vs = regs[0].vreg_bus, regs[0].vsched
    caps = {id(g): (g.qmax, g.qmin) for g in regs}

    def run(frac):
        c = case.copy()
        for g in c.gens:
            if g.status and getattr(g, "vreg_bus", 0):
                q = frac * (g.qmax if frac >= 0 else -g.qmin)
                g.qmax = g.qmin = q
        r = _solve(c, enforce_q, **kw)
        return r, (r.vm.get(target_bus, np.nan) - vs) if r.converged else np.nan

    f0, f1 = 0.0, 0.2
    r0, e0 = run(f0)
    r1, e1 = run(f1)
    for _ in range(30):
        if not r1.converged or np.isnan(e1) or abs(e1) < 1e-6 or e1 == e0:
            break
        f2 = float(np.clip(f1 - e1 * (f1 - f0) / (e1 - e0), -1.0, 1.0))
        f0, e0 = f1, e1
        f1 = f2
        r1, e1 = run(f1)
        if abs(f1) == 1.0 and abs(e1) > 1e-6:
            break
    r1.message = r1.message or ""
    r1.plant_q_frac = f1
    return r1
