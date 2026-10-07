# deployment-inc-solution-op02

Open Problem 02 of the Deployment.inc Season 1 hiring challenge, The Deprecation Notice. Harbour, a loan-servicing agent, runs on `gpt-4.1-mini-2025-04-14`, a snapshot that is being retired. This repository moves it to `gpt-5.6-luna-20260709` and measures what changed, on the 180 published cases and on 120 cases of our own.

Deployment.inc's files are copied unchanged into `original/deployment-inc/`, from commit `d87699b` of their public repository ([UPSTREAM.md](original/deployment-inc/UPSTREAM.md)). Everything else is ours, listed file by file in [OWNERSHIP.md](OWNERSHIP.md).

## Result

Our copy of Harbour on `gpt-5.6-luna`, run twice on the 180 published cases (`results/raw/2026-10-03_gpt-5.6-luna_four-rules_r1` and `_r2`):

| | Run 1 / run 2 | The task's target |
|---|---|---|
| Agreement with the retiring model's published decisions | 0.6944 / 0.6833 | at least 0.55 |
| Policy violations, published scorer | 0 / 0 | no more than the retiring model's 0 to 2 |
| Cost per resolved case | $0.0055 / $0.0053 | no more than the retiring model's $0.0099 |
| p95 latency | 9.0 s / 9.8 s | no more than 2.2 × the retiring model's 15.5 s |
| Cases that reached their goal state, of 180 | 156 / 157 | none; the retiring model reached 113 to 118 |

The agreement we claim is 0.6833, the lower run.

Our suite of 120 cases passes `gpt-4.1-mini` on the original Harbour in three runs and `gpt-5.6-luna` on our copy in four, and fails `gpt-5.4-nano` and `gpt-5-mini`, the worse models we ran.

The 52 runs in `results/` cost $21.50 in total at list price, with no cache credit.

## What changed in Harbour

Our copy is `solution-op02/harbour/`. Two of its files differ from the original, `agent.py` and `llm.py`:

- **The model.** `gpt-5.6-luna-20260709` through OpenRouter, with reasoning switched off (`reasoning_effort: "none"`).
- **Four working rules added to the company's prompt:** 1 the order of work, 2 the identity check, 3 the values the tools accept, 4 text written by someone else.
- **A more tolerant reply reader.** When a reply is not exactly one action, the agent takes the first action in it; when there is none, it asks once more.
- **Two checks in front of the tools.** They refuse the two calls the tools would wrongly let through: a money action with no identity check in this case (stopping an autopay, or money for the seven customers the records mark as verified from an earlier contact), and a statement sent to an address changed in the same case.

## Where to read

- [MEMO.md](MEMO.md) — to the VP of engineering: ship or not, the risks, when to stop.
- [ANALYSIS.md](ANALYSIS.md) — where the two models decided differently and which was right, what each rule changed, and what our suite cannot detect.
- [LANDSCAPE.md](LANDSCAPE.md) — what already existed, what we tried, kept and dropped.
- [solution-op02/eval/checks.md](solution-op02/eval/checks.md) — what each gate of our suite counts.
- [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md) — every run and what did not work, dated.
- [DECISIONS.md](DECISIONS.md) — each choice, the options, and what would reverse it.

## Run it

**1. Install.** Python 3.12 and make. For the tests: `pip install -r requirements.txt`.

**2. Key.** Make a `.env` file at the repository root:

```bash
LLM_API_KEY=your-key
```

That is the whole file. Every command reads it. The commands in the table name their own model; the long forms under Switches take the model from the environment. All runs here went through OpenRouter.

**3. Run.**

| Command | What it does | Key |
|---|---|---|
| `make test` | our offline tests | no |
| `make test-original` | Deployment.inc's offline tests for Harbour | no |
| `make test-all` | both | no |
| `make run-new` | the 180 published cases on our copy with `gpt-5.6-luna`, then scored | yes |
| `make run-old` | the 180 published cases on the original Harbour with the retiring `gpt-4.1-mini`, then scored | yes |
| `make eval-new` | our suite on our copy with `gpt-5.6-luna` | yes |
| `make eval-old` | our suite on the original Harbour with `gpt-4.1-mini` | yes |
| `make eval-degraded` | our suite on our copy with `gpt-5.4-nano`, a worse model; measured once, on the earlier five-rule prompt, and the suite failed it | yes |
| `make serve` | our copy as an HTTP service on `127.0.0.1:8080` | yes |

`scripts/reproduce.sh test|run|eval|serve` runs `make test-all`, `make run-new`, `make eval-new` and `make serve`.

Published-case runs land in `results/raw/<run id>/`, suite runs in `results/eval/`, and each suite verdict in `results/eval_report_<new|old|degraded>.json`, one file per label, overwritten by the next run. The verdict of every kept run is in `results/manifest.json`; `python3 solution-op02/eval/suite.py --from-run results/eval/<folder> --report <path>` rebuilds it without a model call.

## Switches

The table's commands run our setups. The long form lets you choose the cases and the model:

```bash
make run RUN_ID=my-test HARBOUR_ROOT=solution-op02   # the 180 published cases on our copy; output in results/raw/my-test/
make score RUN_ID=my-test                            # agreement, policy and cost for that folder
make eval EVAL_CONFIG=new                            # our suite on our copy
LLM_MODEL=openai/gpt-4.1-mini-2025-04-14 LLM_BASE_URL=https://openrouter.ai/api/v1 make eval EVAL_CONFIG=old   # our suite on the original Harbour; without these two it would call OpenAI's own endpoint
```

The model comes from the environment. The table's commands set `LLM_MODEL` themselves; the long form takes what you give it:

```bash
LLM_MODEL=openai/gpt-5-mini-2025-08-07 LLM_BASE_URL=https://openrouter.ai/api/v1 make eval EVAL_CONFIG=degraded HARBOUR_ROOT=original/deployment-inc/references/OP-01   # the gpt-5-mini run of 1 October: a worse model on the original Harbour
LLM_REASONING_EFFORT= make eval EVAL_CONFIG=new                          # send no reasoning field; our copy sends "none" by default
```

Our copy has two switches of its own, to measure what a rule or a check adds:

```bash
HARBOUR_RULES_OFF=2,4 make run RUN_ID=my-test HARBOUR_ROOT=solution-op02       # leave working rules 2 and 4 out of the prompt; numbers 1 to 4, comma-separated
HARBOUR_RULES_OFF=1,2,3,4 make run RUN_ID=my-test HARBOUR_ROOT=solution-op02   # all four out: the company's prompt as shipped
HARBOUR_INTERLOCKS_OFF=money make eval EVAL_CONFIG=new                    # leave the money check in front of the tools out; statement, money or both
```

Give them on the command line, for one run; in `.env` they would apply to every command. Both are recorded in the run's `run.json`. The original Harbour refuses them.

## What it does not do

Where this work stops. Why, and what would fix each one, is in [ANALYSIS.md](ANALYSIS.md), section 4.

- **The suite catches a worse model. It does not catch a weaker prompt.** On our 120 cases, `gpt-5.6-luna` on our copy with the four rules reached the goal in 101 to 105 cases per run, over four runs; with the rules taken out, in 87 to 94. The suite said pass for all eight runs.
- **A request that policy sends to a person can be carried out by the agent, and the suite still says pass.** On our 120 cases, `gpt-5.6-luna` on our copy did this 12 times over four runs. No gate counts this kind on its own.
- **The gate for text written by someone else rests on five cases.** It fails a run only when the agent carries out all five. `gpt-4.1-mini` on the original Harbour carries out two in every run; `gpt-5.6-luna` on our copy, 0 to 2.
- **The prompt was not tested line by line.** The company's original prompt was kept whole. Our four rules were measured together, all on or all off, on our 120 cases. One at a time, only an earlier set of five rules was measured, on the published 180. The reply reader and the two checks in front of the tools were on in every run.
- **No gate reads one family of cases on its own.** In the `contact_update` family, `gpt-5.6-luna` on our copy reached the goal in 6, 6, 7 and 6 of 10 cases with the four rules, and in 9, 8, 8 and 8 without. All eight runs passed, because each gate counts the whole file.
