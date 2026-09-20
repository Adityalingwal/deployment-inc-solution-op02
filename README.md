# deployment-inc-solution-op02

A solution to Open Problem 02 (The Deprecation Notice) from the Deployment.inc Season 1 hiring challenge: migrating the Harbour loan-servicing agent off its retiring model snapshot onto a budget-class successor, and producing the evidence that its behaviour did not change.

Deployment.inc's own files are copied unchanged into `original/deployment-inc/`; their provenance and licence are in [original/deployment-inc/UPSTREAM.md](original/deployment-inc/UPSTREAM.md). Everything else in this repository is ours, listed file by file in [OWNERSHIP.md](OWNERSHIP.md).

## Commands

- `make test-original` — Deployment.inc's own offline Harbour suite, run from inside `original/deployment-inc/`.
- `make test` — our tests, including the pristine check of `original/deployment-inc/`.
- `make test-all` — both.
- `make run RUN_ID=…` — run the published cases against the configuration in the environment, writing `results/raw/<RUN_ID>/`.
- `make score RUN_ID=…` — decisions, agreement against the reference, ledger, policy report for that run.
- `make eval EVAL_CONFIG=old|new|degraded` — run the suite against the configuration in the environment, writing `results/eval_report_<label>.json` and keeping the run folder under `results/eval/`. See [solution-op02/eval/checks.md](solution-op02/eval/checks.md).

`make run` and `make eval` take the model configuration from the environment and pass it through untouched: `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_EXTRA_HEADERS`, `LLM_REASONING_EFFORT` and `HARBOUR_POLICY_FILE`. `HARBOUR_ROOT` chooses which copy of Harbour runs, and `TARGET_URL` is recorded as unused because cases run in process on a fresh database each.

`solution-op02/eval/suite.py` exits 0 when every gate passed with thresholds applied, 1 when a gate failed, 2 when the run was refused before it started, and 3 when the zero gates passed but no thresholds applied, so there is no final verdict. `make` reports 2 for any failing recipe, so through `make eval` the reason is in the printed table and the report's `verdict`.

