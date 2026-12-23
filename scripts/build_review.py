"""TP-09 reviewer's file: compliance checklist, comment log, consultant scope.

Written as the reviewing engineer at a public body (NYPA, DPS) would write it
about a study a developer or utility filed. Writes review/TP-09_reviewers_file.md
and .pdf. Status words: met / partly / not covered / pending PSS/E.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "review"
NOTE = "Portfolio study of a public test system and a fictional plant. Not a study of any real project."
PSS_DONE = (ROOT / "results" / "psse" / "n1_summary.csv").exists()
PSS_DYN = (ROOT / "results" / "psse" / "dyn_summary.csv").exists()
PEND = "pending PSS/E"

CHECKLIST = [
    # (requirement, source, where answered, status)
    ("Pre-contingency (N-0) flows within normal ratings and voltages within limits", "NYSRC B.1; TPL-001 P0",
     "Report s.5, s.7", "met (bus 36 terminal set-point 1.0636 pu noted as source data)"),
    ("Single-element outages (lines, transformers, machines) tested, flows within emergency ratings",
     "NYSRC Table B-1; TPL-001 P1", "Report s.5, s.7; results/reference/n1_*.csv",
     "met in reference; " + ("PSS/E agrees" if PSS_DONE else PEND)),
    ("Emergency (LTE) ratings used after a contingency", "NYSRC B.1",
     "Data book Criteria", "partly: LTE assumed 120% of rate A (source has none)"),
    ("Plant-caused violations separated from existing ones, with mitigation", "PSC 24-T-0120 scope",
     "Report s.7, n1_plant_effect.csv, runback.csv", "met (run-back sizes from the reference model only)"),
    ("Dispatch sensitivity", "Plan; PSC 24-T-0120 scope", "Report s.7, s.9 (two dispatches)",
     "partly: N-1 in both tools; stability for the second dispatch in the reference model only"),
    ("P2-P7 events (bus faults, stuck breaker, overlapping outages, common structure)", "TPL-001 Table 1",
     "-", "not covered (no breaker/bus-section data in the test system; N-1-1 is a stretch item)"),
    ("Reactive capability 0.95 pf lagging and leading at the main transformer high side",
     "NYISO Modeling Guidelines s.5", "Report s.6, reactive_check.csv", "met with 20 MVAr capacitor and tap 1.05 (reference model only)"),
    ("Plant steady-state model: equivalent collector, GSU, generator; NYISO bus naming",
     "NYISO Modeling Guidelines", "Data book Plant sheet; RAW files", "met"),
    ("Dynamic models REGCA1/REECA1(REECC1)/REPCA1 with documented parameters",
     "NYISO Modeling Guidelines; WECC guideline", "write_dyr.py, data book",
     "partly: generic WECC defaults; parameter order " + ("checked in PSS/E" if PSS_DYN else "to confirm in PSS/E")),
    ("Model usability: 20 s flat run, fault at POI on SCR 3 and 10 test systems, reactive limit runs",
     "NYISO Modeling Guidelines s.8", "Report s.8", ("partly: flat run and faults at SCR 3 and 10 pass in PSS/E with REPCA1 Kp = 3; some pass marks "
      "broader than NYISO's (report s.8); reactive limit and storage charging runs not made" if PSS_DYN else "reference only; " + PEND)),
    ("Three-phase faults with normal clearing; stable, damped response", "NYSRC Table B-1; TPL-001 R4",
     "Report s.9", ("partly: PSS/E and the reference agree for all 20 runs (proportional dispatch); classical machines only; critical "
      "clearing times from the reference model only" if PSS_DYN else
      "reference only (classical machines); " + PEND)),
    ("Inverter-based resource performance (ride-through, IEEE 2800-2022)", "NYSRC B.5",
     "-", "not covered (generic models; IEEE 2800 conformance needs vendor models)"),
    ("Short-circuit / breaker duty", "PSC 24-T-0120 scope; NYISO (ASPEN)", "-", "not covered (out of scope)"),
    ("Report contents: description, modeling, assumptions, criteria, method, results, mitigation, conclusions",
     "PSC 24-T-0120 scope", "TP-08 report", "met (cost estimates excluded)"),
]

COMMENTS = [
    # (no, location, comment, response, status)
    (1, "Data book / criteria", "Emergency rating of 120% of rate A is an assumption. A real filing would use "
     "the owner's LTE ratings; overloads between 100% and 120% would change classification.",
     "Accepted. Stated in TP-00 and the report. With the proportional dispatch the two plant-caused overloads (134%, "
     "127%) hold for any LTE up to about 127%. The rest depends on it: with the bus 39 dispatch line 2-3 is at 120.1%, "
     "the run-back size follows the LTE, and below about 118% the loss of line 2-25 (line 26-27 at 109.9%, or 117.8% "
     "with the bus 39 dispatch) could become a violation too.", "closed"),
    (2, "Base case", "The swing machine at bus 31 produces about 678 MW against a 646 MW Pmax in the source data.",
     "Accepted; it is the published case's dispatch. Reported in TP-01. The plant's proportional dispatch "
     "does not relieve it: 679.0 MW with the plant against 677.9 MW before.", "closed"),
    (3, "TP-02 / TP-04", "Transformer 6-31 islands the swing bus and is not solved.",
     "Accepted. A real study would move the swing or model the unit's step-up as part of the machine. "
     "Listed as not solved, the same in every case.", "closed"),
    (4, "TP-04 machine outages", "Bus 39 machine (1,000 MW) was excluded from machine outages.",
     "It is the equivalent of the rest of the Eastern Interconnection, not a unit; tripping it does not solve "
     "in any tool. Stated in the data book.", "closed"),
    (5, "TP-04 mitigation", "A run-back on the loss of line 26-27 needs a special protection scheme or an "
     "operating limit; the report should say who would own it and how fast it must act.",
     "Partly answered: report names both options and the re-rating alternative for line 2-25. Arming, timing "
     "and ownership are outside a planning study.", "open"),
    (6, "TP-04 voltage", "Small high voltages at bus 25 (up to 1.070 pu) are new with the plant.",
     "Tested a lower POI schedule (1.04 pu). It removed one and brought the other to 1.0609 pu, below its value "
     "before the plant (1.0642), but pushed the inverters to 0.885 and 0.880 pu after line 26-27 trips and bus 20 just "
     "below 0.94 pu after transformer 20-34 trips, so it was not adopted. "
     "Recommendation: coordinated schedule for machine 37. Not modelled further.", "open"),
    (7, "TP-03", "Reactive capability was checked with the POI held at 1.0 pu. NYISO may ask for the range of "
     "POI voltages in its guideline.", "Accepted as a gap; a sweep of POI voltage 0.95-1.05 pu is a small "
     "addition to contingency.py.", "open"),
    (8, "TP-05 / TP-06", "The reference dynamics use classical machines and a simplified current-source plant. "
     "They set expectations only.", "Agreed. PSS/E with GENCLS and the WECC generic models is the result of "
     "record; " + ("now run" if PSS_DYN else "pending the PSS/E installation") + ".", "open" if not PSS_DYN else "closed"),
    (9, "TP-06", "Faults at bus 26 or 29 cleared by opening line 26-29 are unstable at 5 cycles before the plant "
     "(reference model).", "Pre-existing in the test system. They become stable with the plant only because the "
     "proportional dispatch turns machine 38 down by 30 MW; with the bus 39 dispatch they stay unstable and a bus 25 "
     "fault (line 2-25) also loses synchronism (reference model). That case still has to be run in PSS/E. A real study "
     "would check with detailed machine and exciter models (stretch item).", "open"),
    (10, "Plant data", "Collector and GSU equivalents are assumed, not built from a collector layout.",
     "Accepted for a fictional plant; WECC's equivalencing method is cited.", "closed"),
    (11, "Scope", "No short-circuit, N-1-1, transfer or EMT analysis.",
     "Out of scope by design (ASPEN, TARA, PSCAD). Listed in the report limits and in the consultant scope "
     "below.", "closed"),
]
if PSS_DYN:
    COMMENTS.append(
        (12, "TP-05", "With REPCA1 Kp = 18 the plant fails the 9-cycle POI fault test at SCR 3 in PSS/E: the POI "
         "voltage settles at 0.889 pu.", "Cause found: the voltage control loop is unstable at SCR 3 above a gain of about "
         "7.5. Kp set to 3 for a margin of about 2.5; all tests pass. The POI voltage is held "
         "less tightly (1.000 to 1.110 pu from 1 to 5 s after the bus 26 fault, against 1.021 to 1.092).", "closed"))
    COMMENTS.append(
        (13, "TP-05", "After an SCR 3 fault clears, the POI reaches 1.16 pu and the inverter terminals 1.20 pu. Would the "
         "inverters stay connected?", "Not checked: no overvoltage trip is modelled. SCR 3 is also at the edge of the "
         "REGCA1 model's valid range. Needs vendor protection data and an EMT study.", "open"))

SOW = [
    ("Purpose", "Independent review and completion of the interconnection study of a 200 MW solar-plus-storage "
     "plant at bus 26 of the study network."),
    ("Inputs supplied", "PSS/E RAW/DYR files, data book (TP-00), study report (TP-08), this reviewer's file."),
    ("Task 1", "Confirm the base case and N-1 results in PSS/E with owner ratings (normal and LTE); list "
     "differences above 2% loading or 0.005 pu."),
    ("Task 2", "Short-circuit study in ASPEN OneLiner: fault duty at buses within two buses of the POI with "
     "and without the plant; breaker duty check."),
    ("Task 3", "N-1-1 thermal and voltage analysis in TARA for outage pairs around the POI (PSC 24-T-0120 "
     "scope), with system adjustments between events."),
    ("Task 4", "Stability with detailed machine, exciter and governor models; vendor-specific plant models; "
     "NYISO usability tests; IEEE 2800-2022 ride-through checks (NYSRC B.5)."),
    ("Task 5", "Design of the mitigation: run-back scheme on loss of line 26-27 (arming, timing, failure modes) "
     "versus re-rating line 2-25; planning-grade cost estimate."),
    ("Deliverables", "Report in the PSC 24-T-0120 format, model files, a response to every open comment in "
     "this file."),
    ("Schedule", "Eight weeks from notice to proceed; draft at week 6; review meeting; final at week 8."),
    ("Qualifications", "Planning engineers experienced with NYISO interconnection studies, PSS/E, TARA and "
     "ASPEN; a licensed PE to seal the report."),
]


def md() -> str:
    L = ["# TP-09 Reviewer's file", "", f"_{NOTE}_", "",
         "Written as the reviewing engineer at a public body would write it about a filed study: a checklist "
         "against NYSRC Rule B.1, NERC TPL-001-5.1 Table 1 and NYISO's Modeling Guidelines v1.2, a comment log "
         "with responses, and a one-page scope of work for hiring a consultant.", "",
         "## 1. Checklist", "", "| Requirement | Source | Where answered | Status |", "|---|---|---|---|"]
    L += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in CHECKLIST]
    L += ["", "## 2. Comment log", "", "| No. | Location | Comment | Response | Status |", "|---|---|---|---|---|"]
    L += [f"| {a} | {b} | {c} | {d} | {e} |" for a, b, c, d, e in COMMENTS]
    L += ["", "## 3. Scope of work for a consultant", "", "| Item | Content |", "|---|---|"]
    L += [f"| {a} | {b} |" for a, b in SOW]
    return "\n".join(L) + "\n"


def pdf():
    ss = getSampleStyleSheet()
    P = ParagraphStyle("p", parent=ss["BodyText"], fontSize=9, leading=12)
    C = ParagraphStyle("c", parent=P, fontSize=7.5, leading=9.2)

    def tbl(h, rows, w):
        data = [[Paragraph(f"<b>{x}</b>", C) for x in h]] + [[Paragraph(str(x), C) for x in r] for r in rows]
        t = Table(data, colWidths=[x * inch for x in w], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dce9f9")),
                               ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#b0b0b0")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t

    s = [Paragraph("TP-09 Reviewer's file", ss["Title"]), Paragraph(f"<b>{NOTE}</b>", P),
         Paragraph("Checklist against NYSRC Rule B.1, NERC TPL-001-5.1 Table 1 and NYISO's Modeling Guidelines "
                   "v1.2; comment log with responses; one-page scope of work for a consultant.", P),
         Paragraph("1. Checklist", ss["Heading2"]),
         tbl(["Requirement", "Source", "Where answered", "Status"], CHECKLIST, [2.6, 1.3, 1.4, 1.7]),
         Paragraph("2. Comment log", ss["Heading2"]),
         tbl(["No.", "Location", "Comment", "Response", "Status"], COMMENTS, [0.35, 1.0, 2.5, 2.6, 0.55]),
         Paragraph("3. Scope of work for a consultant", ss["Heading2"]),
         tbl(["Item", "Content"], SOW, [1.2, 5.8])]

    def foot(c, d):
        c.saveState()
        c.setFont("Helvetica", 7)
        c.drawString(0.75 * inch, 0.5 * inch, NOTE)
        c.drawRightString(7.75 * inch, 0.5 * inch, f"TP-09 | page {d.page}")
        c.restoreState()
    doc = SimpleDocTemplate(str(OUT / "TP-09_reviewers_file.pdf"), pagesize=letter, leftMargin=0.75 * inch,
                            rightMargin=0.75 * inch, topMargin=0.7 * inch, bottomMargin=0.8 * inch,
                            title="TP-09 Reviewer's file", author="K. Fahrier")
    doc.build(s, onFirstPage=foot, onLaterPages=foot)


def main() -> int:
    OUT.mkdir(exist_ok=True)
    (OUT / "TP-09_reviewers_file.md").write_text(md())
    pdf()
    print(OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
