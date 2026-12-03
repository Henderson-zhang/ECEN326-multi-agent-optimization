# Multi-agent optimisation flow (ECEN 326 final project, D8 package)

Planner (LLM) -> pre-check (code) -> simulation (Python + LTspice) -> critic (rule check + LLM) -> back to the
planner; the reporter writes D3-D6.

Both submitted runs used Google's `gemini-flash-lite-latest` through its OpenAI-compatible endpoint:

    py -3 -m pip install openai numpy matplotlib openpyxl      # once
    setx LLM_BASE_URL "https://generativelanguage.googleapis.com/v1beta/openai/"
    setx AGENT_MODEL  "gemini-flash-lite-latest"
    setx LLM_API_KEY  "<your own key>"                           # not included in this package
    (open a new terminal)

    py -3 run_flow.py --budget 16                                # run 1: every variable free
    py -3 run_flow.py --budget 16 --label resistors --fix VDD=5 --fix VDDC=5 --fix CC=4.7e-12 --fix CX=15e-12 --fix NOUT=4
                                                                 # run 2: resistors only, VDD = 5 V
    py -3 export_xlsx.py runs/<run folder>                       # iteration log as a spreadsheet

Results go to runs/<date_time>[_label]/. The two submitted runs are runs/20261126_005413 (run 1) and
runs/20261130_182936_resistors (run 2). Each holds problem_statement.txt (D2), prompts/ (system prompts as used),
transcript.jsonl (every LLM request and response), log.json (raw iteration log), iteration_log.csv/.md and
agent_runs.xlsx (D3), convergence.png (D4), comparison.md (D5), final_design/ and netlists/ (D6).

Needs LTspice (default install path) and the files in ../sim (netlist generator gen.py, LTspice raw reader
rawread.py, part names refdes.py). Setting LLM_PROVIDER=anthropic with ANTHROPIC_API_KEY uses the Claude API
instead.

Files: problem.py (objective, variables, constraints, budget, --fix), agents.py (planner, pre-check, rule check,
critic), simulator.py (netlists, LTspice, result parsing), llm.py (API calls, JSON output, transcript),
reporter.py (tables and plots), run_flow.py (the loop), export_xlsx.py, prompts/ (system prompts).
