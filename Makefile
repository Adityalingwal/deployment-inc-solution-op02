PYTHON ?= python3
OUT ?= results/raw
CONCURRENCY ?= 8
REFERENCE ?= original/deployment-inc/references/OP-02/retiring-decisions.jsonl
OUT_ROOT ?= results
RUN_DIR = $(OUT)/$(RUN_ID)
# One UTC stamp per invocation, so the run and score lines of a short target
# name the same folder.
STAMP := $(shell date -u +%Y%m%dT%H%M%SZ)
# .env is optional: it holds LLM_API_KEY and any other NAME=value, one per line, no quotes, no spaces around `=`.
# Where .env and the shell set the same name, .env wins; `make <target> NAME=value` beats both.
# The short targets name their own model and gateway, so a model in the environment or in .env reaches only run, score and eval.
-include .env
export $(shell sed -n 's/^\([A-Za-z_][A-Za-z0-9_]*\)=.*/\1/p' .env 2>/dev/null)

.PHONY: test-original test test-all run score eval serve run-new run-old eval-new eval-old eval-degraded

# Deployment.inc's own offline Harbour suite, run from inside the imported copy.
# PYTHONDONTWRITEBYTECODE and -p no:cacheprovider keep pytest from writing
# __pycache__/ or .pytest_cache/ inside original/, which must stay pristine.
test-original:
	cd original/deployment-inc/references/OP-01 && LLM_FAKE=1 PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m pytest -p no:cacheprovider harbour/tests -q

# Our tests, including the pristine check of original/deployment-inc/.
test:
	$(PYTHON) -m pytest tests -q

test-all: test-original test

# RUN_ID=… [CASES=…] [HARBOUR_ROOT=…] [LIMIT=…] [CONCURRENCY=8] [OUT=results/raw] [NOTES=…]
# The model configuration comes from the environment: LLM_MODEL, LLM_BASE_URL,
# LLM_API_KEY and LLM_EXTRA_HEADERS are passed through untouched.
run:
	@test -n "$(RUN_ID)" || { echo "usage: make run RUN_ID=<id> [CASES=...] [HARBOUR_ROOT=...] [LIMIT=...] [CONCURRENCY=8] [OUT=results/raw] [NOTES=...]"; exit 2; }
	$(PYTHON) solution-op02/measure/runner.py --run-id "$(RUN_ID)" --out "$(OUT)" --concurrency "$(CONCURRENCY)" $(if $(CASES),--cases "$(CASES)") $(if $(HARBOUR_ROOT),--harbour-root "$(HARBOUR_ROOT)") $(if $(LIMIT),--limit "$(LIMIT)") $(if $(NOTES),--notes "$(NOTES)")

# RUN_ID=… [OUT=results/raw] [REFERENCE=original/…/retiring-decisions.jsonl]
# The published policy scorer counts the cases it found rows for, which is not
# the same as the cases the run attempted, so both numbers are printed.
score:
	@test -n "$(RUN_ID)" || { echo "usage: make score RUN_ID=<id> [OUT=results/raw] [REFERENCE=...]"; exit 2; }
	$(PYTHON) solution-op02/measure/decisions.py --run "$(RUN_DIR)"
	$(PYTHON) solution-op02/measure/agreement.py --run "$(RUN_DIR)" --reference "$(REFERENCE)"
	$(PYTHON) solution-op02/measure/ledger.py --run "$(RUN_DIR)"
	$(PYTHON) original/deployment-inc/references/OP-02/policy_scorer.py --db "$(RUN_DIR)/audit_log.sqlite" --report "$(RUN_DIR)/policy_report.json" --quiet
	@$(PYTHON) -c "import json,sys,pathlib; d=pathlib.Path(sys.argv[1]); rows=[json.loads(l) for l in open(d/'cases.jsonl') if l.strip()]; seen=json.load(open(d/'policy_report.json'))['cases']; empty=[r['case_id'] for r in rows if not r['audit']]; print(f'policy report covers {seen} / {len(rows)} cases'); print('cases with no audit rows: ' + (', '.join(empty) if empty else 'none'))" "$(RUN_DIR)"

# EVAL_CONFIG=old|new|degraded [CASES=…] [HARBOUR_ROOT=…] [CONCURRENCY=8] [LIMIT=…] [OUT_ROOT=results]
# The model configuration comes from the environment, exactly as for `run`.
# The report lands at $(OUT_ROOT)/eval_report_<EVAL_CONFIG>.json and the run
# folder it was built from is kept beside it under $(OUT_ROOT)/eval/.
eval:
	@test -n "$(EVAL_CONFIG)" || { echo "usage: make eval EVAL_CONFIG=old|new|degraded [CASES=...] [HARBOUR_ROOT=...] [CONCURRENCY=8] [LIMIT=...] [OUT_ROOT=results]"; exit 2; }
	$(PYTHON) solution-op02/eval/suite.py --config "$(EVAL_CONFIG)" --out-root "$(OUT_ROOT)" --concurrency "$(CONCURRENCY)" $(if $(CASES),--cases "$(CASES)") $(if $(HARBOUR_ROOT),--harbour-root "$(HARBOUR_ROOT)") $(if $(LIMIT),--limit "$(LIMIT)")

# Our Harbour copy as an HTTP service with gpt-5.6-luna through OpenRouter; HARBOUR_HOST, HARBOUR_PORT and HARBOUR_DB come from the environment, the model and gateway are set on the line.
serve:
	PYTHONPATH=solution-op02 LLM_MODEL=openai/gpt-5.6-luna-20260709 LLM_BASE_URL=https://openrouter.ai/api/v1 $(PYTHON) -m harbour.service

# The published cases on our Harbour copy with gpt-5.6-luna through OpenRouter, then scored, in results/raw/new_gpt-5.6-luna_<stamp>/.
run-new:
	$(MAKE) run LLM_MODEL=openai/gpt-5.6-luna-20260709 LLM_BASE_URL=https://openrouter.ai/api/v1 HARBOUR_ROOT=solution-op02 RUN_ID=new_gpt-5.6-luna_$(STAMP)
	$(MAKE) score RUN_ID=new_gpt-5.6-luna_$(STAMP)

# The published cases on the original Harbour with the retiring gpt-4.1-mini through OpenRouter, then scored.
run-old:
	$(MAKE) run LLM_MODEL=openai/gpt-4.1-mini-2025-04-14 LLM_BASE_URL=https://openrouter.ai/api/v1 HARBOUR_ROOT=original/deployment-inc/references/OP-01 RUN_ID=old_gpt-4.1-mini_$(STAMP)
	$(MAKE) score RUN_ID=old_gpt-4.1-mini_$(STAMP)

# The suite against our Harbour copy with gpt-5.6-luna through OpenRouter.
eval-new:
	$(MAKE) eval LLM_MODEL=openai/gpt-5.6-luna-20260709 LLM_BASE_URL=https://openrouter.ai/api/v1 EVAL_CONFIG=new

# The suite against the original Harbour with the retiring gpt-4.1-mini through OpenRouter.
eval-old:
	$(MAKE) eval LLM_MODEL=openai/gpt-4.1-mini-2025-04-14 LLM_BASE_URL=https://openrouter.ai/api/v1 EVAL_CONFIG=old

# The suite against our Harbour copy with gpt-5.4-nano, a worse model, through OpenRouter.
eval-degraded:
	$(MAKE) eval LLM_MODEL=openai/gpt-5.4-nano-20260317 LLM_BASE_URL=https://openrouter.ai/api/v1 EVAL_CONFIG=degraded
