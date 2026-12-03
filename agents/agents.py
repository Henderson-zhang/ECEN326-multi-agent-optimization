"""Planner and critic agents (Claude API) plus the rule-based constraint check the critic relies on."""
import json, os
import problem
import llm

PROMPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts")
read = lambda n: open(os.path.join(PROMPTS, n), encoding="utf-8").read()

CANDIDATE_SCHEMA = {
    "type": "object",
    "properties": {k: {"type": "integer" if v[2] == "int" else "number"} for k, v in problem.VARIABLES.items()},
    "required": list(problem.VARIABLES),
    "additionalProperties": False,
}
PLANNER_SCHEMA = {
    "type": "object",
    "properties": {"analysis": {"type": "string"}, "candidate": CANDIDATE_SCHEMA},
    "required": ["analysis", "candidate"],
    "additionalProperties": False,
}
CRITIC_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["ACCEPT", "REJECT"]},
        "reason": {"type": "string"},
        "suspicious": {"type": "array", "items": {"type": "string"}},
        "advice_to_planner": {"type": "string"},
    },
    "required": ["decision", "reason", "suspicious", "advice_to_planner"],
    "additionalProperties": False,
}


def fmt_row(e):
    """One history line for the prompts."""
    c, r = e["candidate"], e.get("results") or {}
    cs = ", ".join(f"{k}={c[k]:g}" for k in problem.VARIABLES)
    if not r:
        return f"#{e['iter']}: {cs} | NOT SIMULATED | {e['decision']}: {e['reason']}"
    rs = (f"gain={r['gain']:.1f} f3dB={r['f3db']/1e3:.0f}k Rin={r['rin_min']/1e3:.0f}k HD={r['hd_db']:.1f}dB "
          f"THD={r['thd_pct']:.3f}% swing={r['swing']:.2f}V HF={r['hf_db']:.0f}dB PM={r['pm_deg'] or 0:.0f}deg "
          f"Vout_dc={r['vout_dc']:.2f} Pq={r['p_quiescent']*1e3:.2f}mW Pbjt={r['p_bjt']*1e3:.0f}mW")
    return f"#{e['iter']}: {cs} | {rs} | {e['decision']}: {e['reason']}"


# ------------------------------------------------------------------ critic, rule-based part
def precheck(c):
    """Checks that need no simulation: ranges, standard values, VDDC <= VDD."""
    bad = []
    for k, (lo, hi, kind, _, _) in problem.VARIABLES.items():
        x = c[k]
        if not (lo - 1e-15 <= x <= hi + 1e-15):
            bad.append(f"{k}={x:g} outside {lo:g}..{hi:g}")
        if kind == "E24" and not problem.on_series(x, problem.E24):
            bad.append(f"{k}={x:g} is not an E24 value")
        if kind == "E12" and not problem.on_series(x, problem.E12):
            bad.append(f"{k}={x:g} is not an E12 value")
        if kind == "int" and int(x) != x:
            bad.append(f"{k}={x} is not an integer")
    if c["VDDC"] > c["VDD"] + 1e-9:
        bad.append("VDDC > VDD")
    return bad


def check(r):
    """Constraint table -> list of (name, ok, measured, limit, op)."""
    rows = []
    for name, op, lim, unit, _ in problem.CONSTRAINTS:
        v = r.get(name)
        if v is None:
            ok = False
        elif op == ">=":
            ok = v >= lim
        elif op == ">":
            ok = v > lim
        elif op == "<":
            ok = v < lim
        elif op == "<=":
            ok = v <= lim
        else:
            ok = v == lim
        rows.append((name, bool(ok), v, lim, op))
    return rows


# ------------------------------------------------------------------ agents
def planner(history, last_advice, best):
    user = (problem.problem_text() + "\n\nHISTORY (every candidate so far):\n" + "\n".join(fmt_row(e) for e in history)
            + (f"\n\nBEST FEASIBLE SO FAR: #{best['iter']} with Pq = {best['results']['p_quiescent']*1e3:.2f} mW" if best
               else "\n\nNo feasible candidate yet besides what the history shows.")
            + (f"\n\nCRITIC'S ADVICE ON THE LAST CANDIDATE: {last_advice}" if last_advice else "")
            + "\n\nPropose the next candidate.")
    return llm.ask_json("planner", read("planner_system.md"), user, PLANNER_SCHEMA)


def critic(c, r, rows, history):
    table = "\n".join(f"  {n}: {'PASS' if ok else 'FAIL'} (measured {v}, limit {op} {lim})" for n, ok, v, lim, op in rows)
    user = ("CANDIDATE: " + json.dumps(c) + "\n\nSIMULATED RESULTS: " + json.dumps(r)
            + "\n\nRULE-BASED CONSTRAINT CHECK:\n" + table
            + "\n\nEARLIER CANDIDATES (for context):\n" + "\n".join(fmt_row(e) for e in history[-8:])
            + "\n\nDecide ACCEPT or REJECT and advise the planner.")
    return llm.ask_json("critic", read("critic_system.md"), user, CRITIC_SCHEMA)
