"""Generate and run the ECEN 326 two-stage CMOS amp + BJT output stage in LTspice.

Usage: py -3 gen.py            -> writes and runs all testbenches, prints .meas results
The same flat netlists import into Multisim (File > Import > SPICE netlist) or can be
copied into a Multisim 'SPICE netlist' block.
"""
import os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LTSPICE = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "ADI", "LTspice", "LTspice.exe")

P = dict(
    VDD=5.0,
    RB=33e3,      # bias resistor VDD -> M8 (sets Iref)
    CC=4.7e-12,   # Miller cap, M6 gate (N2) -> OUT
    RF=91e3,      # resistor in parallel with Cc (sets gain and BW)
    RS=1.0e3,     # driver source degeneration (default for both)
    RSN=1.5e3,    # NMOS driver source resistor
    RSP=330,      # PMOS driver source resistor (CD4007P is weaker)
    REIN=220,     # output mirror input emitter resistor
    REO=1.0,      # output device emitter resistors
    NOUT=4,       # parallel output BJTs per side
    RBH=1e3,      # helper pull resistors on the output bases
    RSH=None,     # optional shunt across the mirror inputs
    NDRV=1,       # parallel driver pairs
    EXTRA=['CX X 0 15p'],  # node-X cap: tames the inner Miller loop at high output current
    CNODE='OUT',  # Miller cap/RF return node: OUT (final output) or X
    MOS='tamu',   # 'tamu' = course CD4007 BSIM3 models (Multisim user DB), 'l1' = my level-1 approximation
)

TAMU_MODELS = """
* ---- CD4007 models from the course (TAMU) Multisim user database ----
.model CD4007N NMOS
+LEVEL=8 VERSION=3.3 CAPMOD=2 MOBMOD=1
+TOX=4E-8 XJ=2.9E-7 NCH=4E15 NSUB=5.33E15 XT=8.66E-8
+VTH0=1.4 U0=1300 WINT=2.0E-7 LINT=1E-7
+NGATE=5E20 RSH=300 JS=3.23E-8 JSW=3.23E-8 CJ=6.8E-8 MJ=0.5 PB=0.95
+CJSW=1.26E-10 MJSW=0.5 PBSW=0.95 PCLM=5
+CGSO=3.4E-10 CGDO=3.4E-10 CGBO=5.75E-10
.model CD4007P PMOS
+LEVEL=8 VERSION=3.3 CAPMOD=2 MOBMOD=1
+TOX=5E-8 XJ=2.26E-7 NCH=1E15 NSUB=8E14 XT=8.66E-8
+VTH0=-1.65 U0=400 WINT=1.0E-6 LINT=1E-6
+NGATE=5E20 RSH=1347 JS=3.51E-8 JSW=3.51E-8 CJ=5.28E-8 MJ=0.5 PB=0.94
+CJSW=1.19E-10 MJSW=0.5 PBSW=0.94 PCLM=5
+CGSO=4.5E-10 CGDO=4.5E-10 CGBO=5.75E-10
"""
NSIZE = "L=10u W=170u Ad=8500p As=8500p Pd=440u Ps=440u NRD=0.1 NRS=0.1"
PSIZE = "L=10u W=360u Ad=18000p As=18000p Pd=820u Ps=820u NRS=0.54 NRD=0.54"

MODELS = """
* ---- CD4007UB level-1 models (typical values, characterise your own parts) ----
.model CD4007N NMOS (LEVEL=1 VTO=1.6 KP=0.75m GAMMA=0.5 PHI=0.7 LAMBDA=0.03
+ CBD=2p CBS=2p CGSO=1.5e-7 CGDO=1.0e-7 RD=10 RS=10)
.model CD4007P PMOS (LEVEL=1 VTO=-1.5 KP=0.75m GAMMA=0.5 PHI=0.7 LAMBDA=0.04
+ CBD=3p CBS=3p CGSO=1.5e-7 CGDO=1.0e-7 RD=20 RS=20)
* ---- Fairchild/onsemi BJT models (same as Multisim/LTspice libraries) ----
.model 2N3904 NPN(IS=6.734f XTI=3 EG=1.11 VAF=74.03 BF=416.4 NE=1.259 ISE=6.734f IKF=66.78m
+ XTB=1.5 BR=.7371 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p MJC=.3085 VJC=.75 FC=.5 CJE=4.493p
+ MJE=.2593 VJE=.75 TR=239.5n TF=301.2p ITF=.4 VTF=4 XTF=2 RB=10)
.model 2N3906 PNP(IS=1.41f XTI=3 EG=1.11 VAF=18.7 BF=180.7 NE=1.5 ISE=0 IKF=80m XTB=1.5
+ BR=4.977 NC=2 ISC=0 IKR=0 RC=2.5 CJC=9.728p MJC=.5776 VJC=.75 FC=.5 CJE=8.063p MJE=.3677
+ VJE=.75 TR=33.42n TF=179.3p ITF=.4 VTF=4 XTF=6 RB=10)
"""

def models(p):
    if p.get("MOS") != "tamu":
        return MODELS
    bjt = MODELS[MODELS.index("* ---- Fairchild"):]
    return TAMU_MODELS + bjt


def core_node(p):
    """Supply node of the CMOS core: VDDC when a separate, lower core supply is used."""
    return "VDDC" if p.get("VDDC") and p["VDDC"] < p["VDD"] - 1e-9 else "VDD"


def supplies(p):
    """Supply source lines for a testbench."""
    s = f"VDD VDD 0 {p['VDD']}"
    return s + (f"\nVDDC VDDC 0 {p['VDDC']}" if core_node(p) == "VDDC" else "")


def pavg(p):
    """LTspice expression for the total supply power."""
    e = f"-I(VDD)*{p['VDD']}"
    return e + (f"-I(VDDC)*{p['VDDC']}" if core_node(p) == "VDDC" else "")


def amp(p):
    vc = core_node(p)
    ns, ps = (NSIZE, PSIZE) if p.get("MOS") == "tamu" else ("W=10u L=10u", "W=10u L=10u")
    """Amplifier core + output stage. Nodes: VDD, INP, INM, OUT (amp output, DC 2.5 V)."""
    L = ["* ===== Stage 1: NMOS diff pair M1/M2, PMOS mirror M3/M4, tail M5, bias M8 =====",
         f"RB {vc} NB {p['RB']:g}",
         f"M8 NB NB 0 0 CD4007N {ns}",
         f"M5 TAIL NB 0 0 CD4007N {ns}",
         f"M1 N1 INM TAIL 0 CD4007N {ns}",
         f"M2 N2 INP TAIL 0 CD4007N {ns}",
         f"M3 N1 N1 {vc} {vc} CD4007P {ps}",
         f"M4 N2 N1 {vc} {vc} CD4007P {ps}",
         "* ===== Stage 2: PMOS common source M6, NMOS sink M7, Miller Cc || RF =====",
         f"M6 X N2 {vc} {vc} CD4007P {ps}",
         f"M7 X NB 0 0 CD4007N {ns}",
         (f"CC N2 CZ {p['CC']:g}\nRZ CZ {p['CNODE']} {p['RZ']:g}" if p.get('RZ') else f"CC N2 {p['CNODE']} {p['CC']:g}"),
         f"RF N2 {p['CNODE']} {p['RF']:g}",
         "* ===== Output stage: CMOS driver pair (one CD4007 pair 2) =====",
         ]
    for k in range(p["NDRV"]):
        L += [f"MDN{k} DP X SN 0 CD4007N {ns}",
              f"MDP{k} DN X SP VDD CD4007P {ps}"]
    L += [f"RSN SN 0 {p.get('RSN') or p['RS']:g}", f"RSP VDD SP {p.get('RSP') or p['RS']:g}",
          "* top: 2N3906 beta-helper current mirror, input QPI, helper QPH, outputs QP*",
          f"REPI VDD EPI {p['REIN']:g}",
          "QPI DP BP EPI 2N3906",
          "QPH 0 DP BP 2N3906",
          f"RBP VDD BP {p['RBH']:g}"]
    if p["RSH"]:
        L.append(f"RSHP VDD DP {p['RSH']:g}")
    for k in range(p["NOUT"]):
        L += [f"REP{k} VDD EP{k} {p['REO']:g}", f"QP{k} OUT BP EP{k} 2N3906"]
    L += ["* bottom: 2N3904 beta-helper current mirror, input QNI, helper QNH, outputs QN*",
          f"RENI ENI 0 {p['REIN']:g}",
          "QNI DN BN ENI 2N3904",
          "QNH VDD DN BN 2N3904",
          f"RBN BN 0 {p['RBH']:g}"]
    if p["RSH"]:
        L.append(f"RSHN DN 0 {p['RSH']:g}")
    for k in range(p["NOUT"]):
        L += [f"REN{k} EN{k} 0 {p['REO']:g}", f"QN{k} OUT BN EN{k} 2N3904"]
    if p.get("EXTRA"):
        L += ["* ===== extra compensation =====", *p["EXTRA"]]
    L += ["* ===== Load: AC-coupled 8 ohm =====",
          "COUT OUT LOAD 2200u", "RL LOAD 0 8"]
    return "\n".join(L)


def tb_openloop(p):
    return f"""* ECEN326 open-loop testbench (AC open loop, DC servo through RDC/CDC)
{supplies(p)}
* input bias divider -> Rin = 680k || 680k = 340k
RB1 VDD INP 680k
RB2 INP 0 680k
CIN SRC INP 10u
VSRC SRC 0 DC 0 AC 1 SIN(0 5m 10k)
* inverting input: DC feedback only (AC grounded)
RDC OUT INM 1Meg
CDC INM 0 100u
{amp(p)}
{models(p)}
.op
.ac dec 50 10 100Meg
.meas AC A0 FIND mag(V(LOAD)/V(INP)) AT 1k
.meas AC A0dB FIND db(V(LOAD)/V(INP)) AT 1k
.meas AC F3DB WHEN db(V(LOAD)/V(INP))=A0dB-3 FALL=1
.meas AC FUNITY WHEN mag(V(LOAD)/V(INP))=1 FALL=1
.meas AC F5 WHEN mag(V(LOAD)/V(INP))=5 FALL=1
.meas AC PM5 FIND ph(V(LOAD)/V(INP)) AT F5
.meas AC RIN1K FIND mag(V(INP)/I(CIN)) AT 1k
.meas AC RIN100K FIND mag(V(INP)/I(CIN)) AT 100k
.end
"""


def tb_ol_tran(p):
    return tb_openloop(p).replace(".ac dec 50 10 100Meg", ".tran 0 1.2m 0.2m 50n").replace(
        ".meas AC", "*.meas AC").replace(".end", ".four 10k 9 V(LOAD)\n.end")


def tb_closed(p, amp_in=0.5, ri=10e3, rf=51e3):
    return f"""* ECEN326 inverting closed-loop distortion test, gain -{rf/ri:.2f}
{supplies(p)}
RB1 VDD INP 680k
RB2 INP 0 680k
CBYP INP 0 10u
VSRC SRC 0 DC 0 SIN(0 {amp_in} 10k)
CIN SRC A 10u
RI A INM {ri:g}
RFB OUT INM {rf:g}
{amp(p)}
{models(p)}
.op
.tran 0 2m 1m 20n
.four 10k 9 V(LOAD)
.meas TRAN VPK MAX V(LOAD)
.meas TRAN VMIN MIN V(LOAD)
.meas TRAN PAVG AVG {pavg(p)}
.end
"""

def tb_quiet(p):
    """Closed loop, no signal: quiescent power."""
    return tb_closed(p, amp_in=0.0)


def run(name, text):
    path = os.path.join(HERE, name + ".cir")
    with open(path, "w") as f:
        f.write(text)
    subprocess.run([LTSPICE, "-b", path], check=False, timeout=600)
    log = os.path.join(HERE, name + ".log")
    raw = open(log, "rb").read()
    try:
        txt = raw.decode("utf-16-le") if raw[1:2] == b"\x00" else raw.decode("latin-1")
    except Exception:
        txt = raw.decode("latin-1")
    return txt


def show(txt, keys=("a0", "a0db", "f3db", "funity", "f5", "pm5", "rin1k", "rin100k", "vpk", "vmin", "pavg",
                    "total harmonic", "error", "warning")):
    for line in txt.splitlines():
        l = line.lower()
        if any(l.startswith(k) or k in l for k in keys if k in ("total harmonic", "error", "warning")) or \
           any(l.startswith(k + ":") or l.startswith(k + " ") for k in keys):
            print("   ", line.strip())


if __name__ == "__main__":
    which = sys.argv[1:] or ["ol_ac", "ol_tran", "cl", "quiet"]
    for w in which:
        print("==", w)
        t = {"ol_ac": tb_openloop, "ol_tran": tb_ol_tran, "cl": tb_closed, "quiet": tb_quiet}[w](P)
        show(run(w, t))
