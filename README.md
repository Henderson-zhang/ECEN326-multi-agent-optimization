# ECEN 326 Final Project: multi-agent power optimization (D8 reproducibility package)

This repository holds everything needed to re-run the multi-agent optimization from our ECEN 326 final project
report: the orchestration code, the agent prompts, the simulator interface, and the raw logs of both runs.

The circuit is a two-stage CMOS (CD4007) amplifier with Miller compensation and a class-AB BJT output stage
driving 8 Ω from 5 V. The agents try to lower its total power dissipation while every spec still passes.

## What is where

| Path | What it is |
|---|---|
| `agents/run_flow.py` | The loop: planner → pre-check → simulation → critic → log |
| `agents/agents.py` | Planner and critic (LLM calls), the pre-check and the rule-based constraint check |
| `agents/simulator.py` | Simulation agent: writes the LTspice netlists, runs LTspice in batch mode, parses the results |
| `agents/llm.py` | LLM access, JSON output, and the transcript of every request and response |
| `agents/problem.py` | Problem statement: objective, design variables and ranges, constraint table, budget |
| `agents/reporter.py`, `agents/export_xlsx.py` | Iteration log, convergence plot, comparison table, final design, spreadsheet |
| `agents/prompts/` | The planner and critic system prompts |
| `agents/runs/20261130_182936_resistors/` | **The run in the report**: supply fixed at 5 V, resistors only |
| `agents/runs/20261126_005413/` | Earlier run with every variable free (mentioned in D7) |
| `sim/gen.py`, `sim/rawread.py`, `sim/refdes.py` | Netlist generator and LTspice raw-file reader shared with the hand design |

Each run folder contains `problem_statement.txt` (D2), `prompts/` as used, `transcript.jsonl` (every LLM request and
response), `log.json` (raw iteration log), `iteration_log.csv/.md` and `agent_runs.xlsx` (D3), `convergence.png`
(D4), `comparison.md` (D5), and `final_design/` plus `netlists/` (D6).

## Re-running it

Needs Python 3, LTspice at its default install path, and an API key for an OpenAI-compatible LLM endpoint
(we used Google's `gemini-flash-lite-latest`). No key is included in this repository.

```
pip install openai numpy matplotlib openpyxl
set LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
set AGENT_MODEL=gemini-flash-lite-latest
set LLM_API_KEY=<your own key>

cd agents
python run_flow.py --budget 16 --label resistors --fix VDD=5 --fix VDDC=5 --fix CC=4.7e-12 --fix CX=15e-12 --fix NOUT=4
```

Results are written to `agents/runs/<date_time>_resistors/`. See `agents/README.md` for more detail.
