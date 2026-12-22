"""Write the study cases as PSS/E version 33 RAW files (data/psse/*.raw).

PSS/E 34-36 read these with psspy.readrawversion(0, '33', path). Version 33 is
used because it is the format MATPOWER's save2psse writes and every PSS/E since
33 can read it, so the same file also opens in an older Xplore copy.

Portfolio study of a public test system and a fictional plant.
Not a study of any real project.
"""
from __future__ import annotations

import sys
from pathlib import Path

from model import BASE_MVA, COL_CAP_MVAR, PSU_TAP_DESIGN, Case, load_case39, plant_case, test_system
from powerflow import solve, solved_case
from write_dyr import MACH

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "psse"
NOTE = "Portfolio study of a public test system and a fictional plant."
AREAS = {1: "AREA1", 2: "AREA2", 3: "AREA3"}


def _q(s: str, n: int = 12) -> str:
    return "'" + s[:n].ljust(n) + "'"


def raw_text(case: Case, title2: str) -> str:
    L = [f"0, {BASE_MVA:.2f}, 33, 0, 1, 60.00     / PSS/E-33 RAW, {case.title[:60]}",
         NOTE, title2[:60]]
    # buses
    for n in sorted(case.buses):
        b = case.buses[n]
        ide = b.type if any(g.bus == n and g.status for g in case.gens) or b.type == 1 else 1
        if b.type == 3:
            ide = 3
        L.append(f"{n:6d},{_q(b.name)},{b.kv:9.4f},{ide},{b.area:4d},   1,   1,"
                 f"{b.vm:.5f},{b.va:10.4f},{b.vmax:.4f},{b.vmin:.4f},{b.vmax:.4f},{b.vmin:.4f}")
    L.append("0 / END OF BUS DATA, BEGIN LOAD DATA")
    for n in sorted(case.buses):
        b = case.buses[n]
        if b.pd or b.qd:
            L.append(f"{n:6d},'1 ',1,{b.area:4d},   1,{b.pd:10.3f},{b.qd:10.3f},"
                     f"0.000,0.000,0.000,0.000,   1,1,0")
    L.append("0 / END OF LOAD DATA, BEGIN FIXED SHUNT DATA")
    for n in sorted(case.buses):
        b = case.buses[n]
        if b.gs or b.bs:
            L.append(f"{n:6d},'1 ',1,{b.gs:.3f},{b.bs:.3f}")
    L.append("0 / END OF FIXED SHUNT DATA, BEGIN GENERATOR DATA")
    regs = [g for g in case.gens if g.vreg_bus]
    qtot = sum(g.qmax for g in regs) or 1.0
    for g in case.gens:
        if g.kind == "sync":
            # GENCLS reads X'd from the machine source impedance
            zx = MACH.get(g.bus, (0, 1e-4))[1]
            ireg, vs, rmpct, wmod = 0, g.vg, 100.0, 0
        else:
            # Inverter-based: ZSORCE reactance set large (current source).
            zx = 9999.0
            ireg = g.vreg_bus
            vs = g.vsched if g.vreg_bus else g.vg
            rmpct = round(100.0 * g.qmax / qtot, 1) if g.vreg_bus else 100.0
            # renewable machine, limits from QT and QB; with 0 PSS/E will not attach
            # REGCA1, REECA1, REECC1 or REPCA1
            wmod = 1
        L.append(f"{g.bus:6d},'1 ',{g.pg:9.3f},{g.qg:9.3f},{g.qmax:9.3f},{g.qmin:9.3f},"
                 f"{vs:.5f},{ireg:6d},{g.mbase:8.2f},0.00000,{zx:.5f},0.00000,0.00000,1.00000,"
                 f"{g.status},{rmpct:6.1f},{g.pmax:9.3f},{g.pmin:9.3f},   1,1.0000,"
                 f"   0,1.0000,   0,1.0000,   0,1.0000,{wmod},1.0000")
    L.append("0 / END OF GENERATOR DATA, BEGIN BRANCH DATA")
    for br in case.branches:
        if br.is_xfmr:
            continue
        L.append(f"{br.f:6d},{br.t:6d},'{br.ckt:<2s}',{br.r:.5f},{br.x:.5f},{br.b:.5f},"
                 f"{br.rate_a:7.1f},{br.rate_a:7.1f},{br.rate_a:7.1f},0.00000,0.00000,0.00000,"
                 f"0.00000,{br.status},1,0.00,   1,1.0000")
    L.append("0 / END OF BRANCH DATA, BEGIN TRANSFORMER DATA")
    for br in case.branches:
        if not br.is_xfmr:
            continue
        name = (br.name or f"T{br.f}-{br.t}")[:12]
        L.append(f"{br.f:6d},{br.t:6d},     0,'{br.ckt:<2s}',1,1,1,0.00000,0.00000,2,"
                 f"{_q(name)},{br.status},   1,1.0000")
        L.append(f"{br.r:.5f},{br.x:.5f},{BASE_MVA:.2f}")
        # winding 1: fixed tap (no-load taps are changed by hand), limits for the PSU
        rma, rmi, ntp = (1.05, 0.95, 5) if br.name == "PSU T1" else (1.1, 0.9, 33)
        L.append(f"{br.tap:.5f},0.000,0.000,{br.rate_a:7.1f},{br.rate_a:7.1f},{br.rate_a:7.1f},"
                 f"0,     0,{rma:.5f},{rmi:.5f},1.10000,0.90000,{ntp},0,0.00000,0.00000,0.00000")
        L.append("1.00000,0.000")
    L.append("0 / END OF TRANSFORMER DATA, BEGIN AREA DATA")
    swing_of = {1: 31, 2: 30, 3: 33}
    for a, nm in AREAS.items():
        L.append(f"{a:4d},{swing_of[a]:6d},0.000,10.000,{_q(nm)}")
    for block in ["AREA", "TWO-TERMINAL DC", "VSC DC LINE", "IMPEDANCE CORRECTION",
                  "MULTI-TERMINAL DC", "MULTI-SECTION LINE", "ZONE", "INTER-AREA TRANSFER",
                  "OWNER", "FACTS DEVICE", "SWITCHED SHUNT", "GNE DEVICE"]:
        nxt = {"AREA": "TWO-TERMINAL DC", "TWO-TERMINAL DC": "VSC DC LINE",
               "VSC DC LINE": "IMPEDANCE CORRECTION",
               "IMPEDANCE CORRECTION": "MULTI-TERMINAL DC",
               "MULTI-TERMINAL DC": "MULTI-SECTION LINE", "MULTI-SECTION LINE": "ZONE",
               "ZONE": "INTER-AREA TRANSFER", "INTER-AREA TRANSFER": "OWNER",
               "OWNER": "FACTS DEVICE", "FACTS DEVICE": "SWITCHED SHUNT",
               "SWITCHED SHUNT": "GNE DEVICE", "GNE DEVICE": "INDUCTION MACHINE"}[block]
        if block == "ZONE":
            L.append("   1,'ZONE1       '")
        if block == "OWNER":
            L.append("   1,'OWNER1      '")
        L.append(f"0 / END OF {block} DATA, BEGIN {nxt} DATA")
    L.append("0 / END OF INDUCTION MACHINE DATA")
    L.append("Q")
    return "\r\n".join(L) + "\r\n"


CASES = {
    # file stem: (builder, description)
    "case39_pre": (load_case39, "39-bus case before the plant"),
    "case39_plant": (lambda: plant_case("proportional"),
                     "plant at 200 MW, other machines scaled down in proportion"),
    "case39_plant_bus39": (lambda: plant_case("bus39"),
                           "plant at 200 MW, reduction taken at bus 39"),
    "smib_scr3": (lambda: test_system(3.0), "plant on a test system, SCR 3"),
    "smib_scr10": (lambda: test_system(10.0), "plant on a test system, SCR 10"),
    # the same with the selected plant design (TP-03): tap 1.05 and the collector capacitor in service
    "smib_scr3_design": (lambda: test_system(3.0, psu_tap=PSU_TAP_DESIGN, col_cap_mvar=COL_CAP_MVAR),
                         "plant on a test system, SCR 3, selected design"),
    "smib_scr10_design": (lambda: test_system(10.0, psu_tap=PSU_TAP_DESIGN, col_cap_mvar=COL_CAP_MVAR),
                          "plant on a test system, SCR 10, selected design"),
}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for stem, (build, desc) in CASES.items():
        c = build()
        res = solve(c)
        c = solved_case(c, res)   # reference solution as the starting voltages
        (OUT / f"{stem}.raw").write_text(raw_text(c, desc), newline="")
        print(f"{stem}.raw  {len(c.buses)} buses  converged={res.converged}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
