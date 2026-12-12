"""Single source of the study model (TP-00).

Reads MATPOWER case39 (data/source/case39.m) and adds the fictional
200 MW solar-plus-storage plant at bus 26. Every assumed number for the
plant is defined here, once, with its basis in a comment; the data book,
the RAW/DYR writers and the reference solver all import from this file.

Portfolio study of a public test system and a fictional plant.
Not a study of any real project.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASE39 = ROOT / "data" / "source" / "case39.m"
BASE_MVA = 100.0

# ---------------------------------------------------------------- criteria
NORMAL_RATING = 1.00      # rate A before a contingency (TP-00 assumption)
EMERGENCY_RATING = 1.20   # 120% of rate A after a contingency (LTE, assumed)
VMIN, VMAX = 0.94, 1.06   # from the source file's Vmin/Vmax
PLANT_MW_AT_POI = 200.0

GEN_NAMES = {30: "hydro", 31: "nuke01", 32: "nuke02", 33: "fossil02",
             34: "fossil01", 35: "nuke03", 36: "fossil04", 37: "nuke04",
             38: "nuke05", 39: "interconnection"}


@dataclass
class Bus:
    num: int
    name: str
    kv: float
    type: int          # 1 PQ, 2 PV, 3 swing (MATPOWER codes)
    pd: float = 0.0
    qd: float = 0.0
    gs: float = 0.0
    bs: float = 0.0     # shunt MVAr at 1 pu (+ = capacitive)
    area: int = 1
    vm: float = 1.0
    va: float = 0.0
    vmax: float = VMAX
    vmin: float = VMIN
    source: str = "MATPOWER case39"


@dataclass
class Branch:
    f: int
    t: int
    r: float
    x: float
    b: float
    rate_a: float
    ratio: float = 0.0   # 0 = line; else off-nominal tap on the from side
    ckt: str = "1"
    status: int = 1
    name: str = ""
    source: str = "MATPOWER case39"

    @property
    def is_xfmr(self) -> bool:
        return self.ratio != 0.0

    @property
    def tap(self) -> float:
        return self.ratio if self.ratio else 1.0

    @property
    def label(self) -> str:
        kind = "T" if self.is_xfmr else "L"
        return self.name or f"{kind} {self.f}-{self.t}"


@dataclass
class Gen:
    bus: int
    pg: float
    qg: float
    qmax: float
    qmin: float
    vg: float
    mbase: float
    pmax: float
    pmin: float = 0.0
    status: int = 1
    name: str = ""
    kind: str = "sync"      # sync | solar | storage
    source: str = "MATPOWER case39"
    vreg_bus: int = 0       # remote regulated bus (plant voltage control)
    vsched: float = 1.0


@dataclass
class Case:
    buses: dict[int, Bus]
    branches: list[Branch]
    gens: list[Gen]
    title: str = ""
    notes: list[str] = field(default_factory=list)

    def copy(self) -> "Case":
        return Case({k: replace(v) for k, v in self.buses.items()},
                    [replace(b) for b in self.branches],
                    [replace(g) for g in self.gens], self.title, list(self.notes))

    @property
    def swing(self) -> int:
        return next(b.num for b in self.buses.values() if b.type == 3)

    def load_mw(self) -> float:
        return sum(b.pd for b in self.buses.values())


def _matrix(text: str, name: str) -> list[list[float]]:
    m = re.search(rf"mpc\.{name}\s*=\s*\[(.*?)\];", text, re.S)
    rows = []
    for line in m.group(1).splitlines():
        line = line.split("%")[0].strip().rstrip(";")
        if line:
            rows.append([float(v) for v in line.split()])
    return rows


def load_case39() -> Case:
    text = CASE39.read_text()
    buses = {}
    for r in _matrix(text, "bus"):
        n = int(r[0])
        buses[n] = Bus(n, f"BUS{n:02d}", r[9], int(r[1]), r[2], r[3], r[4], r[5],
                       int(r[6]), r[7], r[8], r[11], r[12])
    for n, kind in GEN_NAMES.items():
        buses[n].name = f"G{n}-{kind}"[:12].upper()
    gens = []
    for r in _matrix(text, "gen"):
        gens.append(Gen(int(r[0]), r[1], r[2], r[3], r[4], r[5], r[6], r[8], r[9],
                        int(r[7]), GEN_NAMES[int(r[0])]))
    branches = []
    seen: dict[tuple[int, int], int] = {}
    for r in _matrix(text, "branch"):
        f, t = int(r[0]), int(r[1])
        k = (min(f, t), max(f, t))
        seen[k] = seen.get(k, 0) + 1
        branches.append(Branch(f, t, r[2], r[3], r[4], r[5], r[8], str(seen[k]),
                               int(r[10])))
    return Case(buses, branches, gens, "IEEE 39-bus New England (MATPOWER case39)",
                ["Source lists every bus at 345 kV, generator terminals included."])


# ---------------------------------------------------------------- the plant
# Bus numbers from 888001, names in NYISO's pattern (POI/PSU/COL/GSU/G).
# The POI is existing 345 kV bus 26; the plant's own substation is 888001.
PLANT_BUSES = [
    # num,   name,           kV
    (888001, "SSP PSU345",  345.0),   # plant substation, main transformer high side
    (888002, "SSP COL34.5",  34.5),   # collector bus, main transformer low side
    (888003, "SSP PV COL",   34.5),   # far end of the solar equivalent collector
    (888004, "SSP PV G",      0.63),  # solar inverter terminal (equivalent generator)
    (888005, "SSP ES COL",   34.5),   # far end of the storage equivalent collector
    (888006, "SSP ES G",      0.69),  # storage inverter terminal
]

# Assumed impedances on the 100 MVA system base. Basis in each comment.
PLANT_BRANCHES = [
    # Generator tie, ~2 mi of 345 kV overhead: 0.58 ohm/mi, X/R 11, 0.006 pu B/mi.
    Branch(26, 888001, 0.00009, 0.00098, 0.0120, 600.0, 0.0, "1", 1,
           "GEN TIE 26-888001", "assumed: 2 mi 345 kV line"),
    # Main transformer (PSU) 345/34.5 kV 135/180/225 MVA, 9% on 135 MVA, X/R 40.
    #   x = 0.09 * 100/135 = 0.0667 pu; r = x/40. Rating = top rating 225 MVA.
    #   Five no-load taps on the high side: 0.95, 0.975, 1.0, 1.025, 1.05 (start 1.0).
    Branch(888001, 888002, 0.00167, 0.06667, 0.0, 225.0, 1.0, "1", 1,
           "PSU T1", "plan: 9% on 135 MVA; X/R 40 assumed"),
    # Solar equivalent collector (WECC single-machine equivalent practice):
    #   R 0.010, X 0.012, B 0.035 pu on 100 MVA, chosen so collector losses are ~1%.
    Branch(888002, 888003, 0.0100, 0.0120, 0.0350, 200.0, 0.0, "1", 1,
           "PV COLLECTOR EQ", "assumed equivalent collector"),
    # Solar equivalent GSU: 167 MVA, 6% on own base, X/R 10 -> x = 0.06*100/167.
    Branch(888003, 888004, 0.00359, 0.03593, 0.0, 167.0, 1.0, "1", 1,
           "PV GSU EQ", "assumed: 6% on 167 MVA, X/R 10"),
    # Storage equivalent collector (one feeder group, shorter run).
    Branch(888002, 888005, 0.0080, 0.0090, 0.0100, 80.0, 0.0, "1", 1,
           "ES COLLECTOR EQ", "assumed equivalent collector"),
    # Storage equivalent GSU: 56 MVA, 6% on own base, X/R 10.
    Branch(888005, 888006, 0.01071, 0.10714, 0.0, 56.0, 1.0, "1", 1,
           "ES GSU EQ", "assumed: 6% on 56 MVA, X/R 10"),
]

# Inverter ratings from the plan; P set so the POI sees ~150 + ~50 MW.
SOLAR = Gen(888004, 152.5, 0.0, 0.0, 0.0, 1.0, 167.0, 152.5, 0.0, 1, "SOLAR", "solar",
            "plan: 167 MVA inverters; P for ~150 MW at POI")
STORAGE = Gen(888006, 50.8, 0.0, 0.0, 0.0, 1.0, 56.0, 50.8, -50.8, 1, "BESS", "storage",
              "plan: 56 MVA inverters, ~50 MW / 200 MWh")
# Reactive capability: the inverters' full circle at rated P, Q = sqrt(S^2 - P^2).
for g in (SOLAR, STORAGE):
    q = (g.mbase ** 2 - g.pmax ** 2) ** 0.5
    g.qmax, g.qmin = round(q, 1), -round(q, 1)

PSU_TAPS = [0.95, 0.975, 1.0, 1.025, 1.05]
POI = 26


PSU_TAP_DESIGN = 1.05       # TP-03 result: tap 5 of 5 (POI runs near 1.05 pu)
COL_CAP_MVAR = 20.0         # TP-03 result: 2 x 10 MVAr switched at the collector bus


def add_plant(case: Case, solar_mw: float | None = None, storage_mw: float | None = None,
              psu_tap: float = PSU_TAP_DESIGN, col_cap_mvar: float = 0.0,
              vreg: bool = True) -> Case:
    c = case.copy()
    for num, name, kv in PLANT_BUSES:
        c.buses[num] = Bus(num, name, kv, 1, area=2, vm=1.0, va=c.buses[POI].va,
                           source="fictional plant (this study)")
    c.buses[888002].bs = col_cap_mvar
    for br in PLANT_BRANCHES:
        c.branches.append(replace(br))
    psu = next(b for b in c.branches if b.name == "PSU T1")
    psu.ratio = psu_tap
    v_poi = c.buses[POI].vm      # hold the POI at its voltage before the plant
    for g in (SOLAR, STORAGE):
        g2 = replace(g)
        if vreg and POI in c.buses and c.buses[POI].type != 3:
            g2.vreg_bus, g2.vsched = POI, round(v_poi, 4)
        c.gens.append(g2)
        c.buses[g2.bus].type = 2
    if solar_mw is not None:
        next(g for g in c.gens if g.kind == "solar").pg = solar_mw
    if storage_mw is not None:
        next(g for g in c.gens if g.kind == "storage").pg = storage_mw
    c.title += " + 200 MW solar-plus-storage at bus 26"
    return c


def redispatch(case: Case, mw: float, mode: str = "proportional") -> Case:
    """Take `mw` off the synchronous machines to make room for the plant.

    proportional: every non-swing synchronous machine in proportion to its output
    (the swing still covers the change in losses).
    bus39: the whole reduction at the bus 39 interconnection machine.
    """
    c = case.copy()
    sync = [g for g in c.gens if g.kind == "sync" and g.bus != c.swing and g.status]
    if mode == "proportional":
        tot = sum(g.pg for g in sync)
        for g in sync:
            g.pg -= mw * g.pg / tot
    elif mode == "bus39":
        next(g for g in sync if g.bus == 39).pg -= mw
    else:
        raise ValueError(mode)
    return c


def plant_case(mode: str = "proportional", **kw) -> Case:
    base = load_case39()
    return add_plant(redispatch(base, PLANT_MW_AT_POI, mode), **kw)


def test_system(scr: float | None, mw: float = PLANT_MW_AT_POI, psu_tap: float = 1.0,
                col_cap_mvar: float = 0.0, x_r: float = 10.0) -> Case:
    """Plant on a single-machine test system (TP-03, TP-05).

    scr=None: the POI itself is an infinite bus held at 1.0 pu.
    Otherwise bus 1 is an infinite source behind a Thevenin impedance sized so the
    POI short-circuit MVA is scr x the plant's MW rating.
    """
    buses = {POI: Bus(POI, "POI", 345.0, 3 if scr is None else 1, vm=1.0)}
    branches: list[Branch] = []
    gens: list[Gen] = []
    if scr is None:
        gens.append(Gen(POI, 0.0, 0.0, 9999, -9999, 1.0, 1000.0, 9999, -9999, 1, "INF", "sync"))
    else:
        buses[1] = Bus(1, "INF SOURCE", 345.0, 3, vm=1.0)
        z = BASE_MVA / (scr * mw)
        branches.append(Branch(1, POI, z / (x_r ** 2 + 1) ** 0.5, z * x_r / (x_r ** 2 + 1) ** 0.5,
                               0.0, 9999.0, 0.0, "1", 1, "THEVENIN", f"SCR {scr}"))
        gens.append(Gen(1, 0.0, 0.0, 9999, -9999, 1.0, 1000.0, 9999, -9999, 1, "INF", "sync"))
    c = Case(buses, branches, gens, f"test system, SCR {scr}")
    return add_plant(c, psu_tap=psu_tap, col_cap_mvar=col_cap_mvar, vreg=False)


if __name__ == "__main__":
    c = load_case39()
    p = plant_case()
    print(f"{len(c.buses)} buses, {len(c.branches)} branches "
          f"({sum(b.is_xfmr for b in c.branches)} xfmr), {len(c.gens)} gens, "
          f"load {c.load_mw():.1f} MW")
    print(f"with plant: {len(p.buses)} buses, {sum(b.is_xfmr for b in p.branches)} xfmr, "
          f"{len(p.gens)} machines")
    print("solar Q", SOLAR.qmin, SOLAR.qmax, "storage Q", STORAGE.qmin, STORAGE.qmax)
