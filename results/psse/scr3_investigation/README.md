# SCR 3 recovery failure: sensitivity study

**SENSITIVITY STUDY ONLY. The study still used `Kp` = 18 when this was run.** Every change below was made in memory
or on a scratch copy. Portfolio study of a public test system and a fictional plant. Not a study of any real project.

PSS/E Xplore 36.7.1, Python 3.14.6. Event: 9-cycle three-phase fault at the POI (bus 26), nothing tripped, 20 s.

## Answer

**Cause: the plant controller's voltage gain is too high for this grid.** REPCA1 `Kp` = 18 makes the plant's voltage
control unstable at SCR 3. The stuck low-voltage state is real, but it is where the unstable plant ends up, not why.

**It is a tuning error, not a hard grid limit.** With `Kp` at 7 or lower and nothing else changed, the same plant on
the same grid returns to its starting point: 0.964 pu and 202.9 MW (203.3 MW before).

**Recommended: REPCA1 `Kp` 18 -> 3 on both plant controllers.** Adopted for the study on 2026-12-22.

## Evidence

1. **No fault is needed.** A 1 MVAr reactor on the POI for 0.1 s moves the SCR 3 plant off its operating point for
   good at `Kp` 18, 12 and 9. At 8 it keeps oscillating. At 7.5 and below it returns. At SCR 10 it returns at every
   gain tried, 18 included. Halving the time step gives the same verdicts at 18, 8, 7 and 3.
   (`kp_small_disturbance.csv`)
   The 20 s flat run cannot show this: it starts exactly at equilibrium and nothing disturbs it.
2. **The controls do lock in the dip state.** Inverter terminals spike to 1.20 pu after clearing, swing, and from
   about 1.5 s stay at 0.888 pu (solar) and 0.883 pu (storage), below `Vdip` = 0.9. The active power order (solar
   0.862 pu) and the base reactive current (-0.140 pu) then stay constant to 20 s: frozen. (`trace_scr3.csv`)
3. **Releasing the lock does not cure it.** Lowering `Vdip` to 0.8 at 6 s unlocks the controls, but the voltage swings
   and does not settle; with `Vdip` back at 0.9 at 10 s the plant locks again, at 0.881 pu. (`release_scr3.csv`)

The dip flag in the traces is computed from terminal voltage against 0.9 and 1.1 pu; the model does not output it.

## One change at a time

"Full recovery" needs the POI voltage at or above 0.9 pu for good within 5 s, a return to within 0.01 pu and 5% of the
starting voltage and power, and no oscillation. The study's own test checks only the voltage, so it would pass some
cases below that lose half the plant. All values: `sensitivity.csv`.

| Change | Why this value | SCR 3: POI pu, plant MW at 20 s | SCR 10 | Flat run, MW |
|---|---|---|---|---|
| none | study setting | 0.889, 191.8: stuck | full recovery | 0.0023 |
| `Vup` 1.2 | WECC range 1.1-1.3 | 0.926, 101.6: half the power lost | full recovery | 0.0023 |
| `Vdip` 0.88 | WECC range 0-0.9 | 0.875, 201.9: stuck | full recovery | 0.0023 |
| `Vdip` 0.85, 0.80, 0.50 | WECC range; 0.50 is WECC's example | keeps oscillating, 0.14 pu | full recovery | 0.0023 |
| `Kqv` 0 | EPRI: disables the injection | 1.119, 50.8: power lost | power lost | 0.0023 |
| `Kqv` 1 | half the WECC value of 2 | 0.921, 93.2: power lost | full recovery | 0.0023 |
| `Kqv` 4 | double the WECC value | keeps oscillating | full recovery | 0.0023 |
| `dbd1`/`dbd2` -/+0.10 | limit of the WECC range | 0.913, 97.9: power lost | full recovery | 0.0023 |
| `Rrpwr` 1.4 | Model Library example | 0.852, 206.8: stuck | full recovery | 0.0023 |
| `Volim` 1.3 | diagnostic only | 0.891, 189.3: stuck | full recovery | 0.0023 |
| `Vfrz` 0.7, 0.9 | WECC range 0-0.9 | 0.889, 191.8: no effect | full recovery | 0.0023 |
| Plant `Ki` 1, 0 | diagnostic only | 0.889, 191.8: no effect | full recovery | 0.0023 |
| Plant `Kc` 0.05 | diagnostic only | 0.889, 190.2: stuck | full recovery | 0.0023 |
| Terminal voltage 1.03 | diagnostic only | 0.883, 202.2: stuck | full recovery | not affected |
| Terminal voltage 1.05 | diagnostic only | 1.041 (0.999 before): stuck high | full recovery | not affected |
| Main transformer tap 1.05 | the tap the study selected | 0.925 (0.995 before), 190.5 | full recovery | not affected |
| 20 MVAr collector capacitor | the study's design | 0.893, 194.5: stuck | full recovery | not affected |
| **Plant `Kp` 12, 9** | gain scan | 0.884, 0.889: stuck | full recovery | 0.0023 |
| **Plant `Kp` 7, 6, 5, 4, 3, 2, 1** | gain scan | **0.964, 202.9: full recovery** | full recovery | 0.0023 |

"Not affected": the change exists only in the small test system, so the 39-bus flat run is the same.

## Why 3

- 18 is the value in the WECC guidelines' example record and the Model Library's example column. The WECC parameter
  table gives no typical value, and EPRI's guide leaves it to the manufacturer: it is meant to be tuned per plant.
- The stability limit at SCR 3 is between 7.5 and 8. Keeping a gain margin of at least 2 (6 dB, common control
  practice) means 3.75 or less. 3 gives a margin of about 2.5. It was chosen from the margin, not from the pass mark.
- **39-bus system:** with `Kp` = 3 all ten plant fault cases stay stable, with angle spreads within 2 degrees of the
  present ones (`kp_39bus_faults.csv`).
- **The cost is looser voltage control.** After the bus 26 fault cleared by opening 26-27, the POI swings between 1.000
  and 1.110 pu from 1 to 5 s with `Kp` = 3, and between 1.021 and 1.092 with 18 (1.053 before the fault).

## Limits

- REGCA1 has no phase-locked loop. EPRI's guide considers this model type adequate for SCR above about 3 to 4, and
  WECC suggests EMT studies below about 2 to 3. SCR 3 is at the edge, so a pass here does not prove a real plant works.
- Solar and storage each have a plant controller regulating the same bus, so their gains add. WECC's guideline prefers
  one master controller for this layout. Not tested here.
- The flat run should be paired with a small-disturbance test; on its own it missed this.

## Sources

PSS/E 36.7.1 Model Library (REGCA1, REECA1, REECC1, REPCA1);
[EPRI 3002027129](https://restservice.epri.com/publicdownload/000000003002027129/0/Product);
[WECC IBR guideline](https://www.wecc.org/sites/default/files/documents/meeting/2026/IBR%20Power%20Plant%20Modeling%20and%20Validation%20Guideline.pdf);
[WECC solar PV guideline](https://www.wecc.org/sites/default/files/documents/meeting/2024/Solar%20PV%20Plant%20Modeling%20and%20Validation%20Guidline.pdf).

## Files

`trace_scr3.csv`, `trace_scr10.csv`: present settings. `trace_kp3_scr3.csv`, `trace_kp3_scr10.csv`: `Kp` = 3.
Traces hold voltage, P, Q, current states (IP, IQ), commands (storage only; the solar model does not output them),
controller states and the dip flag. P and Q are on 100 MVA; currents are on each inverter's base.
`scripts/`: `scr3.py` (groups `mechanism`, `a`, `b`), `scr3b.py` (`kpfault`), `scr3c.py` (`nudge`, `sys39`). Each takes
`<repo> <scratch folder> <output folder> <group>`. `sensitivity.csv` merges groups a, b and kpfault and adds the
outcome columns.
