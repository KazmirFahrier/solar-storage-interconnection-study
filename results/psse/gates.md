# PSS/E run: gates and findings

_Portfolio study of a public test system and a fictional plant. Not a study of any real project._

PSS/E Xplore 36.7.1 (50-bus limit), Python 3.14.6 x64, Windows 10. Run 2026-12-21.

The study uses REPCA1 `Kp` = 3 on both plant controllers. The runs with the earlier value of 18 are in commit
`460da4b`. All dynamics were rerun; power flow and N-1 do not depend on `Kp` and were not. In `run_log.txt`
the last block is the `Kp` = 3 run.

| Check | Limit | Result | Status |
|---|---|---|---|
| Base case, largest bus voltage difference from the reference | 0.001 pu | 0.00001 pu | pass |
| Base case, losses against the reference (43.63 MW) | 0.5 MW | 43.63 MW, difference under 0.01 MW | pass |
| 20 s flat run before the plant, largest change of any machine | 0.1 MW | 0.0017 MW | pass |
| 20 s flat run with the plant, largest change of any machine | 0.1 MW | 0.0023 MW | pass |
| POI fault, SCR 3, test system | see below | 0.964 pu and 202.9 MW at 20 s | pass |
| POI fault, SCR 10, test system | see below | 0.990 pu and 202.9 MW | pass |
| POI fault, SCR 3, selected plant design | see below | 0.999 pu and 202.9 MW | pass |
| POI fault, SCR 10, selected plant design | see below | 1.008 pu and 202.9 MW | pass |
| 1 MVAr for 0.1 s, SCR 3 and 10, both designs (4 runs) | see below | all return to the starting point | pass |

- **POI fault:** 9 cycles, nothing tripped. Pass needs the POI voltage back to 0.9 pu for good within 5 s, plant power
  within 5% of its pre-fault 203.3 MW at 20 s, and no more than 0.005 pu of swing in the last 2 s.
- **1 MVAr for 0.1 s:** pass needs a return to within 0.002 pu and 2 MW of the start, and under 0.001 pu of swing.
- **Selected plant design:** main transformer tap 1.05 and the 20 MVAr collector capacitor in service (TP-03). The
  original test system has tap 1.00 and no capacitor.
- **The tests can fail:** at `Kp` = 18 the fault and 1 MVAr tests both fail at SCR 3 with either design, and pass at SCR 10.

N-1: 181 rows (three cases, base case included) match the reference in convergence and islanding. Largest
differences: 0.1 point of loading and 0.0007 pu in lowest voltage. The same 218 violations are found.

Stability: all 20 fault runs give the same stable/unstable verdict as the reference. Before the plant, the faults
at buses 26 and 29 cleared by opening 26-29 are unstable; with the plant and the proportional dispatch they are stable.
The reference model shows that this comes from machine 38 being turned down to make room for the plant, not from the
plant (`../reference/stability_dispatch.csv`). The bus 39 dispatch has not been run in PSS/E dynamics.

## SCR 3 recovery: cause and change

With `Kp` = 18, the WECC example value, the plant's voltage control is unstable at SCR 3: after the fault the POI
settled at 0.889 pu with 191.8 MW, and even 1 MVAr for 0.1 s moved it off its operating point for good. The limit is
between 7.5 and 8. `Kp` = 3 keeps a gain margin of about 2.5. Evidence: `scr3_investigation/README.md`.

**Cost: looser voltage control.** After the bus 26 fault cleared by opening 26-27, the POI swings between 1.000 and
1.110 pu from 1 to 5 s, against 1.021 to 1.092 pu with `Kp` = 18 (1.053 pu before the fault). The swing does not die out,
because the classical machines have no damping, so the values at one instant (1.094 and 1.067 pu at 5 s) do not measure a
recovery time.

**Validity limit.** REGCA1 has no phase-locked loop. EPRI considers this model type adequate above an SCR of about 3 to
4, and WECC suggests EMT studies below about 2 to 3. SCR 3 is at the edge, so these passes do not prove that a real plant
would work there.

**Short overvoltage.** Just after clearing, the POI at SCR 3 reaches 1.126 pu (test system) and 1.162 pu (selected
design), above 1.1 pu for 2 to 3 cycles. The inverter terminals reach 1.20 pu. No overvoltage trip is modelled, so
this was not checked against protection settings.

## Changes needed to run

- Inverters are flagged as renewable machines in the RAW files (WMOD = 1); with 0 PSS/E does not attach their models.
- Storage uses REECC1; REECCU1 is not in the 36.7.1 Model Library. State-of-charge values are assumptions.
- REECA1 CON J+21 is Vbias: set to 0 (was 1.0; not used with the present flags).
- Script fixes: PSS/E folder and Python version, transformer call, one channel call per machine, clearing channels
  between runs, islanding, governor pickup, plant branch names, error checks.
- REPCA1 `Kp` 18 -> 3 on both plant controllers.
