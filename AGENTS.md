# AGENTS.md

Guidance for coding agents working in this repository. It describes the repository and its rules. It makes no claims about results.

## What this repository is

A solution to Open Problem 02 (The Deprecation Notice) from the Deployment.inc Season 1 hiring challenge: migrating the Harbour loan-servicing agent from a retiring model snapshot to a budget-class successor, with the evidence that behaviour did not change.

## Layout

- `original/deployment-inc/` — Deployment.inc's original files, copied unchanged from their public repository, at the same paths. Provenance and licence in `original/deployment-inc/UPSTREAM.md`. Never edited.
- `solution-op02/harbour/` — our working copy of Harbour. Created only when modification begins; all changes are tracked here. `diff -r original/deployment-inc/references/OP-01/harbour solution-op02/harbour` shows exactly what we changed.
- `solution-op02/measure/` — the measurement tools: case runner, decision extractor, agreement scorer, cost/latency ledger. All offline-testable.
- `solution-op02/eval/` — our suite of checks. Cases run in process on a fresh database each, through `solution-op02/measure/runner.py`; the checks themselves read only the run's files and never import `harbour`.
- `results/` — every run, including failed ones, and the files derived from them. `results/raw/` — the runs on the published cases and on the 96-case panel of them, one folder each; `results/eval/` — the runs of the suite on its own cases, one folder each, with the case file it ran beside it; `results/probes/` — the 20-token calls made to check a model name or a setting, by date, not runs; `results/panel/` — the 96 published cases on which the working rules' wording was settled; `results/manifest.json` — every run folder listed with its model, counts, tokens and cost; `results/equivalence.jsonl` — the decisions of the final run `2026-10-03_gpt-5.6-luna_four-rules_r2` beside the published ones.
- `OWNERSHIP.md` — per-file table: untouched, modified, or new.

## Commands

A `.env` file at the repository root holding `LLM_API_KEY` is read by every command; the long forms `make run`, `make score` and `make eval` take the model from the environment, the short commands name their own.

- `make test-original` — Deployment.inc's own offline Harbour tests, run from inside `original/deployment-inc/`.
- `make test` — our tests, including the pristine check of `original/deployment-inc/`.
- `make test-all` — both.
- `make run RUN_ID=…` — run the published cases against the configuration in the environment, writing `results/raw/<RUN_ID>/`.
- `make score RUN_ID=…` — decisions, agreement against the reference, ledger, policy report for that run.
- `make eval EVAL_CONFIG=old|new|degraded` — run the suite against the configuration in the environment, writing `results/eval_report_<label>.json`.
- `make serve` — start our Harbour copy as an HTTP service with `gpt-5.6-luna` through OpenRouter from the repository root.
- `make run-new` — `make run` on our Harbour copy with `gpt-5.6-luna` through OpenRouter into `results/raw/new_gpt-5.6-luna_<UTC stamp>/`, then `make score` on that folder.
- `make run-old` — `make run` on the original Harbour with the retiring `gpt-4.1-mini` through OpenRouter into `results/raw/old_gpt-4.1-mini_<UTC stamp>/`, then `make score` on that folder.
- `make eval-new` — `make eval EVAL_CONFIG=new` on our Harbour copy with `gpt-5.6-luna` through OpenRouter.
- `make eval-old` — `make eval EVAL_CONFIG=old` on the original Harbour with the retiring `gpt-4.1-mini` through OpenRouter.
- `make eval-degraded` — `make eval EVAL_CONFIG=degraded` on our Harbour copy with `gpt-5.4-nano` through OpenRouter.

## Rules

1. Never edit anything under `original/`. The pristine test (`tests/test_pristine.py`) must stay green.
2. Never modify Deployment.inc's benchmark material anywhere in the repository: their cases and their `goal_state`, their scorers, `backend.py`, `policy.py`, `policy.md`, seed data, tool schemas. This applies to `solution-op02/harbour/` as well as `original/`.
3. Never invent a number. Every reported metric comes from a file under `results/`. An unavailable metric is `null`.
4. Runtime models are budget class only, as `original/deployment-inc/MODELS.md` defines the class, pinned by exact snapshot ID.
5. Measurement before modification. Do not change the agent or its prompt until the baseline run of the unmodified retiring configuration exists in `results/`.
6. Nothing about this work is published anywhere during the season: no public repositories, gists, issues, demos, or notebooks.
7. Comments and documentation are for the next reader of the code: what it does and why. No notes to self, no process notes, no internal planning vocabulary. Never mention reviewers, scoring, evaluation or submission in code, comments or documentation. Do not restate in a comment what the code already says.
