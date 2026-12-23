# Solar-plus-storage interconnection study (PSS/E, IEEE 39-bus)

Interconnection study of a fictional 200 MW solar-plus-storage plant (about 150 MW solar, 50 MW / 200 MWh
storage) at 345 kV bus 26 of the public IEEE 39-bus New England test system: power flow, N-1 contingency
analysis, reactive capability, model usability tests and stability. The plant model and the model tests follow
NYISO's Modeling Guidelines for Interconnection Data (v1.2); several pass marks are broader than NYISO's and are
compared in report section 8. The criteria follow NYSRC's Reliability Rules (v48, Rule B.1) and NERC TPL-001-5.1. The
report's structure follows the system impact study scope filed in PSC Case 24-T-0120, which is National Grid's case for
underground 345 kV lines to the Micron site at Clay, not a solar project. Every study is a Python script. The base
case, the N-1 screens, the flat runs, the fault runs at 5-cycle clearing and the POI fault tests ran in PSS/E Xplore
and in an independent reference model. The reactive capability table, the run-back sizes, the critical clearing times
and the stability dispatch check have run in the reference model only.

> **Portfolio study of a public test system and a fictional plant. Not a study of any real project.** Self-directed
> study work by K. Fahrier. It is not engineering experience and nobody sealed it. TARA, ASPEN and PSCAD, which New
> York studies also use, are not covered.

**Status (2026-12-22):** the studies have run in PSS/E Xplore 36.7.1 and agree with the reference model. The
plant voltage controller gain was lowered (REPCA1 `Kp` 18 to 3) after a weak-grid test failed; all model tests now pass. See
[results/psse/gates.md](results/psse/gates.md).

## Deliverables

| ID | Deliverable | File |
|---|---|---|
| TP-00 | Data book: every bus, branch, machine and plant value with its source; criteria; change log | [data/TP-00_data_book.xlsx](data/TP-00_data_book.xlsx) |
| TP-01 | Base case and validation memo, one-line diagram | [docs/TP-01_validation_memo.md](docs/TP-01_validation_memo.md), [one-line](results/figures/oneline.png) |
| TP-02 | N-0 / N-1 before the plant | report section 5; [results/reference/n1_summary.csv](results/reference/n1_summary.csv) |
| TP-03 | Plant model and reactive capability | report section 6; [reactive_check.csv](results/reference/reactive_check.csv) |
| TP-04 | N-1 with the plant, plant-caused violations, run-back | report section 7; [n1_plant_effect.csv](results/reference/n1_plant_effect.csv), [runback.csv](results/reference/runback.csv) |
| TP-05 | Model usability tests (flat run, POI fault on SCR 3 and 10) | report section 8; [usability_tests.csv](results/reference/usability_tests.csv) |
| TP-06 | Stability: faults near the POI, critical clearing times, dispatch check | report section 9; [stability_faults.csv](results/reference/stability_faults.csv), [stability_dispatch.csv](results/reference/stability_dispatch.csv) |
| TP-07 | Automation: scripts and run log | [scripts/](scripts/), [make_all.sh](make_all.sh) |
| TP-08 | Study report (PDF) | [report/TP-08_study_report.pdf](report/TP-08_study_report.pdf) |
| TP-09 | Reviewer's file: NYSRC/TPL-001/NYISO checklist, comment log, consultant scope | [review/TP-09_reviewers_file.pdf](review/TP-09_reviewers_file.pdf) |
| TP-10 | This repository and summary | README.md |

## Key results

- **Base case validated.** Losses 43.63 MW, swing machine 677.9 MW, 6,254 MW of load. The study's own power flow
  and pandapower agree exactly, and PSS/E is within 0.00001 pu and 0.01 MW (gate: 0.001 pu and 0.5 MW).
- **Before the plant:** 11 of 46 single-branch outages load a branch above rate A, 2 above the 120% emergency
  limit (6-11 with 13-14 out at 134%; 23-24 with 21-22 out at 162%). Transformer 6-31 islands the swing machine. Lowest
  voltage 0.937 pu at bus 15 with line 15-16 out.
- **With the plant at 200 MW:** losing line 26-27 loads line 2-25 to 134% and line 2-3 to 127% of rate A, the only
  thermal violations the plant causes at the assumed 120% emergency rating. A run-back to 100 MW on that outage clears
  both (70 MW if the dispatch reduction is taken at bus 39; both sizes are from the reference model only); re-rating line
  2-25 is the alternative. Losing line 2-25 instead loads line 26-27 to 110% (118% with the bus 39 dispatch), so below an
  emergency rating of about 118% that outage could become a violation too.
- **Reactive capability (reference model only):** at full output the inverters deliver only 54 MVAr at the main
  transformer high side against 65 MVAr for 0.95 pf lagging. Main transformer tap 1.05 plus a 20 MVAr switched capacitor
  (2 x 10 MVAr) at the collector bus meets 0.95 pf both ways with inverter terminals inside 0.90-1.10 pu.
- **Stability (classical machines):** flat runs hold every machine within 0.04 MW over 20 s. With 5-cycle normal
  clearing and the proportional dispatch, faults at buses 26 and 29 cleared by opening line 26-29 are unstable before
  the plant and stable with it, with less than one cycle of margin for the bus 29 fault. Of the critical clearing times
  (reference model only), one falls (bus 2 fault, line 2-25: 10.0 to 9.7 cycles), one does not change in the 3 s search
  (bus 25 fault, line 2-25: 7.7) and eight rise.
- **That gain comes from the dispatch, not from the plant.** The proportional dispatch turns machine 38 down from 830 to
  800 MW; doing that without the plant makes the same two faults stable. With the 200 MW taken off bus 39 instead, both
  stay unstable and a third fault (bus 25, line 2-25) loses synchronism at 4.5 s. This check is from the reference
  model only and still has to be run in PSS/E.

- **PSS/E against the reference:** all 181 N-1 rows match in convergence, within 0.1 point of loading and 0.0007 pu;
  all 20 fault runs (proportional dispatch) give the same stable or unstable verdict; the 20 s flat runs hold every
  machine within 0.0023 MW.
- **Weak-grid test, found and fixed:** with the WECC example gain (`Kp` = 18) the plant did not recover from a POI fault at
  SCR 3; its voltage control was unstable. With `Kp` = 3 the fault and small-disturbance tests pass at SCR 3 and 10. The
  cost is looser voltage control. See [the investigation](results/psse/scr3_investigation/README.md).
- **Still open:** a short overvoltage after an SCR 3 fault (POI 1.16 pu, inverter terminals 1.20 pu) was not checked
  against inverter protection, and a site that weak needs an EMT study.

## How to run

```bash
python3 -m venv .venv && .venv/bin/pip install numpy pandas pandapower matplotlib openpyxl reportlab pillow
./make_all.sh .venv/bin/python
```

PSS/E part, in Windows with PSS/E Xplore and the Python it supports (see [docs/psse_runbook.md](docs/psse_runbook.md)):

```bat
python scripts\psse\run_studies.py .
python scripts\psse\run_dynamics.py .
```

then copy `results\psse\` back and run `make_all.sh` again.

## Layout

```
data/      source data (MATPOWER case39, machine data), PSS/E RAW/DYR files, TP-00 data book
scripts/   model.py (single source), powerflow.py, contingency.py, dynamics.py, validate.py,
           write_raw.py, write_dyr.py, figures.py, databook.py, compare.py, build_report.py, build_review.py
scripts/psse/  run_studies.py, run_dynamics.py (PSS/E Python API)
results/   reference/ and psse/ tables, figures/
docs/      TP-01 memo, PSS/E runbook
report/    TP-08 study report
review/    TP-09 reviewer's file
```

## Sources

MATPOWER case39 (R. D. Zimmerman et al., data from Athay et al. 1979 and Pai 1989); machine H and X'd from Pai (1989)
as tabulated in the ANDES `ieee39_full` case; WECC *Solar Photovoltaic Power Plant Modeling and Validation Guideline*
(2019); NYISO *Modeling Guidelines for NYISO Interconnection Data* v1.2 (2026); NYSRC *Reliability Rules &
Compliance Manual* v48 (2026); NERC TPL-001-5.1; PSC Case 24-T-0120 system impact study scopes
(National Grid, 345 kV underground lines; used for the report structure only). Siemens manuals and sample cases are not
included.
