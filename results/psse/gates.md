# PSS/E run: gates and findings

_Portfolio study of a public test system and a fictional plant. Not a study of any real project._

PSS/E Xplore 36.7.1 (50-bus limit), Python 3.14.6 x64, Windows 10. Run 2026-12-21.

| Check | Limit | Result | Status |
|---|---|---|---|
| Base case, largest bus voltage difference from the reference | 0.001 pu | 0.00001 pu | pass |
| Base case, losses against the reference (43.63 MW) | 0.5 MW | 43.63 MW, difference under 0.01 MW | pass |
| 20 s flat run before the plant, largest change of any machine | 0.1 MW | 0.0017 MW | pass |
| 20 s flat run with the plant, largest change of any machine | 0.1 MW | 0.0023 MW | pass |
| POI fault, 9 cycles, SCR 10: POI voltage back to 0.9 pu and staying there | 5 s | at clearing; 0.990 pu at 20 s | pass |
| POI fault, 9 cycles, SCR 3: POI voltage back to 0.9 pu and staying there | 5 s | never; settles at 0.889 pu | **FAIL** |

N-1: 181 rows (three cases, base case included) match the reference in convergence and islanding. Largest
differences: 0.1 point of loading and 0.0007 pu in lowest voltage. The same 218 violations are found.

Stability: all 20 fault runs give the same stable/unstable verdict as the reference. Before the plant, the faults
at buses 26 and 29 cleared by opening 26-29 are unstable; with the plant they are stable.

## Open: SCR 3 recovery

After the fault clears the POI voltage spikes to 1.13 pu, then settles at 0.889 pu with the plant at 191.8 MW
(203.3 MW before). It holds there for the rest of the run. The simplified reference model does not show this.
Likely cause, not confirmed: both inverter terminals settle at about 0.88 pu, below Vdip = 0.9 in REECA1 and REECC1,
so the controls stay in their voltage-dip state. Parameters were not changed to make the test pass.

The first draft of the script reported a pass, because it accepted the brief spike as recovery. The test now needs
the voltage to stay at or above 0.9 pu. The reference test in
scripts/dynamics.py now uses the same rule and still passes, because its plant model is simplified.

## Changes needed to run

- Inverters are flagged as renewable machines in the RAW files (WMOD = 1); with 0 PSS/E does not attach their models.
- Storage uses REECC1; REECCU1 is not in the 36.7.1 Model Library. State-of-charge values are assumptions.
- REECA1 CON J+21 is Vbias: set to 0 (was 1.0; not used with the present flags).
- Script fixes: PSS/E folder and Python version, transformer call, one channel call per machine, clearing channels
  between runs, islanding, governor pickup, plant branch names, error checks.
