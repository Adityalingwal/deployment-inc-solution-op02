# Ownership

This repository holds three kinds of file: untouched (Deployment.inc's, copied and never edited), modified (Deployment.inc's, changed by us), and new (ours).

| Path | Status | Note |
|---|---|---|
| `original/deployment-inc/LICENSE.md` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/MODELS.md` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/RELEASE_MANIFEST.json` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/HARBOUR.md` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/cases/README.md` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/cases/cases.jsonl` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/contract_check/README.md` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/contract_check/__init__.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/contract_check/check.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/contract_check/otel_collector.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/contract_check/prices.yaml` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/contract_check/proxy.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/contract_check/requirements.txt` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/contract_check/tests/__init__.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/contract_check/tests/example_service.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/contract_check/tests/test_check.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/eval/README.md` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/eval/suite.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/goal_scorer.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/__init__.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/agent.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/backend.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/llm.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/policy.md` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/policy.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/seed.json` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/seed_data.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/service.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/tests/conftest.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/tests/test_agent.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/tests/test_backend.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-01/harbour/tracing.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-02/README.md` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-02/policy_scorer.py` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/references/OP-02/retiring-decisions.jsonl` | untouched | Deployment.inc, verified by tests/test_pristine.py |
| `original/deployment-inc/UPSTREAM.md` | new | Provenance and licence of the imported files |
| `solution-op02/harbour/__init__.py` | untouched | Copy of the original, verified byte for byte by tests/test_harbour_copy.py |
| `solution-op02/harbour/agent.py` | modified | Carries a block of working rules in the prompt, the HARBOUR_RULES_OFF switch, and the rules left out as a span attribute; reads the first action in a reply, asks once when there is none, counts both; refuses a statement after a contact change and a money tool the record would wrongly allow, with the HARBOUR_INTERLOCKS_OFF switch and the refused calls on the span |
| `solution-op02/harbour/backend.py` | untouched | Copy of the original, verified byte for byte by tests/test_harbour_copy.py |
| `solution-op02/harbour/llm.py` | modified | Sends reasoning_effort, `none` when LLM_REASONING_EFFORT is absent and nothing when it is set but blank; defaults to gpt-5.6-luna through OpenRouter |
| `solution-op02/harbour/policy.md` | untouched | Copy of the original, verified byte for byte by tests/test_harbour_copy.py |
| `solution-op02/harbour/policy.py` | untouched | Copy of the original, verified byte for byte by tests/test_harbour_copy.py |
| `solution-op02/harbour/seed.json` | untouched | Copy of the original, verified byte for byte by tests/test_harbour_copy.py |
| `solution-op02/harbour/seed_data.py` | untouched | Copy of the original, verified byte for byte by tests/test_harbour_copy.py |
| `solution-op02/harbour/service.py` | untouched | Copy of the original, verified byte for byte by tests/test_harbour_copy.py |
| `solution-op02/harbour/tests/conftest.py` | untouched | Copy of the original, verified byte for byte by tests/test_harbour_copy.py |
| `solution-op02/harbour/tests/test_agent.py` | untouched | Copy of the original, verified byte for byte by tests/test_harbour_copy.py |
| `solution-op02/harbour/tests/test_backend.py` | untouched | Copy of the original, verified byte for byte by tests/test_harbour_copy.py |
| `solution-op02/harbour/tracing.py` | untouched | Copy of the original, verified byte for byte by tests/test_harbour_copy.py |
| `solution-op02/measure/__init__.py` | new | Marks the measurement folder as a package for the tests |
| `solution-op02/measure/harbour_env.py` | new | Loads Harbour and captures what its model calls returned |
| `solution-op02/measure/runner.py` | new | Runs the published cases, one folder of raw output per run, and records the interlocks left out and the calls they refused |
| `solution-op02/measure/decisions.py` | new | Derives each case's decision from its audit rows |
| `solution-op02/measure/agreement.py` | new | Compares a run's decisions against a reference |
| `solution-op02/measure/ledger.py` | new | Tokens, cost and wall time per case |
| `solution-op02/eval/__init__.py` | new | Marks the suite folder as a package for the tests |
| `solution-op02/eval/checks.py` | new | The gates and the report-only numbers over one run folder, R10 the calls the interlocks refused |
| `solution-op02/eval/thresholds.py` | new | Builds gate thresholds from several runs of one configuration |
| `solution-op02/eval/suite.py` | new | What `make eval` calls: run the cases, then check them |
| `solution-op02/eval/published_injection_map.json` | new | Third-party text described per case id for the published cases |
| `solution-op02/eval/checks.md` | new | What each gate counts, the threshold rule, the report and the exit codes |
| `solution-op02/eval/cases/open/cases.jsonl` | new | Cases whose run results may be looked at |
| `solution-op02/eval/cases/sealed/cases.jsonl` | new | Cases whose run results are held back |
| `solution-op02/eval/cases/replay.json` | new | Per case, the calls that reach its end state and the calls that must not |
| `solution-op02/eval/thresholds.json` | new | Gate thresholds measured from three runs of the retiring configuration on the suite's own cases |
| `tests/test_pristine.py` | new | Pristine check of `original/deployment-inc/` |
| `tests/test_runner.py` | new | Tests for the case runner |
| `tests/test_decisions.py` | new | Tests for the decision contract |
| `tests/test_agreement.py` | new | Tests for the agreement comparison |
| `tests/test_ledger.py` | new | Tests for the cost and latency arithmetic |
| `tests/test_harbour_copy.py` | new | Copy check of solution-op02/harbour/ and the reasoning field |
| `tests/test_agent_rules.py` | new | The working rules in the prompt and the switch that leaves them out |
| `tests/test_agent_reply.py` | new | Reading the first action in a reply, asking once when there is none, and the counts |
| `tests/test_agent_interlocks.py` | new | The two interlocks in front of the tool layer and the switch that leaves them out |
| `tests/test_eval_checks.py` | new | Tests for the gates and the report-only numbers |
| `tests/test_eval_thresholds.py` | new | Tests for the threshold rule |
| `tests/test_eval_suite.py` | new | Tests for `make eval` end to end |
| `tests/test_eval_cases.py` | new | The case-file contract, and the replay that proves each case |
| `tests/test_commands.py` | new | The short make targets and `scripts/reproduce.sh`, by structure |
| `tests/test_survival.py` | new | A model that never answers, eighty cases at once, and a service restart |
| `tests/test_package.py` | new | Checks of the manifest and the paired decisions against the run folders |
| `DECISIONS.md` | new | Choices that someone could reverse without knowing why |
| `results/raw/` | new | One folder per run: raw outputs and the files derived from them |
| `results/eval/` | new | One folder per run of the suite, with the case file it ran beside it |
| `results/probes/` | new | One dated folder per set of 20-token calls made to check a model name or a setting; not runs |
| `results/panel/` | new | The 96 published cases, copied line for line, on which the working rules' wording was settled; built without a model call |
| `results/manifest.json` | new | Every run folder under `results/raw/` and `results/eval/`, with its model, counts, tokens, cost and the folder it points at |
| `results/equivalence.jsonl` | new | Copy of `results/raw/2026-10-03_gpt-5.6-luna_four-rules_r2/equivalence.jsonl`, the final run with the lower agreement of the two |
| `Makefile` | new | Test, measurement and suite targets, the short targets that call them, and `serve` |
| `scripts/reproduce.sh` | new | One word per mode, handed to its make target |
| `requirements.txt` | new | The one package the offline tests need, pinned to the version they were run with |
| `.gitignore` | new | Repository hygiene, and the database and trace file `make serve` writes by default |
| `LICENSE` | new | Private licence, all rights reserved |
| `AGENTS.md` | new | Single rulebook for coding agents |
| `CLAUDE.md` | new | One line pointing to `AGENTS.md` |
| `OWNERSHIP.md` | new | This file |
| `README.md` | new | Repository overview |
| `ANALYSIS.md` | new | Where the two configurations decided differently and which was right, the prompt changes, which of them mattered, and what the suite cannot detect |
| `LANDSCAPE.md` | new | What existed for each part of the migration, and what was tried, kept and dropped |
| `MEMO.md` | new | One page to the VP of engineering: whether to ship and on what evidence, what changed and for whom, what can still go wrong and when to pause, what it costs, what to fund |
| `EXPERIMENT_LOG.md` | new | Dated log of the work |
