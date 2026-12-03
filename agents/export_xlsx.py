"""Write an agent run's iteration log as an Excel workbook (one row per LTspice candidate).

    py -3 export_xlsx.py                    # newest run in runs/
    py -3 export_xlsx.py runs/<date_time>   # a given run

Output: <run>/agent_runs.xlsx. Part names follow the schematic (R1 = bias resistor, R3/R4 = driver source resistors, ...).
"""
import glob, json, os, sys
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.abspath(__file__))
run = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(sorted(glob.glob(os.path.join(HERE, "runs", "*", "log.json")))[-1])
log = json.load(open(os.path.join(run, "log.json"), encoding="utf-8"))

# (header, getter, number format, width)
k = lambda x: x / 1e3
COLS = [
    ("Iter", lambda e, c, r: e["iter"], "0", 6),
    ("VDD (V)", lambda e, c, r: c["VDD"], "0.000", 9),
    ("R1 bias (kΩ)", lambda e, c, r: k(c["RB"]), "0.0", 11),
    ("R3 (Ω)", lambda e, c, r: c["RSN"], "0", 8),
    ("R4 (Ω)", lambda e, c, r: c["RSP"], "0", 8),
    ("R5 = R11 (Ω)", lambda e, c, r: c["REIN"], "0", 11),
    ("|Av| (V/V)", lambda e, c, r: r.get("gain"), "0.0", 10),
    ("f-3dB (kHz)", lambda e, c, r: r.get("f3db") and r["f3db"] / 1e3, "0", 11),
    ("Rin min (kΩ)", lambda e, c, r: r.get("rin_min") and r["rin_min"] / 1e3, "0", 11),
    ("Worst HD (dB)", lambda e, c, r: r.get("hd_db"), "0.0", 12),
    ("THD (%)", lambda e, c, r: r.get("thd_pct"), "0.000", 9),
    ("Swing (V pk)", lambda e, c, r: r.get("swing"), "0.00", 11),
    ("PM (deg)", lambda e, c, r: r.get("pm_deg"), "0", 9),
    ("Pq (mW)", lambda e, c, r: r.get("p_quiescent") and r["p_quiescent"] * 1e3, "0.00", 9),
    ("Δ vs hand", None, "+0.0%;-0.0%;0.0%", 10),
    ("Decision", lambda e, c, r: e["decision"], "@", 10),
    ("Failed specs", lambda e, c, r: ", ".join(e.get("failed") or []), "@", 18),
    ("Critic's reason", lambda e, c, r: e.get("reason", ""), "@", 80),
]

wb = Workbook(); ws = wb.active; ws.title = "Iterations"
INK, MIST, BAD, GOOD = "1F2A36", "EEF2F5", "F8D7CF", "D6EBE0"
thin = Side(style="thin", color="C9D1D8")
ws.append([h for h, *_ in COLS])
for j, (h, _, _, w) in enumerate(COLS, 1):
    cell = ws.cell(1, j); cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor=INK)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.column_dimensions[get_column_letter(j)].width = w
ws.row_dimensions[1].height = 32
pcol = get_column_letter([h for h, *_ in COLS].index("Pq (mW)") + 1)

acc = [e for e in log if e.get("results") and e["decision"] == "ACCEPT"]
best = min(acc, key=lambda e: e["results"]["p_quiescent"])["iter"] if acc else None
for i, e in enumerate(log, 2):
    c, r = e["candidate"], e.get("results") or {}
    for j, (h, get, fmt, _) in enumerate(COLS, 1):
        cell = ws.cell(i, j, f"={pcol}{i}/{pcol}$2-1" if get is None else get(e, c, r))
        cell.number_format = fmt; cell.border = Border(bottom=thin)
        cell.alignment = Alignment(horizontal="left" if h in ("Failed specs", "Critic's reason") else "center",
                                   vertical="center", wrap_text=h == "Critic's reason")
        fill = BAD if e["decision"] == "REJECT" else (GOOD if e["iter"] == best else (MIST if i % 2 else None))
        if fill:
            cell.fill = PatternFill("solid", fgColor=fill)
        if e["iter"] in (0, best):
            cell.font = Font(bold=True)
ws.freeze_panes = "B2"

# design values the agents left unchanged, and the spec limits the rule check used
ws2 = wb.create_sheet("Fixed values + specs")
ws2.append(["Item", "Value", "Note"])
for j in range(1, 4):
    ws2.cell(1, j).font = Font(bold=True, color="FFFFFF"); ws2.cell(1, j).fill = PatternFill("solid", fgColor=INK)
c0 = log[0]["candidate"]
for row in [("C1 Miller cap", f"{c0['CC']*1e12:g} pF", "unchanged in every candidate"),
            ("R2 (parallel with C1)", f"{c0['RF']/1e3:g} kΩ", "unchanged"),
            ("C2 node-X cap", f"{c0['CX']*1e12:g} pF", "unchanged"),
            ("Output BJTs per side", c0["NOUT"], "unchanged"),
            ("R21 feedback (HD test)", f"{c0['RFB']/1e3:g} kΩ", "with R20 = 10 kΩ: β = 0.164"),
            ("", "", ""),
            ("|Av| at 1 kHz", "≥ 25 V/V", "spec"), ("f-3dB", "> 200 kHz", "spec"), ("Rin, 100 Hz–100 kHz", "≥ 200 kΩ", "spec"),
            ("Worst harmonic", "< −30 dB", "spec, 500 mV 10 kHz inverting test"), ("Swing into 8 Ω", "≥ 2 V peak", "spec"),
            ("HF content", "< −40 dB", "no oscillation (agent rule)"), ("VDD", "≤ 5 V", "spec"),
            ("Objective", "minimise Pq", "quiescent supply power, closed loop, no signal")]:
    ws2.append(list(row))
for col, w in zip("ABC", (26, 16, 44)):
    ws2.column_dimensions[col].width = w

out = os.path.join(run, "agent_runs.xlsx")
wb.save(out)
print("wrote", out)
