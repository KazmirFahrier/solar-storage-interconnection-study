"""Write the dynamic data (PSS/E DYR) for the study cases (TP-00, TP-05, TP-06).

Synchronous machines: GENCLS with H from data/source/case39_machines.csv (D = 0).
Their X'd goes into the RAW file as the machine source reactance (ZX), which is
where GENCLS reads it.

Plant: REGCA1 + REECA1 + REPCA1 for solar; REGCA1 + REECC1 + REPCA1 for
storage (the NYISO guideline calls the storage model REECCU1). Starting parameters follow the WECC
Solar PV Plant Modeling and Validation Guideline (2019) default set, which the
guideline calls test values, not data for any plant. Each value carries its
basis below.

Checked against the PSS/E 36.7.1 Model Library: the ICON and CON order of
REGCA1, REECA1, REPCA1 and GENCLS matches. REECCU1 is not in that library; its
battery electrical control model is REECC1, which has 5 ICONs (no PFLAG) and its
own CON list, so storage uses REECC1.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

from model import POI, SOLAR, STORAGE

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "psse"

MACH = {}
with open(ROOT / "data" / "source" / "case39_machines.csv") as fh:
    for r in csv.DictReader(fh):
        MACH[int(r["bus"])] = (float(r["H_s_on_100MVA"]), float(r["Xd_prime_pu_on_100MVA"]),
                               float(r["D"]))

# REGCA1 CONs (WECC 2019 defaults)
REGCA1 = dict(Tg=0.02, Rrpwr=10.0, Brkpt=0.9, Zerox=0.4, Lvpl1=1.22, Volim=1.2,
              Lvpnt1=0.8, Lvpnt0=0.4, Iolim=-1.3, Tfltr=0.02, Khv=0.7, Iqrmax=99.0,
              Iqrmin=-99.0, Accel=0.7)
REGCA1_ICON = dict(Lvplsw=1)


def reeca1(qmax_pu: float, pmin: float) -> tuple[dict, dict]:
    icon = dict(VREG=0, PFFLAG=0, VFLAG=0, QFLAG=0, PFLAG=0, PQFLAG=0)
    con = dict(Vdip=0.9, Vup=1.1, Trv=0.02, dbd1=-0.05, dbd2=0.05, Kqv=2.0,
               Iqh1=1.05, Iql1=-1.05, Vref0=0.0, Iqfrz=0.0, Thld=0.0, Thld2=0.0,
               Tp=0.02, QMax=qmax_pu, QMin=-qmax_pu, VMAX=1.1, VMIN=0.9,
               Kqp=0.0, Kqi=0.1, Kvp=0.0, Kvi=40.0, Vbias=0.0, Tiq=0.02,
               dPmax=99.0, dPmin=-99.0, PMAX=1.0, PMIN=pmin, Imax=1.1, Tpord=0.02,
               Vq1=0.0, Iq1=1.1, Vq2=0.5, Iq2=1.1, Vq3=0.9, Iq3=1.1, Vq4=1.1, Iq4=1.1,
               Vp1=0.0, Ip1=1.1, Vp2=0.5, Ip2=1.1, Vp3=0.9, Ip3=1.1, Vp4=1.1, Ip4=1.1)
    return icon, con


STORAGE_MWH = 200.0        # plan: ~50 MW / 200 MWh


def reecc1(qmax_pu: float, pmin: float, mbase: float) -> tuple[dict, dict]:
    """Battery control: the REECA1 values where the parameter exists in REECC1."""
    icon, a = reeca1(qmax_pu, pmin)
    icon.pop("PFLAG")
    for k in ("Iqfrz", "Thld", "Thld2", "Vbias"):
        a.pop(k)
    # T: seconds to empty the battery at 1 pu (MBASE), from the plan's 200 MWh.
    # ASSUMPTION: the study gives no state of charge, so SOCini, SOCmax and SOCmin
    # are the example values in the PSS/E 36.7.1 Model Library.
    a.update(T=STORAGE_MWH / mbase * 3600.0, SOCini=1.0, SOCmax=1.0, SOCmin=0.1)
    return icon, a


def repca1(qmax_pu: float, pmin: float) -> tuple[dict, dict]:
    # voltage control at the POI (RefFlag 1), no line-drop compensation,
    # frequency response on (Fflag 1); branch for measured P/Q = the gen tie.
    icon = dict(IREG=POI, FROMBUS=888001, TOBUS=POI, CKT="1", VCFlag=0, RefFlag=1, Fflag=1)
    # Kp 3, not the WECC example value of 18: with 18 the plant is unstable at SCR 3
    # (limit between 7.5 and 8). 3 keeps a gain margin of about 2.5; see
    # results/psse/scr3_investigation/README.md.
    con = dict(Tfltr=0.02, Kp=3.0, Ki=5.0, Tft=0.0, Tfv=0.05, Vfrz=0.0, Rc=0.0, Xc=0.0,
               Kc=0.02, emax=0.1, emin=-0.1, dbd1=0.0, dbd2=0.0, Qmax=qmax_pu, Qmin=-qmax_pu,
               Kpg=0.1, Kig=0.05, Tp=0.25, fdbd1=-0.0006, fdbd2=0.0006, femax=99.0,
               femin=-99.0, Pmax=1.0, Pmin=pmin, Tlag=0.1, Ddn=20.0, Dup=0.0 if pmin >= 0 else 20.0)
    return icon, con


def _line(bus, model, icons, cons):
    vals = [str(v) if not isinstance(v, str) else f"'{v}'" for v in icons]
    vals += [f"{v:.5g}" for v in cons]
    rows, cur = [], f"{bus} '{model}' '1 '"
    for i, v in enumerate(vals):
        cur += f" {v}"
        if (i + 1) % 6 == 0:
            rows.append(cur)
            cur = "   "
    rows.append(cur + " /")
    return "\n".join(rows)


def dyr_text(include_plant: bool = True, sync_buses=range(30, 40)) -> str:
    L = ["/ Portfolio study of a public test system and a fictional plant.",
         "/ Not a study of any real project. GENCLS: H on machine MBASE (100 MVA), D = 0."]
    for b in sync_buses:
        H, _xd, D = MACH[b]
        L.append(f"{b} 'GENCLS' '1 ' {H:.3f} {D:.3f} /")
    if include_plant:
        for g, ctrl in ((SOLAR, "REECA1"), (STORAGE, "REECC1")):
            qpu = round(g.qmax / g.mbase, 4)
            pmin = round(g.pmin / g.pmax, 3) if g.pmax else 0.0
            L.append(f"/ {g.name}: {g.mbase:.0f} MVA inverters, Q limit {g.qmax} MVAr = {qpu} pu")
            L.append(_line(g.bus, "REGCA1", REGCA1_ICON.values(), REGCA1.values()))
            icon, con = (reecc1(qpu, pmin, g.mbase) if ctrl == "REECC1"
                         else reeca1(qpu, pmin))
            L.append(_line(g.bus, ctrl, icon.values(), con.values()))
            icon, con = repca1(qpu, pmin)
            L.append(_line(g.bus, "REPCA1", icon.values(), con.values()))
    return "\n".join(L) + "\n"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "case39_pre.dyr").write_text(dyr_text(False))
    (OUT / "case39_plant.dyr").write_text(dyr_text(True))
    # test systems: the infinite source is a GENCLS with very large H
    smib = dyr_text(True, sync_buses=[]).splitlines()
    smib.insert(2, "1 'GENCLS' '1 ' 9999.0 0.0 /")
    (OUT / "smib.dyr").write_text("\n".join(smib) + "\n")
    print((OUT / "case39_plant.dyr").read_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
