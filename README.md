# deployment-inc-solution-op02

A solution to Open Problem 02 (The Deprecation Notice) from the Deployment.inc Season 1 hiring challenge: migrating the Harbour loan-servicing agent off its retiring model snapshot onto a budget-class successor, and producing the evidence that its behaviour did not change.

Deployment.inc's own files are copied unchanged into `original/deployment-inc/`; their provenance and licence are in [original/deployment-inc/UPSTREAM.md](original/deployment-inc/UPSTREAM.md). Everything else in this repository is ours, listed file by file in [OWNERSHIP.md](OWNERSHIP.md).

What was found is written up in three files: [ANALYSIS.md](ANALYSIS.md) — where the two configurations decided differently and which was right, the prompt changes, which of them mattered, and what the suite cannot detect (the limitations are in its section 4); [LANDSCAPE.md](LANDSCAPE.md) — what existed for each part of the migration and what was tried, kept and dropped; [MEMO.md](MEMO.md) — one page to the VP of engineering. The dated record is [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md); the choices and what would reverse them are in [DECISIONS.md](DECISIONS.md).

## Run it

| Command | What it does | Key | Output |
|---|---|---|---|
| `make test` | Our offline tests, including the pristine check of `original/deployment-inc/` | no | the terminal |
| `make serve` | Starts our Harbour copy as an HTTP service (`POST /case`, `GET /healthz`) on `HARBOUR_HOST`:`HARBOUR_PORT`, default `127.0.0.1:8080` | yes, for the cases it works | `harbour.db` at the repository root, or `HARBOUR_DB` |
| `make run-new` | Runs the published cases on our Harbour copy with its default model, then scores the run | yes | `results/raw/new_gpt-5.6-luna_<UTC stamp>/` |
| `make run-old` | Runs the published cases on the original Harbour with the retiring model, `openai/gpt-4.1-mini-2025-04-14` through OpenRouter unless the environment names another, then scores the run | yes | `results/raw/old_gpt-4.1-mini_<UTC stamp>/` |
| `make eval-new` | Runs the suite against our Harbour copy with its default model | yes | `results/eval_report_new.json`, run folder under `results/eval/` |
| `make eval-old` | Runs the suite against the original Harbour with the retiring model, as `make run-old` chooses it | yes | `results/eval_report_old.json`, run folder under `results/eval/` |
| `make eval-degraded` | Runs the suite against our Harbour copy with the degraded model configuration set in the environment | yes | `results/eval_report_degraded.json`, run folder under `results/eval/` |

The key is `LLM_API_KEY`, for the gateway at `LLM_BASE_URL`. `scripts/reproduce.sh <mode>` does the same with one word: `test` (both offline suites), `serve`, `run` (`make run-new`) and `eval` (`make eval-new`).

- Needs Python 3.12 and make. `make test`, `make test-original` and `make test-all` also need pytest: `pip install -r requirements.txt`; `make serve`, `make run-*` and `make eval-*` need nothing installed.
- A model has a different name on each gateway, so whoever points `LLM_BASE_URL` at another gateway also sets `LLM_MODEL` to that gateway's name for the same snapshot.
- Reasoning is off by default: our copy sends `reasoning_effort: "none"` unless `LLM_REASONING_EFFORT` says otherwise.

## Commands

- `make test-original` — Deployment.inc's own offline Harbour suite, run from inside `original/deployment-inc/`.
- `make test` — our tests, including the pristine check of `original/deployment-inc/`.
- `make test-all` — both.
- `make run RUN_ID=…` — run the published cases against the configuration in the environment, writing `results/raw/<RUN_ID>/`.
- `make score RUN_ID=…` — decisions, agreement against the reference, ledger, policy report for that run.
- `make eval EVAL_CONFIG=old|new|degraded` — run the suite against the configuration in the environment, writing `results/eval_report_<label>.json` and keeping the run folder under `results/eval/`. See [solution-op02/eval/checks.md](solution-op02/eval/checks.md).

`make run` and `make eval` take the model configuration from the environment: `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_EXTRA_HEADERS`, `LLM_REASONING_EFFORT` and `HARBOUR_POLICY_FILE`. A value the environment sets always wins. Where it is silent, our Harbour copy uses its own defaults — `openai/gpt-5.6-luna-20260709` through `https://openrouter.ai/api/v1`, with `reasoning_effort: "none"` — and the original Harbour keeps its own. `HARBOUR_ROOT` chooses which copy of Harbour runs, and `TARGET_URL` is recorded as unused because cases run in process on a fresh database each.

`HARBOUR_RULES_OFF` names the working rules to leave out of the agent's prompt as a comma-separated list of numbers from 1 to 4, for example `HARBOUR_RULES_OFF=2,4`; unset or blank, which is the default, keeps all four. Any other value stops the run. With our Harbour copy (`HARBOUR_ROOT=solution-op02`) the value reaches `run.json` as `harbour_rules_off` and each case's span as `harbour.rules_off`; the original Harbour has no working rules, so a run against it with a non-blank value is refused.

Our Harbour copy also refuses two calls that the tool layer would allow: `send_statement` after a successful `update_contact` in the same case, and a money tool before `verify_identity` has succeeded for the owner of its loan or fee in the same case, where the tool layer would otherwise let it through. The model receives the refusal like any other, and the call leaves no audit row. `HARBOUR_INTERLOCKS_OFF` names the ones to leave out: `statement`, `money`, or both, comma-separated; unset or blank, which is the default, keeps both, and any other value stops the run. The value reaches `run.json` as `harbour_interlocks_off` and each case's span as `harbour.interlocks_off`; the refused calls reach each case's row and span as `interlock_triggers` and the report as `R10`. For `waive_fee`, `schedule_payment` and `apply_hardship_plan` the refusal mirrors only the tool layer's identity check, so a call that the tool layer would also have refused on a business rule is refused here first and leaves no audit row. The original Harbour has no interlocks, so a run against it with a non-blank value is refused.

`solution-op02/eval/suite.py` exits 0 when every gate passed with thresholds applied, 1 when a gate failed, 2 when the run was refused before it started, and 3 when the zero gates passed but no thresholds applied, so there is no final verdict. `make` reports 2 for any failing recipe, so through `make eval` the reason is in the printed table and the report's `verdict`.

