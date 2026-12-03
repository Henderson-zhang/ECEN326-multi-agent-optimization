"""Multi-agent power optimisation of the ECEN 326 amplifier.

    py -3 run_flow.py                 # baseline + problem.BUDGET candidates, results in runs/<timestamp>/
    py -3 run_flow.py --budget 10     # fewer candidates

Loop (Figure 1 of the handout):
  planner (Claude)  -> candidate x(k)
  critic pre-check  -> reject without simulating if a value is out of range / not E24-E12
  simulation agent  -> LTspice: .op/.ac/.tran/.four -> results y(k)
  critic (rules + Claude) -> ACCEPT / REJECT + advice -> back to the planner
  reporter          -> iteration log, convergence plot, comparison table, final netlist + simulations
"""
import argparse, datetime, json, os, shutil
import problem, simulator, agents, reporter, llm

HERE = os.path.dirname(os.path.abspath(__file__))


def evaluate(entry, run, history):
    """Simulate a candidate and let the critic decide. Fills entry in place."""
    c = entry["candidate"]
    bad = agents.precheck(c)
    if bad:
        entry.update(decision="REJECT", reason="pre-check: " + "; ".join(bad), failed=["pre-check"], advice=" ".join(bad))
        return
    r = simulator.simulate(c, f"{entry['iter']:02d}", os.path.join(run, "netlists"))
    rows = agents.check(r)
    entry["results"] = r
    entry["checks"] = {n: ok for n, ok, *_ in rows}
    entry["failed"] = [n for n, ok, *_ in rows if not ok]
    verdict = agents.critic(c, r, rows, history)
    entry["critic"] = verdict
    if entry["failed"]:                      # the rule check is authoritative
        entry["decision"] = "REJECT"
        entry["reason"] = "failed " + ", ".join(entry["failed"]) + ". " + verdict["reason"]
    else:
        entry["decision"] = verdict["decision"]
        entry["reason"] = verdict["reason"]
    entry["advice"] = verdict["advice_to_planner"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=int, default=problem.BUDGET)
    ap.add_argument("--resume", help="continue an interrupted run: path of its runs/<date_time> folder")
    ap.add_argument("--fix", action="append", default=[], metavar="NAME=VALUE",
                    help="hold a design variable at one value for this run, e.g. --fix VDD=5 (repeatable)")
    ap.add_argument("--label", default="", help="suffix for the run folder name, e.g. resistors")
    args = ap.parse_args()
    for item in args.fix:
        name, value = item.split("=")
        problem.fix(name.strip(), float(value))
    if args.resume:
        run = os.path.abspath(args.resume)
        log = json.load(open(os.path.join(run, "log.json"), encoding="utf-8"))
        print(f"resuming {run} after iteration {log[-1]['iter']}", flush=True)
    else:
        run = os.path.join(HERE, "runs", datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                           + (f"_{args.label}" if args.label else ""))
        os.makedirs(run)
        open(os.path.join(run, "problem_statement.txt"), "w", encoding="utf-8").write(problem.problem_text() + "\n")
        shutil.copytree(os.path.join(HERE, "prompts"), os.path.join(run, "prompts"))
        log = []
    llm.set_transcript(os.path.join(run, "transcript.jsonl"))

    def save():
        with open(os.path.join(run, "log.json"), "w", encoding="utf-8") as f:
            json.dump(log, f, indent=1)

    if not log:
        # iteration 0: the hand design, judged by the same critic
        e = {"iter": 0, "candidate": dict(problem.BASELINE), "analysis": "hand design (baseline)"}
        evaluate(e, run, log); log.append(e); save()
        print(f"#0 hand design: Pq = {e['results']['p_quiescent']*1e3:.2f} mW -> {e['decision']}", flush=True)

    acc = [x for x in log if x.get("results") and x["decision"] == "ACCEPT"]
    best = min(acc, key=lambda x: x["results"]["p_quiescent"]) if acc else None
    for k in range(len(log), args.budget + 1):
        try:
            plan = agents.planner(log, log[-1].get("advice"), best)
            e = {"iter": k, "candidate": plan["candidate"], "analysis": plan["analysis"]}
            evaluate(e, run, log)
        except llm.QuotaExhausted as q:
            print(f"\nSTOPPED at iteration {k}: {q}\nProgress is saved. Continue later with:\n"
                  f'  py -3 run_flow.py --budget {args.budget} --resume "{run}"', flush=True)
            raise SystemExit(2)
        log.append(e); save()
        r = e.get("results")
        print(f"#{k}: " + (f"Pq = {r['p_quiescent']*1e3:.2f} mW, " if r else "") + f"{e['decision']} - {e['reason'][:150]}", flush=True)
        if e["decision"] == "ACCEPT" and (best is None or r["p_quiescent"] < best["results"]["p_quiescent"]):
            best = e

    reporter.iteration_log(log, run)
    best = reporter.convergence(log, run)
    verdict = reporter.comparison(log, best, run)
    if best:
        reporter.final_design(best, run)
    served = {}
    for line in open(os.path.join(run, "transcript.jsonl"), encoding="utf-8"):
        m = json.loads(line)["model"]
        served[m] = served.get(m, 0) + 1
    usage = dict(llm.usage_total, provider=llm.PROVIDER, model=llm.MODEL, calls_served_by=served,
                 effort=llm.EFFORT if llm.PROVIDER == "anthropic" else None)
    json.dump(usage, open(os.path.join(run, "usage.json"), "w"), indent=1)
    print(f"\n{verdict}\nresults in {run}\nAPI usage: {usage}")


if __name__ == "__main__":
    main()
