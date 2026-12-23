# PSS/E runbook

How the PSS/E part of the study is run. The VM-specific steps (push, scheduled task as user `a`) are in the
private VM handbook, page `docs/psse.md`.

## Before the first run (plan's "checks before starting")

1. Install PSS/E Xplore (Siemens academic trial; the owner registers and accepts the evaluation agreement).
2. Record the PSS/E version and the Python version(s) it supports. PSS/E is 64-bit x86; on Windows 11 on Arm it runs
   under x64 emulation, and **its Python must be the x64 build**, because an Arm64 Python cannot load PSS/E's x64 DLLs.
3. List the size limits (File > File information > number of system components) and confirm the 45-bus,
   15-transformer, 12-machine plant case fits.
4. Open the Model Library manual and check:
   - the ICON/CON order of REGCA1, REECA1 and REPCA1 against `scripts/write_dyr.py`;
   - that REECCU1 exists. **Checked in 36.7.1: it does not.** The library's battery electrical control model is
     REECC1, so storage uses REECC1 (5 ICONs, 45 CONs). Shared parameters keep the REECA1 values; T = 200 MWh /
     56 MVA = 12,857 s; SOCini 1.0, SOCmax 1.0 and SOCmin 0.1 are assumptions (the manual's example values);
   - how GENCLS reads X'd (machine source reactance ZX in the RAW file is assumed).
5. Load and run the sample case savnw with its dynamic data, to confirm dynamics work in this copy (a 2017 forum
   thread reports a dyr file failing to load in Xplore 34).
6. Check the psspy calls in `scripts/psse/*.py` against the API manual of the installed version (branch_chng_3,
   two_winding_chng_6, machine_chng_3, conl, dyre_new, strt_2, dist_bus_fault). Fix and commit what differs.

## Runs

```bat
cd <study folder>
python scripts\psse\run_studies.py .     :: TP-01..TP-04: base cases, N-1 by explicit loop, tables
python scripts\psse\run_dynamics.py .    :: TP-05, TP-06: flat runs, faults, usability tests
```

Outputs go to `results\psse\` with `run_log.txt` (PSS/E and Python versions). On the Mac:
`./make_all.sh` then fills the PSS/E columns in the TP-01 memo, `results/comparison_n1.csv`, the report and the
reviewer's file.

## Gates (from the plan)

- Base case: PSS/E within 0.001 pu of the reference and 0.5 MW in losses, or the gap explained.
- Flat run: 20 s with every machine within 0.1 MW.

Results of the 36.7.1 run, including the SCR 3 test that failed with `Kp` = 18 and passes with
`Kp` = 3: `results/psse/gates.md`.
