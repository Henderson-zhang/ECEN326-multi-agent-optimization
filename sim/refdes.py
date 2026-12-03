"""Reference designators used on the schematic, in exported netlists and in the report.

The design scripts (gen.py) keep functional names internally (RB, RF, CC ...) because the analysis code
refers to them; anything a reader sees uses the plain designators below.
"""
REFDES = {
    # amplifier core and output stage
    "RB": "R1", "RF": "R2", "RSN": "R3", "RSP": "R4", "REPI": "R5", "RBP": "R6",
    "REP0": "R7", "REP1": "R8", "REP2": "R9", "REP3": "R10",
    "RENI": "R11", "RBN": "R12",
    "REN0": "R13", "REN1": "R14", "REN2": "R15", "REN3": "R16",
    "RL": "R17",
    # test benches
    "RB1": "R18", "RB2": "R19", "RI": "R20", "RDC": "R20", "RFB": "R21",
    "CC": "C1", "CX": "C2", "COUT": "C3", "CIN": "C4", "CBYP": "C5", "CDC": "C5",
    "VDD": "V1", "VSRC": "V2",
    # transistors (Multisim numbering)
    "MDN0": "M9", "MDP0": "M10",
    "QN0": "Q1", "QN1": "Q2", "QN2": "Q3", "QN3": "Q4", "QNI": "Q5", "QNH": "Q6",
    "QP0": "Q7", "QP1": "Q8", "QP2": "Q9", "QP3": "Q10", "QPI": "Q11", "QPH": "Q12",
}

# what each part does (for the report's parts table)
ROLE = {
    "R1": "bias resistor, sets Iref through M8", "R2": "Miller feedback resistor (parallel with C1)",
    "R3": "NMOS driver source resistor", "R4": "PMOS driver source resistor",
    "R5": "PNP mirror input emitter resistor", "R6": "PNP base pull-up",
    "R7": "PNP output emitter resistor", "R8": "PNP output emitter resistor",
    "R9": "PNP output emitter resistor", "R10": "PNP output emitter resistor",
    "R11": "NPN mirror input emitter resistor", "R12": "NPN base pull-down",
    "R13": "NPN output emitter resistor", "R14": "NPN output emitter resistor",
    "R15": "NPN output emitter resistor", "R16": "NPN output emitter resistor",
    "R17": "8 ohm load", "R18": "input bias divider (top)", "R19": "input bias divider (bottom)",
    "R20": "input resistor Ri (closed loop) / DC servo resistor (open loop)",
    "R21": "feedback resistor Rf (closed loop)",
    "C1": "Miller compensation capacitor", "C2": "node-X compensation capacitor",
    "C3": "output coupling capacitor", "C4": "input coupling capacitor",
    "C5": "IN+ bypass (closed loop) / DC servo capacitor (open loop)",
    "V1": "5 V supply", "V2": "signal source",
}


def rename_netlist(text):
    """Replace element names at the start of each SPICE line (RB -> R1 ...)."""
    out = []
    for line in text.splitlines():
        parts = line.split(None, 1)
        if parts and parts[0] in REFDES and not line.startswith(("*", ".", "+")):
            line = REFDES[parts[0]] + (" " + parts[1] if len(parts) > 1 else "")
        out.append(line)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")
