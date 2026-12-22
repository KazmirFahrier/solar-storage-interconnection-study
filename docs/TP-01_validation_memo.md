# TP-01 Base case and validation memo

_Portfolio study of a public test system and a fictional plant. Not a study of any real project._

**Purpose.** Show that the 39-bus base case used in every study solves to the same answer in independent tools before any contingency is run (plan gate, end of week 3: bus voltages within 0.001 pu, losses within 0.5 MW, or an explained gap).

**Cases compared.** This study's Newton-Raphson power flow (scripts/powerflow.py) on MATPOWER case39; pandapower's own copy of case39; the solution stored in the MATPOWER file; PSS/E Xplore.

| Comparison | max dV (pu) | max d-angle (deg) | losses, ref (MW) | losses, other (MW) | gate |
|---|---|---|---|---|---|
| reference vs pandapower | 0.0 | 0.0 | 43.628 | 43.628 | pass |
| reference vs MATPOWER file (no Q limits) | 0.00053 | 0.0089 | 43.628 | - | pass |
| reference vs PSS/E | 1e-05 | 0.0 | 43.628 | 43.63 | pass |

**Explained difference.** The MATPOWER file's stored solution has machine 37 at Qg = -1.37 MVAr, below its Qmin of 0. With reactive limits enforced, machine 37 is held at Qmin and bus voltages move by up to 0.0005 pu; the swing machine at bus 31 produces 677.86 MW against 677.87 MW in the file. The file also notes that the swing machine's 677.9 MW exceeds its 646 MW Pmax; the study keeps the file's dispatch and reports this.

**Base case.** Load 6,254.2 MW; losses 43.63 MW; swing machine (bus 31) 677.9 MW; machine 37 at its reactive limit. One-line diagram: results/figures/oneline.png. Bus, branch and machine tables: results/reference/pre_*.csv.

**N-1 comparison with PSS/E.** 181 contingencies matched; the largest difference in worst branch loading is -0.1 points (G 888004, plant, proportional). Table: results/comparison_n1.csv.

