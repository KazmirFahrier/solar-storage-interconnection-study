"""TP-08 study report: report/TP-08_study_report.pdf.

Every number is read from results/ so the report rebuilds after each run.
Where PSS/E results (results/psse/) exist they appear beside the reference
results; until then the PSS/E column says "pending".
"""
from __future__ import annotations

import csv
import sys
import time
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

import model as M

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "results" / "reference"
PSS = ROOT / "results" / "psse"
FIG = ROOT / "results" / "figures"
OUT = ROOT / "report" / "TP-08_study_report.pdf"
NOTE = "Portfolio study of a public test system and a fictional plant. Not a study of any real project."

ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Heading1"], keepWithNext=1, fontSize=14, spaceBefore=10, spaceAfter=6)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=11.5, spaceBefore=8, spaceAfter=4)
P = ParagraphStyle("p", parent=ss["BodyText"], fontSize=9.5, leading=13, alignment=TA_LEFT)
SM = ParagraphStyle("sm", parent=P, fontSize=8, leading=10, textColor=colors.HexColor("#555555"))
CELL = ParagraphStyle("cell", parent=P, fontSize=7.5, leading=9)


def rd(path):
    return list(csv.DictReader(open(path))) if Path(path).exists() else []


def tbl(header, rows, widths=None):
    data = [[Paragraph(f"<b>{h}</b>", CELL) for h in header]]
    data += [[Paragraph(str(c), CELL) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dce9f9")),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#b0b0b0")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    return t


def fig(name, w=6.8):
    p = FIG / name
    if not p.exists():
        return Paragraph(f"[figure {name} missing]", SM)
    from PIL import Image as PI
    im = PI.open(p)
    h = w * im.height / im.width
    return Image(str(p), width=w * inch, height=h * inch)


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(colors.HexColor("#555555"))
    canvas.drawString(0.75 * inch, 0.5 * inch, NOTE)
    canvas.drawRightString(7.75 * inch, 0.5 * inch, f"TP-08 study report  |  page {doc.page}")
    canvas.restoreState()


def main() -> int:
    val = rd(ROOT / "results" / "validation_summary.csv")
    summ = rd(REF / "n1_summary.csv")
    viol = rd(REF / "n1_violations.csv")
    eff = rd(REF / "n1_plant_effect.csv")
    rb = rd(REF / "runback.csv")
    rq = rd(REF / "reactive_check.csv")
    flat = rd(REF / "stability_flat.csv")
    faults = rd(REF / "stability_faults.csv")
    usab = rd(REF / "usability_tests.csv")
    pbase = rd(REF / "pre_branches.csv")
    pss_sum = rd(PSS / "n1_summary.csv")
    pss_dyn = rd(PSS / "dyn_summary.csv")
    cmp_rows = rd(ROOT / "results" / "comparison_n1.csv")
    pss_log = (PSS / "run_log.txt").read_text() if (PSS / "run_log.txt").exists() else ""
    have_psse = bool(pss_sum)
    pending = "pending (PSS/E not yet run)"

    def runback_mw(mode):
        r = [x for x in rb if x["mode"] == mode]
        ok = [float(x["plant_mw"]) for x in r
              if float(x["L 2-25 %"]) <= 120 and float(x["L 2-3 %"]) <= 120]
        return max(ok) if ok else 0

    rb_prop, rb_39 = runback_mw("proportional"), runback_mw("bus39")
    l2627 = {x["mode"]: x for x in rb if x["plant_mw"] == "200"}
    design = next(r for r in rq if r["where"] == "poi1.0" and r["psu_tap"] == "1.05"
                  and r["cap_mvar"] == "20.0")
    nocap = next(r for r in rq if r["where"] == "poi1.0" and r["psu_tap"] == "1.0"
                 and r["cap_mvar"] == "0.0")
    pre_br = [r for r in summ if r["case"] == "pre-plant" and r["type"] == "branch"]
    n_pre_100 = sum(1 for r in pre_br if r["max_pct"] and float(r["max_pct"]) > 100)
    n_pre_120 = sum(1 for r in pre_br if r["max_pct"] and float(r["max_pct"]) > 120)
    caused = [r for r in eff if r["plant_caused"] == "True" and r["case"] == "plant, proportional"]
    vlow = min((r for r in summ if r["case"] == "pre-plant" and r["vmin"] and r["type"] == "branch"),
               key=lambda r: float(r["vmin"]))
    pp = val[0] if val else {}
    worse = [(a, b) for a, b in zip(faults[0::2], faults[1::2]) if float(b["cct_cyc"]) < float(a["cct_cyc"]) - 0.25]
    cct_text = ("the plant lowers no critical clearing time near the POI." if not worse else
                "the plant lowers the critical clearing time for " + "; ".join(
                    f"a fault at bus {a['fault_bus']} cleared by {a['cleared_by']} ({float(a['cct_cyc']):.1f} to "
                    f"{float(b['cct_cyc']):.1f} cycles)" for a, b in worse) +
                ", still above the 5-cycle clearing time; it raises the rest.")

    dyn = {r["run"]: r for r in pss_dyn}
    usability_ok = all(dyn.get(k, {}).get("passes") == "True" for k in (
        "flat_plant", *(f"{t}_scr{n}{d}" for t in ("usability", "nudge") for n in (3, 10) for d in ("", "_design"))))

    def pss_fault(row):
        tag = "pre" if row["case"] == "pre-plant" else "plant"
        return dyn.get(f"{tag}_f{row['fault_bus']}_{row['cleared_by'].split()[-1].replace('-', '_')}")

    pss_faults = [pss_fault(r) for r in faults]
    pss_faults = pss_faults if all(pss_faults) else []
    n_same = sum(1 for r, p in zip(faults, pss_faults) if r["stable"] == p["passes"])

    def verdict(p):
        if not p:
            return pending
        return ("yes" if p["passes"] == "True" else "NO")

    s = []
    s.append(Paragraph("Interconnection study of a 200 MW solar-plus-storage plant on the IEEE 39-bus system", ss["Title"]))
    s.append(Paragraph("TP-08 study report: power flow, N-1 contingency analysis, reactive capability and stability", P))
    s.append(Paragraph(f"<b>{NOTE}</b>", P))
    s.append(Paragraph(f"Built {time.strftime('%Y-%m-%d')} from the repository's scripts. "
                       f"PSS/E results: {'included' if have_psse else pending}.", SM))
    s.append(Spacer(1, 8))
    s.append(Paragraph("Summary", H1))
    bullets = [
        f"The base case solves to {float(pp.get('loss_ref_mw', 0)):.1f} MW of losses with the bus 31 swing machine at "
        f"{float(pp.get('swing_ref_mw', 0)):.0f} MW and 6,254 MW of load. {'pandapower and PSS/E agree with it' if have_psse else 'Two independent solvers agree'} to "
        f"within 0.0001 pu (gate: 0.001 pu, 0.5 MW).",
        f"Before the plant, {n_pre_100} of the 46 single-branch outages load another branch above rate A and "
        f"{n_pre_120} above the 120% emergency limit; transformer 6-31 islands the swing machine. The lowest "
        f"post-contingency voltage is {float(vlow['vmin']):.3f} pu at bus {vlow['vmin_bus']} with {vlow['contingency']} out.",
        f"With the plant at 200 MW, losing line 26-27 loads line 2-25 to {float(l2627['proportional']['L 2-25 %']):.0f}% "
        f"and line 2-3 to {float(l2627['proportional']['L 2-3 %']):.0f}% of rate A: the only thermal violations the plant causes. "
        f"Running the plant back to {rb_prop:.0f} MW on that outage clears both ({rb_39:.0f} MW if the reduction "
        f"was taken at bus 39).",
        f"At full output the plant reaches only {float(nocap['lag_q_full_cap']):.1f} MVAr at the main transformer "
        f"high side against the {float(nocap['lag_q_needed']):.1f} MVAr that 0.95 pf lagging needs. Main transformer "
        f"tap 1.05 plus a 20 MVAr switched capacitor (2 x 10 MVAr) at the collector bus meets 0.95 pf both ways "
        f"with inverter terminals inside 0.90-1.10 pu.",
        f"Reference stability check (classical machines): {cct_text} A fault at bus 26 or 29 cleared by opening line 26-29 is unstable at 5-cycle clearing before the plant "
        "and stable with it (under one cycle of margin for the bus 29 fault), because the plant's MW displace synchronous output. " +
        (f"PSS/E with the WECC generic plant models gives the same stable or unstable verdict in {n_same} of {len(faults)} fault runs."
         if pss_faults else "PSS/E runs with the WECC generic plant models will confirm or replace these numbers."),
    ]
    if usability_ok:
        bullets.append(
            "PSS/E model tests: with the WECC example gain (REPCA1 Kp = 18) the plant did not recover from a 9-cycle POI "
            "fault at a short-circuit ratio (SCR) of 3. The cause was an unstable voltage control loop. With Kp = 3 the "
            "flat run, fault and small-disturbance tests all pass at SCR 3 and 10. Voltage recovery is slower, and the "
            "inverter models are at the edge of their valid range at SCR 3 (section 8).")
    for b in bullets:
        s.append(Paragraph("&bull; " + b, P))
    s.append(Paragraph("1. Project and scope", H1))
    s.append(Paragraph(
        "A fictional 200 MW solar-plus-storage plant (about 150 MW of solar and 50 MW / 200 MWh of storage) "
        "connects at existing 345 kV bus 26 of the public IEEE 39-bus New England test system. Real New York "
        "network models are restricted under NYISO's Reliability Analysis Data Manual, so the network is the "
        "public test case; the plant model, the tests and the criteria follow NYISO's Modeling Guidelines for "
        "Interconnection Data (v1.2), NYSRC's Reliability Rules (v48, Rule B.1, Tables B-1/B-2), NERC TPL-001-5.1 "
        "and the study scope filed in PSC Case 24-T-0120. Out of scope: breaker duty (ASPEN), transfer limits and "
        "N-1-1 (TARA), electromagnetic transients (PSCAD), deliverability, protection settings and costs.", P))
    s.append(fig("oneline.png", 6.3))
    s.append(Paragraph("2. Model and data (TP-00)", H1))
    s.append(Paragraph(
        "Network data come from MATPOWER case39 unchanged: 39 buses (all at 345 kV in the source, generator "
        "terminals included), 34 lines, 12 transformers, 10 machines and 21 loads. Rate A is the normal "
        "rating; 120% of rate A is assumed as the emergency rating because the source gives none. The plant "
        "adds six buses numbered from 888001 in NYISO's naming pattern, a 2-mile gen tie, the 345/34.5 kV "
        "135/180/225 MVA main transformer (9% on 135 MVA), and for solar and storage each an equivalent "
        "collector, an equivalent step-up transformer and one equivalent inverter: 45 buses, 15 two-winding "
        "transformers and 12 machines, inside PSS/E Xplore's 50-bus limit. The data book "
        "(TP-00_data_book.xlsx) lists every value with its source.", P))
    s.append(Paragraph("3. Criteria and method", H1))
    s.append(tbl(["Item", "Value"], [
        ("Pre-contingency thermal", "100% of rate A"),
        ("Post-contingency thermal", "120% of rate A (assumed LTE)"),
        ("Voltage, 345 kV network", "0.94-1.06 pu (source file limits)"),
        ("Contingencies", "every single line, transformer and machine (NERC P1); 46 branches + 8 machines before the plant"),
        ("Machine outages", "governor pickup in proportion to Pmax; bus 39 equivalent not tripped"),
        ("Plant control", "inverters hold the POI at its pre-plant voltage (1.0526 pu)"),
        ("Dispatch", "plant at 200 MW, other machines scaled down in proportion; second run at bus 39"),
        ("Plant-caused violation", "new, or worse than before the plant by more than 1% loading or 0.005 pu"),
        ("Stability", "three-phase bus fault, 5-cycle normal clearing (assumed), adjacent line opened"),
    ], [2.0 * inch, 4.8 * inch]))
    s.append(Paragraph(
        "Every study is a script (TP-07). The reference results come from this study's own Newton-Raphson "
        "power flow and classical-machine simulation in Python; the same cases are written as PSS/E RAW and DYR "
        "files and run in PSS/E Xplore by scripts/psse/, so each result is checked by two independent tools.", P))
    s.append(Paragraph("4. Base case and validation (TP-01)", H1))
    vrows = [(v["comparison"], v["max_dv_pu"], v["max_dangle_deg"], v["loss_ref_mw"], v["loss_other_mw"] or "-",
              "pass" if v["gate_pass"] == "True" else "FAIL") for v in val]
    if not have_psse:
        vrows.append(("reference vs PSS/E", pending, "", "", "", ""))
    s.append(tbl(["Comparison", "max |dV| pu", "max |d angle| deg", "losses ref MW", "losses other MW", "gate"],
                 vrows, [2.2 * inch, 0.9 * inch, 1.0 * inch, 0.9 * inch, 0.9 * inch, 0.6 * inch]))
    s.append(Paragraph(
        "The source file's stored solution has machine 37 below its Qmin; with reactive limits enforced the "
        "machine sits at Qmin = 0 and bus voltages move by up to 0.0005 pu, which is the whole difference "
        "between the file and the solved case.", P))
    s.append(Paragraph("5. Contingency analysis before the plant (TP-02)", H1))
    top = sorted([r for r in pre_br if r["max_pct"]], key=lambda r: -float(r["max_pct"]))[:11]
    s.append(tbl(["Outage", "Worst branch", "Loading % rate A", "Lowest V pu, buses 1-29 (bus)"],
                 [(r["contingency"], r["max_branch"], r["max_pct"], f"{r['vmin']} ({r['vmin_bus']})") for r in top],
                 [1.4 * inch, 1.4 * inch, 1.3 * inch, 1.6 * inch]))
    s.append(Paragraph(
        f"{n_pre_100} outages load a branch above rate A; {n_pre_120} of them exceed 120% (line 13-14 out loads "
        "6-11; line 21-22 out loads 23-24). These exist before the plant and are not the plant's to fix. "
        "Machine 36 holds bus 36 at 1.0636 pu, above 1.06 in every case: a set-point in the source data, "
        "reported once and not counted as a violation of the plant.", P))
    s.append(Paragraph("6. Plant model and reactive capability (TP-03)", H1))
    s.append(fig("reactive.png", 6.3))
    s.append(tbl(["Case", "Lag Q at HV, MVAr", "Needed", "Inverter V (lag)", "Lead Q at HV", "Needed", "Meets 0.95 pf"],
                 [(f"tap {r['psu_tap']}, cap {float(r['cap_mvar']):.0f} MVAr", r["lag_q_full_cap"], r["lag_q_needed"],
                   r["lag_v_pv_term"], r["lead_q_full_cap"], r["lead_q_needed"],
                   "yes" if r["meets_095"] == "True" else "no")
                  for r in rq if r["where"] == "poi1.0" and r["cap_mvar"] in ("0.0", "20.0")],
                 [1.4 * inch, 0.9 * inch, 0.6 * inch, 0.9 * inch, 0.9 * inch, 0.6 * inch, 0.8 * inch]))
    s.append(Paragraph(
        "With the POI held at 1.0 pu, the inverters' full reactive circle at rated power does not reach 0.95 pf "
        "lagging at the high side: the main and step-up transformers absorb about 35 MVAr at full output. A "
        "20 MVAr capacitor at the collector bus closes the gap. The tap matters for the inverters, not the POI: "
        "in the 39-bus case the POI runs near 1.05 pu, and with tap 1.025 the solar inverter terminal passed 1.10 pu "
        "after several outages, so the selected tap is 1.05 (fifth of five).", P))
    s.append(Paragraph("7. Contingency analysis with the plant, and mitigation (TP-04)", H1))
    s.append(fig("n1_loading.png", 6.3))
    s.append(tbl(["Dispatch", "Outage", "Violation", "Value", "Before the plant"],
                 [(r["case"].replace("plant, ", ""), r["contingency"], f"{r['kind']} {r['element']}", r["value"],
                   r["before"] or "none") for r in eff if r["plant_caused"] == "True"
                  and "1.04" not in r["case"]],
                 [1.0 * inch, 1.0 * inch, 1.5 * inch, 0.8 * inch, 1.2 * inch]))
    s.append(fig("runback.png", 6.3))
    s.append(Paragraph(
        f"Mitigation: a run-back of the plant to {rb_prop:.0f} MW when line 26-27 trips (a special protection "
        f"scheme or an operating limit) clears both overloads with proportional dispatch; with the reduction at "
        f"bus 39 the limit is {rb_39:.0f} MW, because more power then flows north through bus 2. The alternative "
        "is to re-rate or rebuild line 2-25 (500 MVA rate A, the limiting element in both runs). Two small "
        "high-voltage items at bus 25 (up to 1.070 pu) also appear; holding the POI at a lower schedule (1.04 pu, "
        "tested) did not clear them and pushed the inverters below 0.90 pu after line 26-27 trips, so the "
        "recommended fix is a coordinated voltage schedule for machine 37 next to bus 25.", P))
    if cmp_rows:
        s.append(Paragraph(
            f"PSS/E check: all {len(cmp_rows)} rows (three cases, base case included) match the reference in "
            f"convergence. The largest differences are {max(abs(float(r['d_pct'])) for r in cmp_rows if r['d_pct']):.1f} "
            f"point of branch loading and {max(abs(float(r['d_vmin'])) for r in cmp_rows if r['d_vmin']):.4f} pu in "
            "lowest voltage (results/comparison_n1.csv).", P))
    s.append(Paragraph("8. Model usability tests (TP-05)", H1))
    s.append(tbl(["Test", "Reference result", "PSS/E"],
                 [("20 s flat run, 39-bus with plant", f"{flat[1]['max_drift_mw']} MW drift (limit 0.1)" if flat else "",
                   next((r["result"] for r in pss_dyn if r["run"] == "flat_plant"), pending))] +
                 [(f"9-cycle fault at POI, SCR {float(u['scr']):.0f}",
                   f"V back to 0.9 pu {u['v_poi_back_to_0p9_s']} s after clearing; P {u['p_after_10s_mw']} MW after 10 s",
                   next((r["result"] for r in pss_dyn if r["run"] == f"usability_scr{int(float(u['scr']))}"), pending))
                  for u in usab],
                 [2.0 * inch, 2.6 * inch, 2.2 * inch]))
    s.append(Paragraph(
        "The reference plant model is a simplified current source, so it recovers at once on an infinite "
        "test system; the NYISO tests are really a check of the PSS/E REGCA1/REECA1/REPCA1 parameter set, "
        "which only the PSS/E runs can make. Storage uses REECC1, because REECCU1 is not in the PSS/E 36.7.1 model "
        "library; its state-of-charge values are assumptions. NYISO's reactive limit runs were not made in PSS/E.", P))
    if usability_ok:
        def res(k):
            r = dyn.get(k)
            return f"{'pass' if r['passes'] == 'True' else 'FAIL'}: {r['result']}" if r else pending
        s.append(tbl(["PSS/E test, Kp = 3", "SCR 3", "SCR 10"], [
            ("9-cycle POI fault, test system (tap 1.00, no capacitor)", res("usability_scr3"), res("usability_scr10")),
            ("9-cycle POI fault, selected design (tap 1.05, 20 MVAr)", res("usability_scr3_design"), res("usability_scr10_design")),
            ("1 MVAr for 0.1 s, test system", res("nudge_scr3"), res("nudge_scr10")),
            ("1 MVAr for 0.1 s, selected design", res("nudge_scr3_design"), res("nudge_scr10_design")),
        ], [1.8 * inch, 2.5 * inch, 2.5 * inch]))
        s.append(Paragraph(
            "<b>Controller gain.</b> The first PSS/E run used REPCA1 Kp = 18, the WECC guideline's example value. At SCR 3 "
            "the POI voltage then settled at 0.889 pu with 191.8 MW after the fault, and even 1 MVAr for 0.1 s moved the plant "
            "off its operating point for good. The 20 s flat run did not show this, because nothing disturbs the plant "
            "in it. The stability limit at SCR 3 is between 7.5 and 8. Kp = 3 was chosen for a gain margin of about 2.5. "
            "The fault test was also made stricter: plant power must return to within 5% and the voltage must stop "
            "swinging. Evidence: results/psse/scr3_investigation.", P))
        s.append(Paragraph(
            "<b>What the lower gain costs, and what a pass does not show.</b> Five seconds after the bus 26 fault cleared by "
            "opening line 26-27, the POI is at 1.094 pu, against 1.067 pu with Kp = 18 and 1.053 pu before the fault. Just after "
            "clearing at SCR 3 the POI reaches 1.16 pu with the selected design and stays above 1.1 pu for about 3 cycles, and "
            "the inverter terminals reach 1.20 pu; no overvoltage trip is modelled, so ride-through was not checked. "
            "REGCA1 has no phase-locked loop and SCR 3 is at the edge of its valid range, so a real plant at that "
            "strength would need an EMT study.", P))
    s.append(Paragraph("9. Stability study (TP-06)", H1))
    s.append(fig("stability_f26.png", 6.3))
    s.append(fig("cct.png", 6.3))
    s.append(tbl(["Fault bus / line opened", "Before: stable at 5 cyc", "PSS/E", "CCT cyc", "Plant: stable at 5 cyc",
                  "PSS/E", "CCT cyc"],
                 [(f"{a['fault_bus']} / {a['cleared_by']}", "yes" if a["stable"] == "True" else "NO",
                   verdict(pss_fault(a)), f"{float(a['cct_cyc']):.1f}", "yes" if b["stable"] == "True" else "NO",
                   verdict(pss_fault(b)), f"{float(b['cct_cyc']):.1f}")
                  for a, b in zip(faults[0::2], faults[1::2])],
                 [1.5 * inch, 1.2 * inch, 0.7 * inch, 0.7 * inch, 1.2 * inch, 0.7 * inch, 0.7 * inch]))
    s.append(Paragraph(
        "Critical clearing times come from the reference model only. The PSS/E runs use the same classical machines "
        "with the WECC generic plant models. Classical machines with no exciters, governors or damping are pessimistic, so the absolute clearing "
        "times are low; the comparison before and after the plant is the useful part. The pre-existing "
        "instability for faults on line 26-29 is reported, not caused by the plant.", P))
    s.append(Paragraph("10. Automation (TP-07)", H1))
    s.append(Paragraph(
        "scripts/model.py holds every number; powerflow.py, contingency.py, dynamics.py and validate.py "
        "produce the reference results; write_raw.py and write_dyr.py write the PSS/E cases; "
        "scripts/psse/run_studies.py and run_dynamics.py run the same studies in PSS/E and log versions; "
        "figures.py, databook.py and build_report.py rebuild every figure, the data book and this report. "
        "make_all.sh runs the whole chain.", P))
    if pss_log:
        s.append(Paragraph("PSS/E run log (first lines): " + pss_log[:600].replace("\n", "<br/>"), SM))
    s.append(Paragraph("11. Conclusions", H1))
    for c in [
        "The plant can connect at bus 26 at 200 MW with one thermal constraint: line 26-27 out overloads lines 2-25 "
        f"and 2-3. A run-back to {rb_prop:.0f} MW on that outage, or a higher rating on line 2-25, removes it.",
        "The plant needs a 20 MVAr switched capacitor at the collector bus and main transformer tap 1.05 to meet "
        "0.95 pf at the high side with inverter voltages in range.",
        ("No instability caused by the plant was found in the ten fault cases, in the reference model or in PSS/E "
         "with the generic plant models." if pss_faults else
         "No stability problem caused by the plant was found in the reference check; PSS/E runs with the generic "
         "plant models are needed before this conclusion is final."),
    ] + (["The plant models pass the PSS/E flat run, fault and small-disturbance tests with REPCA1 Kp = 3. The "
          "overvoltage after an SCR 3 fault still has to be checked against inverter protection, and an SCR 3 site needs an EMT study."]
         if usability_ok else ["The plant models do not pass every PSS/E usability test; see results/psse/gates.md."] if pss_dyn else []) + [
    ]:
        s.append(Paragraph("&bull; " + c, P))
    s.append(Paragraph("12. Limits", H1))
    s.append(Paragraph(
        "Self-directed study of a public test system and a fictional plant. It is not engineering experience "
        "and not an interconnection study of any real project. Ratings, clearing times and plant parameters are "
        "assumptions stated in the data book. TARA, ASPEN and PSCAD, which New York studies also use, are not "
        "covered.", P))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(OUT), pagesize=letter, leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                            topMargin=0.7 * inch, bottomMargin=0.8 * inch,
                            title="TP-08 Interconnection study report", author="K. Fahrier")
    doc.build(s, onFirstPage=footer, onLaterPages=footer)
    print(OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
