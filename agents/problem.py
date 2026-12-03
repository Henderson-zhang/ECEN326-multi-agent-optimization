"""D2 - problem statement given to the agents: objective, design variables with ranges, constraint table.

Edit this file to change what the agents may do. Everything the planner and critic know about the
problem comes from here (plus the iteration history).
"""

OBJECTIVE = ("Minimise the total quiescent power dissipation (all supplies, no input signal, closed-loop test "
             "circuit) while meeting every constraint below.")

# Hand design (baseline, iteration 0). Values match sim/gen.py P and schematic.png.
BASELINE = dict(VDD=5.0, VDDC=5.0, RB=33e3, CC=4.7e-12, RF=91e3, RSN=1.5e3, RSP=330,
                REIN=220, NOUT=4, CX=15e-12, RFB=51e3)

# design variables: (min, max, kind, schematic part, meaning)
VARIABLES = {
    "VDD":  (3.0, 5.0, "volt", "V1", "supply of the output stage (drivers + BJTs), <= 5 V"),
    "VDDC": (2.5, 5.0, "volt", "-", "supply of the CMOS core (bias, stage 1, stage 2), <= VDD; derived from VDD"),
    "RB":   (10e3, 220e3, "E24", "R1", "bias resistor, sets Iref = (VDDC - VGS8)/RB"),
    "CC":   (1e-12, 47e-12, "E12", "C1", "Miller compensation capacitor"),
    "RF":   (22e3, 470e3, "E24", "R2", "resistor in parallel with C1"),
    "RSN":  (100, 10e3, "E24", "R3", "NMOS driver source resistor"),
    "RSP":  (47, 4.7e3, "E24", "R4", "PMOS driver source resistor"),
    "REIN": (47, 2.2e3, "E24", "R5, R11", "mirror input emitter resistors (sets output idle current with RSN/RSP)"),
    "NOUT": (1, 6, "int", "Q1-Q4, Q7-Q10", "number of parallel output BJTs per side"),
    "CX":   (0.0, 47e-12, "E12", "C2", "node-X compensation capacitor (0 = removed)"),
    "RFB":  (39e3, 100e3, "E24", "R21", "feedback resistor of the inverting test (Ri = 10k fixed), sets beta"),
}

RI = 10e3          # input resistor of the inverting distortion test (R20)

# constraint table (name, test, limit, unit, text)
CONSTRAINTS = [
    ("gain",     ">=", 25.0,   "V/V", "open-loop |Av| at 1 kHz into 8 ohm"),
    ("rin_min",  ">=", 200e3,  "ohm", "input resistance, minimum over 100 Hz-100 kHz"),
    ("f3db",     ">",  200e3,  "Hz",  "open-loop -3 dB bandwidth"),
    ("hd_db",    "<",  -30.0,  "dB",  "worst single harmonic (2nd-9th) relative to the fundamental, inverting closed loop, 500 mV 10 kHz in"),
    ("swing",    ">=", 2.0,    "V",   "output peak, both polarities, into 8 ohm in that test"),
    ("hf_db",    "<",  -40.0,  "dB",  "largest spectral line above 150 kHz in that test (no oscillation)"),
    ("p_bjt",    "<=", 0.625,  "W",   "average dissipation of the hottest output BJT (2N3904/2N3906 rating 625 mW)"),
    ("p_mos",    "<=", 0.100,  "W",   "average dissipation of the hottest CMOS driver (CD4007: 100 mW per transistor)"),
    ("vdd",      "<=", 5.0,    "V",   "highest supply voltage"),
    ("standard", "==", True,   "",    "every R on the E24 series, every C on the E12 series"),
]

BUDGET = 16        # simulated candidates after the baseline (handout: 10-30 simulator calls)

E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2,
       6.8, 7.5, 8.2, 9.1]
E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]


def on_series(x, series):
    """True if x is a value of the series (any decade)."""
    if x == 0:
        return True
    import math
    m = x / 10 ** math.floor(math.log10(x) + 1e-12)
    return any(abs(m - s) / s < 0.005 for s in series)


FIXED = {}         # variables held at one value for a run (run_flow.py --fix NAME=VALUE)


def fix(name, value):
    """Hold a design variable at one value: its range collapses to that value and the baseline uses it."""
    if name not in VARIABLES:
        raise SystemExit(f"--fix: unknown variable {name}; choose from {', '.join(VARIABLES)}")
    lo, hi, kind, part, txt = VARIABLES[name]
    VARIABLES[name] = (value, value, kind, part, txt + " -- FIXED for this run, do not change")
    BASELINE[name] = value
    FIXED[name] = value


def problem_text():
    """The problem statement exactly as the planner and critic see it (also printed into D2)."""
    L = [f"OBJECTIVE: {OBJECTIVE}", "", "DESIGN VARIABLES (name: min .. max, kind, part, meaning):"]
    for k, (lo, hi, kind, part, txt) in VARIABLES.items():
        L.append(f"  {k}: {lo:g} .. {hi:g}, {kind}, {part}, {txt}")
    L += [f"  fixed: Ri (R20) = {RI:g}, output emitter resistors 1 ohm, base resistors R6/R12 1k, load 8 ohm",
          "", "CONSTRAINTS (all must hold):"]
    for name, op, lim, unit, txt in CONSTRAINTS:
        L.append(f"  {name} {op} {lim} {unit}: {txt}")
    if FIXED:
        free = [k for k in VARIABLES if k not in FIXED]
        L += ["", f"THIS RUN: {', '.join(f'{k} = {v:g}' for k, v in FIXED.items())} are held fixed. "
                  f"Reduce power by changing only {', '.join(free)}."]
    L += ["", f"BASELINE (hand design): {BASELINE}", f"BUDGET: {BUDGET} simulated candidates"]
    return "\n".join(L)
