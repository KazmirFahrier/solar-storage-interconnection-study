"""TP-00 data book: results/TP-00_data_book.xlsx, every number with its source."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import model as M
from write_dyr import MACH, REGCA1, reeca1, repca1

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "TP-00_data_book.xlsx"
HEAD = PatternFill("solid", fgColor="DCE9F9")


def sheet(wb, title, header, rows, widths=None, note=None):
    ws = wb.create_sheet(title)
    r0 = 1
    if note:
        ws.cell(1, 1, note).font = Font(italic=True, color="666666")
        r0 = 3
    for j, h in enumerate(header, 1):
        c = ws.cell(r0, j, h)
        c.font = Font(bold=True)
        c.fill = HEAD
        c.alignment = Alignment(wrap_text=True, vertical="top")
    for i, row in enumerate(rows, r0 + 1):
        for j, v in enumerate(row, 1):
            ws.cell(i, j, v)
    for j in range(1, len(header) + 1):
        ws.column_dimensions[get_column_letter(j)].width = (widths or {}).get(j, 14)
    ws.freeze_panes = ws.cell(r0 + 1, 1)
    return ws


def main() -> int:
    pre = M.load_case39()
    post = M.plant_case()
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    lines = [
        "TP-00 Data book: 200 MW solar-plus-storage interconnection study, IEEE 39-bus test system",
        "Portfolio study of a public test system and a fictional plant. Not a study of any real project.",
        "",
        "Network: MATPOWER case39 (data/source/case39.m), the IEEE/New England 39-bus system. The source file",
        "lists every bus at 345 kV, generator terminals included; this study keeps that convention.",
        "Rate A of the source is the normal rating. The source has no separate emergency rating, so 120% of",
        "rate A is assumed as the long-term emergency rating used after a contingency.",
        "Voltage limits 0.94-1.06 pu come from the source file (Vmin/Vmax).",
        "Plant: fictional. Every value on the Plant sheet is an assumption with its basis stated.",
        "Machine dynamic data: Pai (1989), as tabulated in the ANDES ieee39_full case; classical model (GENCLS).",
        "Plant dynamic parameters: WECC Solar PV Plant Modeling and Validation Guideline (2019) defaults,",
        "which the guideline calls test values, not data for any plant.",
        "Single source of every number: scripts/model.py, scripts/write_dyr.py, data/source/*.",
    ]
    for i, l in enumerate(lines, 1):
        ws.cell(i, 1, l).font = Font(bold=(i == 1))
    ws.column_dimensions["A"].width = 110

    sheet(wb, "Criteria", ["Item", "Value", "Basis"], [
        ("Thermal limit, pre-contingency (N-0)", "100% of rate A", "Rate A of the source = normal rating (NYSRC B.1: normal ratings before a contingency)"),
        ("Thermal limit, post-contingency (N-1)", "120% of rate A", "Assumed long-term emergency rating; source gives none (NYSRC B.1: LTE after a contingency)"),
        ("Voltage limits, 345 kV network", f"{M.VMIN}-{M.VMAX} pu", "Source file Vmin/Vmax"),
        ("Voltage range, plant internal buses", "0.90-1.10 pu", "Inverter continuous range (assumed)"),
        ("Plant reactive requirement", "0.95 pf lagging and leading at the PSU high side", "NYISO Modeling Guidelines v1.2, section 5"),
        ("Contingencies", "every single line, transformer and machine (NERC P1)", "NYSRC Table B-1; TPL-001-5.1 Table 1"),
        ("Machine outage response", "governor pickup in proportion to Pmax", "Study assumption; bus 39 equivalent not tripped"),
        ("Branch outage that islands a machine", "the swing machine covers the lost MW", "Study assumption (as the plan's pre-check)"),
        ("Plant voltage control", "inverters hold the POI at its pre-plant voltage, Q shared by capability", "NYISO guideline: plant controller regulates the POI"),
        ("Dispatch with the plant", "other machines scaled down in proportion; second run at bus 39", "Plan"),
        ("Stability events", "three-phase fault, normal clearing 5 cycles (assumed), line opened", "NYSRC Table B-1 event 1"),
        ("Flat run", "20 s, every machine within 0.1 MW", "NYISO guideline, model usability (NYISO also limits MVAr and angle; report section 8)"),
        ("Fault ride-through test", "9-cycle fault at the POI, SCR 3 and 10, V back to 0.9 pu within 5 s, no trip", "NYISO guideline, section 8 (pass marks compared in report section 8)"),
    ], {1: 40, 2: 50, 3: 80})

    sheet(wb, "Buses", ["Bus", "Name", "kV", "Type", "Area", "Pd MW", "Qd MVAr", "Bs MVAr", "Vm (source)",
                        "Va deg (source)", "Vmax", "Vmin", "Source"],
          [(b.num, b.name, b.kv, {1: "PQ", 2: "PV", 3: "swing"}[b.type], b.area, b.pd, b.qd, b.bs,
            round(b.vm, 5), round(b.va, 4), b.vmax, b.vmin, b.source) for b in post.buses.values()],
          {2: 14, 13: 32})
    sheet(wb, "Branches", ["From", "To", "Ckt", "Name", "Type", "R pu", "X pu", "B pu", "Rate A MVA",
                           "Emergency MVA (120%)", "Tap (from side)", "Source"],
          [(b.f, b.t, b.ckt, b.label, "transformer" if b.is_xfmr else "line", b.r, b.x, b.b, b.rate_a,
            round(1.2 * b.rate_a, 1), b.ratio or "", b.source) for b in post.branches],
          {4: 20, 12: 36}, note="Impedances on 100 MVA system base. Transformer taps are fixed (no-load).")
    sheet(wb, "Machines", ["Bus", "Name", "Kind", "Pg MW", "Pmax MW", "Pmin MW", "Qmax MVAr", "Qmin MVAr",
                           "V setpoint pu", "Regulated bus", "MBASE MVA", "H s (100 MVA)", "X'd pu (100 MVA)",
                           "Source"],
          [(g.bus, g.name, g.kind, round(g.pg, 2), g.pmax, g.pmin, g.qmax, g.qmin,
            g.vsched if g.vreg_bus else g.vg, g.vreg_bus or g.bus, g.mbase,
            MACH.get(g.bus, ("", ""))[0], MACH.get(g.bus, ("", ""))[1], g.source) for g in post.gens],
          {14: 50}, note="Pg shown for the plant case (other machines scaled down in proportion).")
    plant = [
        ("POI", "existing 345 kV bus 26", "plan"),
        ("Gen tie", "26-888001, R 0.00009 X 0.00098 B 0.012 pu, 600 MVA", "assumed 2 mi of 345 kV line"),
        ("Main transformer PSU T1", "345/34.5 kV, 135/180/225 MVA, 9% on 135 MVA (X 0.0667 pu, X/R 40)", "plan; X/R assumed"),
        ("PSU taps", "five no-load taps 0.95-1.05; tap 1.05 selected (TP-03)", "plan; selection by study"),
        ("Collector capacitor", f"{M.COL_CAP_MVAR:.0f} MVAr (2 x 10 MVAr) at 888002, switched", "TP-03 result"),
        ("Solar collector equivalent", "R 0.010 X 0.012 B 0.035 pu", "assumed"),
        ("Solar GSU equivalent", "167 MVA, 6%, X/R 10", "assumed"),
        ("Solar inverters", f"167 MVA, P {M.SOLAR.pmax} MW, Q +/-{M.SOLAR.qmax} MVAr", "plan rating; Q = full circle at rated P"),
        ("Storage collector equivalent", "R 0.008 X 0.009 B 0.010 pu", "assumed"),
        ("Storage GSU equivalent", "56 MVA, 6%, X/R 10", "assumed"),
        ("Storage inverters", f"56 MVA, P +/-{M.STORAGE.pmax} MW, Q +/-{M.STORAGE.qmax} MVAr, 200 MWh", "plan rating; Q = full circle"),
        ("Bus numbering", "888001-888006, names in NYISO's POI/PSU/COL/GSU/G pattern", "NYISO guideline"),
    ]
    sheet(wb, "Plant", ["Item", "Value", "Basis"], plant, {1: 30, 2: 70, 3: 40})
    dyn = [("REGCA1", k, v, "WECC 2019 default") for k, v in REGCA1.items()]
    for k, v in reeca1(round(M.SOLAR.qmax / M.SOLAR.mbase, 4), 0.0)[1].items():
        dyn.append(("REECA1 (solar)", k, v, "WECC 2019 default; Qmax/Qmin from inverter Q"))
    for k, v in repca1(round(M.SOLAR.qmax / M.SOLAR.mbase, 4), 0.0)[1].items():
        dyn.append(("REPCA1 (solar)", k, v, "Tuned for SCR 3: WECC example 18 is unstable there (results/psse/scr3_investigation)"
                    if k == "Kp" else "WECC 2019 default"))
    sheet(wb, "Plant dynamics", ["Model", "Parameter", "Value", "Basis"], dyn, {1: 18, 4: 45},
          note="Parameter order checked against the PSS/E 36.7.1 Model Library. Storage uses REECC1 (REECCU1 is not in that library) with the same values where they apply; T = 200 MWh / 56 MVA = 12,857 s; SOCini 1.0, SOCmax 1.0, SOCmin 0.1 assumed (manual's example values).")
    sheet(wb, "Change log", ["Date (UTC)", "Change", "Why"], [
        ("2026-12-12", "Model built from MATPOWER case39; plant added at bus 26", "Plan"),
        ("2026-12-12", "PSU tap 1.025 -> 1.05", "Inverter terminals above 1.10 pu after several outages with the POI near 1.05 pu (TP-03/TP-04)"),
        ("2026-12-12", "Bus 39 machine excluded from machine outages", "It is the equivalent of the rest of the interconnection; tripping 1,000 MW does not solve"),
        ("2026-12-12", "Machine outages: governor pickup in proportion to Pmax", "Swing-only pickup of large units is not credible"),
        ("2026-12-22", "Storage model REECCU1 -> REECC1; REECA1 Vbias 1.0 -> 0; inverters flagged WMOD = 1", "PSS/E 36.7.1 manuals; needed for the PSS/E runs"),
        ("2026-12-22", "REPCA1 Kp 18 -> 3 on both plant controllers", "Voltage control unstable at SCR 3 above about 7.5; margin of about 2.5"),
        ("2026-12-22", "Stability repeated without the plant (machine 38 turned down) and with the bus 39 dispatch, reference model only", "Shows whether the change on line 26-29 faults comes from the plant or from the dispatch"),
    ], {2: 60, 3: 80})
    wb.save(OUT)
    print(OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
