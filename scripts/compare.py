"""Set PSS/E results beside the reference results, and write the TP-01 memo.

Writes results/comparison_n1.csv (when results/psse/ exists) and
docs/TP-01_validation_memo.md.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "results" / "reference"
PSS = ROOT / "results" / "psse"
TAGS = {"pre": "pre-plant", "post": "plant, proportional", "post_bus39": "plant, bus 39"}


def rd(p):
    return list(csv.DictReader(open(p))) if Path(p).exists() else []


def n1_compare():
    ref = {(r["case"], r["contingency"]): r for r in rd(REF / "n1_summary.csv")}
    rows = []
    for r in rd(PSS / "n1_summary.csv"):
        case = TAGS.get(r["case"], r["case"])
        ctg = r["contingency"]
        # PSS/E names machines "G 30"; the reference adds the machine's name
        match = ref.get((case, ctg)) or next((v for (c, k), v in ref.items()
                                              if c == case and k.startswith(ctg + " ")), None)
        if not match:
            continue
        d = lambda a, b: (round(float(a) - float(b), 4) if a not in ("", None) and b not in ("", None)
                          else "")
        rows.append(dict(case=case, contingency=ctg,
                         max_pct_psse=r.get("max_pct", ""), max_pct_ref=match["max_pct"],
                         d_pct=d(r.get("max_pct"), match["max_pct"]),
                         branch_psse=r.get("max_branch", ""), branch_ref=match["max_branch"],
                         vmin_psse=r.get("vmin", ""), vmin_ref=match["vmin"],
                         d_vmin=d(r.get("vmin"), match["vmin"])))
    if rows:
        with open(ROOT / "results" / "comparison_n1.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return rows


def memo(cmp_rows):
    val = rd(ROOT / "results" / "validation_summary.csv")
    L = ["# TP-01 Base case and validation memo", "",
         "_Portfolio study of a public test system and a fictional plant. Not a study of any real project._", "",
         "**Purpose.** Show that the 39-bus base case used in every study solves to the same answer in "
         "independent tools before any contingency is run (plan gate, end of week 3: bus voltages within "
         "0.001 pu, losses within 0.5 MW, or an explained gap).", "",
         "**Cases compared.** This study's Newton-Raphson power flow (scripts/powerflow.py) on MATPOWER "
         "case39; pandapower's own copy of case39; the solution stored in the MATPOWER file; PSS/E once run.", "",
         "| Comparison | max dV (pu) | max d-angle (deg) | losses, ref (MW) | losses, other (MW) | gate |",
         "|---|---|---|---|---|---|"]
    for v in val:
        L.append(f"| {v['comparison']} | {v['max_dv_pu']} | {v['max_dangle_deg']} | {v['loss_ref_mw']} | "
                 f"{v['loss_other_mw'] or '-'} | {'pass' if v['gate_pass'] == 'True' else 'FAIL'} |")
    if not any("PSS/E" in v["comparison"] for v in val):
        L.append("| reference vs PSS/E | pending | | | | |")
    L += ["", "**Explained difference.** The MATPOWER file's stored solution has machine 37 at Qg = -1.37 MVAr, "
          "below its Qmin of 0. With reactive limits enforced, machine 37 is held at Qmin and bus voltages move by "
          "up to 0.0005 pu; the swing machine at bus 31 produces 677.86 MW against 677.87 MW in the file. The "
          "file also notes that the swing machine's 677.9 MW exceeds its 646 MW Pmax; the study keeps the file's "
          "dispatch and reports this.", "",
          "**Base case.** Load 6,254.2 MW; losses 43.63 MW; swing machine (bus 31) 677.9 MW; machine 37 at its "
          "reactive limit. One-line diagram: results/figures/oneline.png. Bus, branch and machine tables: "
          "results/reference/pre_*.csv.", ""]
    if cmp_rows:
        worst = max(cmp_rows, key=lambda r: abs(r["d_pct"]) if r["d_pct"] != "" else 0)
        L += [f"**N-1 comparison with PSS/E.** {len(cmp_rows)} contingencies matched; the largest difference in "
              f"worst branch loading is {worst['d_pct']} points ({worst['contingency']}, {worst['case']}). "
              "Table: results/comparison_n1.csv.", ""]
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "TP-01_validation_memo.md").write_text("\n".join(L) + "\n")


def main() -> int:
    rows = n1_compare()
    memo(rows)
    print(f"{len(rows)} PSS/E rows compared" if rows else "no PSS/E results yet; memo written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
