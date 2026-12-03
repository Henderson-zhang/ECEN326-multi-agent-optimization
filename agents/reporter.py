"""Reporting agent: iteration log (D3), convergence plots (D4), comparison table (D5), final design (D6)."""
import csv, json, os, subprocess, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import problem, simulator

SIM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sim")
CNAMES = [c[0] for c in problem.CONSTRAINTS]


def eng(x, unit=""):
    if x is None:
        return "-"
    for k, s in ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p")):
        if abs(x) >= k:
            return f"{x/k:.3g}{s}{unit}"
    return f"{x:.3g}{unit}"


def iteration_log(log, run):
    """D3 as CSV and Markdown."""
    cols = ["iter"] + list(problem.VARIABLES) + ["gain", "rin_min", "f3db", "thd_pct", "hd_db", "swing", "p_quiescent",
                                                  "failed", "decision", "reason"]
    with open(os.path.join(run, "iteration_log.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        for e in log:
            r = e.get("results") or {}
            w.writerow([e["iter"]] + [e["candidate"][k] for k in problem.VARIABLES]
                       + [r.get(k) for k in ("gain", "rin_min", "f3db", "thd_pct", "hd_db", "swing", "p_quiescent")]
                       + [" ".join(e.get("failed", [])), e["decision"], e["reason"]])
    L = ["| # | VDD / VDDC (V) | R1 | C1 | R2 | R3 | R4 | R5,R11 | N out | C2 | R21 | Av | Rin | f-3dB | THD | worst HD | swing | Pq | decision | reason |",
         "|---" * 20 + "|"]
    for e in log:
        c, r = e["candidate"], e.get("results") or {}
        L.append("| " + " | ".join([str(e["iter"]), f"{c['VDD']:g} / {c['VDDC']:g}", eng(c["RB"]), eng(c["CC"], "F"),
                                     eng(c["RF"]), eng(c["RSN"]), eng(c["RSP"]), eng(c["REIN"]), str(c["NOUT"]),
                                     eng(c["CX"], "F"), eng(c["RFB"]),
                                     f"{r['gain']:.1f}" if r else "-", eng(r.get("rin_min")), eng(r.get("f3db"), "Hz"),
                                     f"{r['thd_pct']:.3f}%" if r else "-", f"{r['hd_db']:.1f} dB" if r else "-",
                                     f"{r['swing']:.2f} V" if r else "-", f"{r['p_quiescent']*1e3:.2f} mW" if r else "-",
                                     e["decision"], e["reason"].replace("|", "/").replace("\n", " ")]) + " |")
    open(os.path.join(run, "iteration_log.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")


def convergence(log, run):
    """D4: power vs iteration with the best feasible marked, plus constraint pass/fail per iteration."""
    it = [e["iter"] for e in log if e.get("results")]
    pq = [e["results"]["p_quiescent"] * 1e3 for e in log if e.get("results")]
    acc = [e["decision"] == "ACCEPT" for e in log if e.get("results")]
    best, best_line = None, []
    for e in log:
        if e.get("results") and e["decision"] == "ACCEPT" and (best is None or e["results"]["p_quiescent"] < best["results"]["p_quiescent"]):
            best = e
        best_line.append((e["iter"], best["results"]["p_quiescent"] * 1e3 if best else np.nan))
    fig, ax = plt.subplots(2, 1, figsize=(9, 7), gridspec_kw={"height_ratios": [3, 2]})
    a = ax[0]
    a.plot(it, pq, "-", c="#999", lw=1, zorder=1)
    a.scatter([i for i, k in zip(it, acc) if k], [p for p, k in zip(pq, acc) if k], c="tab:green", label="accepted (feasible)", zorder=3)
    a.scatter([i for i, k in zip(it, acc) if not k], [p for p, k in zip(pq, acc) if not k], c="tab:red", marker="x", label="rejected", zorder=3)
    bx, by = zip(*best_line)
    a.step(bx, by, where="post", c="tab:blue", lw=1.5, label="best feasible so far")
    if best:
        a.scatter([best["iter"]], [best["results"]["p_quiescent"] * 1e3], s=260, marker="*", c="gold", edgecolors="k", zorder=4,
                  label=f"best: #{best['iter']}, {best['results']['p_quiescent']*1e3:.1f} mW")
    a.set_ylabel("quiescent power (mW)"); a.set_title("Total power dissipation vs iteration (0 = hand design)")
    a.grid(alpha=.3); a.legend(fontsize=8)
    a.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True)); a.set_xlim(-0.5, len(log) - 0.5)
    grid = np.full((len(CNAMES), len(log)), np.nan)
    for j, e in enumerate(log):
        for name, ok in (e.get("checks") or {}).items():
            grid[CNAMES.index(name), j] = 1.0 if ok else 0.0
    b = ax[1]
    b.imshow(grid, aspect="auto", cmap=matplotlib.colors.ListedColormap(["#e45756", "#54a24b"]), vmin=0, vmax=1,
             extent=(-0.5, len(log) - 0.5, len(CNAMES) - 0.5, -0.5))
    b.set_yticks(range(len(CNAMES))); b.set_yticklabels(CNAMES, fontsize=8)
    b.set_xticks(range(len(log))); b.set_xticklabels([e["iter"] for e in log], fontsize=7)
    b.set_xlabel("iteration"); b.set_title("Constraint satisfaction (green = pass, red = fail, blank = not simulated)", fontsize=10)
    fig.tight_layout(); fig.savefig(os.path.join(run, "convergence.png"), dpi=150); plt.close(fig)
    return best


def comparison(log, best, run):
    """D5: hand design vs agent design."""
    hand = log[0]
    rows = [("|Av| open loop (V/V)", "gain", ">= 25", lambda v: f"{v:.1f}"),
            ("Rin min, 100 Hz-100 kHz", "rin_min", ">= 200 k", lambda v: eng(v, "ohm")),
            ("open-loop -3 dB BW", "f3db", "> 200 kHz", lambda v: eng(v, "Hz")),
            ("worst harmonic, 500 mV in", "hd_db", "< -30 dB", lambda v: f"{v:.1f} dB"),
            ("THD, 500 mV in", "thd_pct", "-", lambda v: f"{v:.3f} %"),
            ("output swing into 8 ohm", "swing", ">= 2 V peak", lambda v: f"{v:.2f} V"),
            ("phase margin (test loop)", "pm_deg", "-", lambda v: f"{v:.0f} deg" if v is not None else "-"),
            ("hottest output BJT", "p_bjt", "<= 625 mW", lambda v: f"{v*1e3:.0f} mW"),
            ("power at full output", "p_full", "-", lambda v: f"{v*1e3:.0f} mW"),
            ("quiescent power (objective)", "p_quiescent", "minimise", lambda v: f"{v*1e3:.2f} mW")]
    L = ["| | spec | hand design (#0) | agent design (#%s) |" % (best["iter"] if best else "-"), "|---|---|---|---|"]
    L.append(f"| VDD (output stage) / VDDC (core) | <= 5 V | {hand['candidate']['VDD']:g} V / {hand['candidate']['VDDC']:g} V | "
             + (f"{best['candidate']['VDD']:g} V / {best['candidate']['VDDC']:g} V |" if best else "- |"))
    for label, k, spec, f in rows:
        L.append(f"| {label} | {spec} | {f(hand['results'][k])} | {f(best['results'][k]) if best else '-'} |")
    if best:
        red = 100 * (1 - best["results"]["p_quiescent"] / hand["results"]["p_quiescent"])
        verdict = (f"Quiescent power reduced by {red:.1f} % ({hand['results']['p_quiescent']*1e3:.2f} -> "
                   f"{best['results']['p_quiescent']*1e3:.2f} mW)." if best["iter"] != 0 and red > 0
                   else "The agents did not improve on the hand design.")
    else:
        verdict = "No feasible design was found."
    L += ["", verdict, "", "Changed design variables:"]
    if best:
        for k in problem.VARIABLES:
            a, b = hand["candidate"][k], best["candidate"][k]
            if a != b:
                L.append(f"- {k} ({problem.VARIABLES[k][3]}): {eng(a)} -> {eng(b)}")
    open(os.path.join(run, "comparison.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    return verdict


def final_design(best, run):
    """D6: netlists with plain designators + the full simulation set (DC op, AC, transient, Fourier, power)."""
    out = os.path.join(run, "final_design")
    os.makedirs(out, exist_ok=True)
    simulator.final_netlists(best["candidate"], out)
    P = simulator.make_params(best["candidate"])
    keep = {k: P[k] for k in ("VDD", "VDDC", "RB", "CC", "RF", "RSN", "RSP", "REIN", "NOUT", "EXTRA")}
    env = dict(os.environ, REPORT_OUT=os.path.abspath(out), REPORT_PARAMS=json.dumps(keep),
               REPORT_RFB=str(best["candidate"]["RFB"]))
    subprocess.run([sys.executable, "report.py"], cwd=SIM, env=env, check=True, capture_output=True)
    return out
