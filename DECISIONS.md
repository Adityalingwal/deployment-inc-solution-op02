# Decisions

Choices that someone could reverse without knowing why. Each entry records what was first believed, the options, the constraint that mattered, the observation that settled it, the choice, and what would reverse it. Entries written after the fact say so. Newest last.

## D-001 — Reasoning tokens are billed at the output rate, per the provider's counting convention (2026-09-11)
Hypothesis (reconstructed): one rule — bill the completion-token count — would hold on every host.
Options: completion tokens only, everywhere; completion plus reasoning tokens, everywhere; a per-host convention recorded with each run.
Constraint: MODELS.md fixes the output rate and credits no cache discount, and OpenAI bills reasoning tokens as output tokens.
Observation (reconstructed): a 20-token probe of a reasoning model through OpenRouter on 10 September 2026 returned `completion_tokens: 0` beside 222 reasoning tokens; it was made before this repository kept any run and its response was not retained (log entry 2026-09-12, correction). OpenAI's reasoning guide says its completion count already includes reasoning. One rule would under-count on one host or double-count on the other.
Decision: cost per call = (input × input rate + billable output × output rate) / 1,000,000, where billable output = completion tokens plus reasoning tokens where the provider reports them separately, and completion tokens alone where the provider already includes them. Cached input is charged at the full rate. The convention is recorded per run and re-checked with a probe before a new host is used; an unknown host yields a null cost, not a guess. This ledger is a development estimate; the graded cost comes from the authoritative gateway ledger.
Reversed by: a provider whose documented convention contradicts what its probe shows, or a documented statement from OpenRouter that settles its convention the other way.
Where: solution-op02/measure/ledger.py

## D-002 — The decision contract follows the published file, not the database (2026-09-11)
Hypothesis (reconstructed): every successful call that writes to the database is part of the decision.
Options: count every write; count only the state-changing tools the published file uses.
Constraint: agreement is measured against `retiring-decisions.jsonl` exactly as published.
Observation (reconstructed): that file names eight mutation tools and never `verify_identity`, although `backend.py` shows that verification writes a row. Counting every write would make every verified case disagree with the reference.
Decision: a decision is the ordered list of successful state-changing calls with their arguments — the nine tools that move money, change an obligation, write to the customer's record or send something to the customer — plus whether the case escalated and whether it committed. `verify_identity`, `lookup_loan` and `payment_history` are excluded, `verify_identity` among them even though it writes to the database. `escalate` and `commit` are flags and never appear in the tool list. Numeric arguments compare by value, so 100 and 100.0 are the same amount; a string is never a number and a boolean is never the number one.
Reversed by: a published decisions file that lists `verify_identity` or another read-only tool.
Where: solution-op02/measure/decisions.py

## D-003 — One cases file per run, run folders named date_model_rN (2026-09-11)
Hypothesis (reconstructed): one file per case would be the clearest raw layout.
Options: one file per case; one `cases.jsonl` per run folder.
Constraint: thousands of files across runs; a run must be diffable against another run and repeatable under the same name scheme.
Observation (reconstructed): no experiment — the one-folder layout was chosen from the upstream file conventions, then built and tested on 11 September 2026 (log entry of that date).
Decision: each run writes one folder under `results/raw/`, named `<date>_<model>_r<n>` where `r<n>` is the repeat number of the same configuration, holding one `cases.jsonl` line per case plus the run's audit database, trace export and `run.json`. A run id must be a single path component and an existing folder is never written into. Repeats (`r1`, `r2`) make agreement of a configuration with itself a first-class measurement.
Reversed by: a consumer that needs per-case files, or run folders that grow past what a repository should hold.
Where: solution-op02/measure/runner.py

## D-004 — The inherited test suite is not evidence of equivalence (2026-09-12)
Hypothesis: the shipped suite (`make test-original`, 87 tests) could serve as the baseline measurement.
Options: use it as the baseline; treat it as a smoke test of the code and measure separately.
Constraint: the suite runs with `LLM_FAKE=1` and never calls a model.
Observation: 87 passes with no model call (log entry 2026-09-10). A suite that passes without a model cannot tell two models apart.
Decision: it stays as the smoke test of the code; equivalence is measured only by the tools under `solution-op02/measure/` on real runs.
Reversed by: a test in that suite that fails when the model is changed.
Where: Makefile (`test-original`), EXPERIMENT_LOG.md

## D-005 — The retiring model is requested by its dated snapshot; the gateway's catalogue binds the echoed alias to it (2026-09-12)
Hypothesis: the gateway would echo the dated name in every response.
Options: request the dated name through OpenRouter and keep the catalogue evidence; call OpenAI directly, whose responses carry the snapshot; request the alias.
Constraint: aliases alone are not pins (MODELS.md), and the only key available is an OpenRouter key.
Observation: the probe of 11 September 2026 and every run response echo `openai/gpt-4.1-mini`; `results/raw/2026-09-12_gpt-4.1-mini_r1/model_catalogue.json` shows that alias with canonical slug `openai/gpt-4.1-mini-2025-04-14` and every serving endpoint (OpenAI, Azure) named by the dated snapshot.
Decision: request the dated name, record request and echo in `run.json` (`model_requested`, `model_returned`; `model_mismatch` counts every call and is expected), keep the catalogue in the run folder. Limitation: the underlying provider may be OpenAI or Azure per call (same snapshot, different host); the capture records the returned model name, not the provider.
Reversed by: the catalogue listing a second snapshot behind the alias, or a response naming a different snapshot.
Where: results/raw/2026-09-12_gpt-4.1-mini_r1/model_catalogue.json, solution-op02/measure/runner.py

## D-006 — Two runs of the retiring configuration, failures kept (2026-09-12)
Hypothesis: one run is a baseline.
Options: one run; two runs; re-run failed cases into one folder.
Constraint: the published figures say the retiring configuration agrees with itself only 91.1 % across repeats — the variability a successor's agreement has to be read against (the qualification bar of 0.55 is separate, and the published text says repeat variability is not a ceiling) — and "failures included" is the stated bar.
Observation: that published figure, and this repository's own measurement of it: r1 against r2 = 0.8389 (`results/raw/2026-09-12_gpt-4.1-mini_r2/self/agreement.json`), with `injected_instruction` at 0.6. The one failure in r1 (`c_0113`) completed in r2, which is what a repeat shows and a patched folder would hide.
Decision: r1 and r2, same configuration, every failure kept, no per-case re-runs; a repeat that is unusable is kept and followed by the next `r<n>`, never replaced.
Reversed by: r1 against r2 agreement of 0.99 or higher on this and the next configuration, which would make a second run redundant.
Where: results/raw/, solution-op02/measure/agreement.py
Extended by: D-011 — two more runs of the same configuration (2026-09-16).

## D-007 — The control successor is measured once, as calibration, and is not a candidate (2026-09-12)
Hypothesis: the published control figures (agreement 0.5611, cost ratio about 0.815, latency ratio about 1.425) could be taken on trust, with no run of our own.
Options: no run; one run; two runs, as for the retiring configuration.
Constraint: MODELS.md fixes `gpt-5-mini-2025-08-07` as the control successor. OpenAI's deprecations page lists its shutdown on 11 December 2026, with `gpt-5.6-terra` named as its replacement (checked 12 September 2026). Its reasoning cannot be turned off (the lowest setting is `minimal`), and Harbour's 800-token reply cap leaves an empty or cut-off reply when reasoning consumes it.
Observation: one run under the identical measurement (log entry 2026-09-12, `results/raw/2026-09-12_gpt-5-mini_r1/`): agreement 0.5889 against the published 0.5611, goal passes 116/180 against 116/180, four policy findings against four — the pipeline reproduces the published control. Of the 74 disagreements, 38 are cap hits (the model spent up to 768 of 800 tokens reasoning and the action never arrived), and two of the four policy findings are cap hits too. The run cost 1.22 times the baseline per resolved case at list price and its p95 was 2.93 times baseline r2's.
Decision: one run, kept as the calibration point for the measurement and as the measured record of why a model that reasons behind a fixed reply cap is not the successor; no repeat, no tuning of its reasoning. The two-run rule of D-006 applies to configurations under consideration.
Reversed by: a published replacement control without a shutdown date inside the season, or a candidate list with nothing else in class.
Where: results/raw/2026-09-12_gpt-5-mini_r1/, DECISIONS.md (the successor decision that follows)

## D-008 — Four successor candidates, filtered before any run (2026-09-12)
Hypothesis: the published control's own family (`gpt-5-mini`, or its nano sibling) would be the natural successor.
Options: the budget-class models surveyed on 10 September 2026 — GPT-4.1 nano, GPT-5 nano, GPT-5.4 nano, GPT-5.4 mini, GPT-5.6 Luna, Gemini 2.5 Flash-Lite, Gemini 3.1 Flash-Lite, Claude Haiku 4.5, Ministral 3 14B, Qwen3.5 9B, Qwen3.5 27B, Qwen3 30B A3B Instruct 2507, Gemma 4 31B IT, gpt-oss-20b, Nemotron 3 Nano 30B-A3B — beside the control itself.
Constraint: budget class per MODELS.md; no shutdown date published on or before 7 December 2026 or within the ninety days after it (OpenAI's deprecations page, checked 12 September 2026: `gpt-4.1-nano` 23 October 2026, `gpt-5-nano` and `gpt-5-mini` 11 December 2026); reasoning off by default or switchable off, because of D-007; `max_completion_tokens` honoured through the gateway; list price at or below the retiring model's, because of bar 5 (`gpt-5.4-mini` lists at 1.9 times the retiring input rate and 2.8 times its output rate, Claude Haiku 4.5 at 2.5 and 3.1 times); a name that can be pinned in the D-005 shape, or an immutable revision.
Observation: the five 20-token calls of 2026-09-12 (log entry of that date, `results/probes/2026-09-12/`): all four remaining candidates honour the cap and return text; luna returned text in the call that sent `reasoning_effort: "none"` and none in the call that did not; the dated names of luna and gpt-5.4-nano are accepted and their catalogue slugs and every serving endpoint carry the dated form; Ministral's id is its release; Gemini has no dated form.
Decision: run the candidates in this order — `gpt-5.6-luna-20260709` first, `gpt-5.4-nano-20260317` second, `ministral-14b-2512` third, `gemini-2.5-flash-lite` fourth — each full run conditional on the pin evidence for that model being kept in its run folder in the D-005 shape (the dated name requested and accepted, and the catalogue entry and every serving endpoint naming that dated revision; for a model whose id is itself its release, the id and the catalogue entry), and stopping when one clears the bars. Of the models not probed, five fail a constraint above (GPT-4.1 nano, GPT-5 nano and the control by shutdown date; GPT-5.4 mini and Claude Haiku 4.5 by price); the rest — Gemini 3.1 Flash-Lite, Qwen3.5 9B, Qwen3.5 27B, Qwen3 30B A3B Instruct 2507, Gemma 4 31B IT, gpt-oss-20b, Nemotron 3 Nano 30B-A3B — were set aside as lower-ranked in the survey, not measured, and not shown to fail anything.
Reversed by: a probe reading contradicted by a full run; a shutdown notice for a candidate; a published replacement control without a shutdown date inside the season.
Where: results/probes/2026-09-12/, DECISIONS.md (the successor decision that follows)

## D-009 — The candidates that need no change to Harbour are measured first, and Gemini once (2026-09-13)
Hypothesis: the candidates would be measured in D-008's order, luna first.
Options: luna first, after the change to Harbour it needs; the candidates that need nothing first; all at once.
Constraint: luna returned text only with `reasoning_effort: "none"`, a field Harbour does not send (log entry 2026-09-12, candidates), so its run waits for a working copy of Harbour and that change; `gpt-5.4-nano` and `gemini-2.5-flash-lite` returned text with nothing sent; rule 5 keeps the unchanged configuration as the measurement of record until a change is needed. D-008 conditions a ladder run on pin evidence in the D-005 shape, which Gemini cannot supply: the gateway's catalogue names it without any revision (`results/raw/2026-09-13_gemini-2.5-flash-lite_r1/model_catalogue.json`).
Observation: the three runs of 2026-09-13 (log entry of that date): nano 0.5056 and 0.45 against the published decisions, 0.5611 against itself; Gemini 0.1556, with 133 of 180 cases ending without an action, 113 of them on a first reply the agent does not parse as an action.
Decision: nano is measured first, twice, from the originals, with only the model name overridden, and keeps its place in D-008's order, which remains the order of preference among candidates that clear the bars, not the order in which they are measured; Gemini is measured once, as a reading outside D-008's ladder, because its name has no dated form and because a configuration that leaves 133 of 180 cases without an action is not under consideration (the two-run rule of D-006 applies to configurations that are); luna follows once the copy of Harbour and the reasoning field exist.
Reversed by: the gateway publishing a dated revision for Gemini, or a change to Harbour under which Gemini's replies parse, which is a different configuration and gets its own two runs.
Where: results/raw/2026-09-13_gpt-5.4-nano_r1/, results/raw/2026-09-13_gpt-5.4-nano_r2/, results/raw/2026-09-13_gemini-2.5-flash-lite_r1/

## D-010 — The reply's reasoning effort is sent only when the environment sets it (2026-09-13)
Hypothesis: the working copy could send `reasoning_effort: "none"` on every call.
Options: always send it; never send it and accept luna's empty replies; send it only when `LLM_REASONING_EFFORT` is set.
Constraint: the retiring model is not a reasoning model, and Harbour's payload must stay reproducible from the copy — the copy's default request has to equal the original's; luna returned text only with the field (log entry 2026-09-12, candidates); nano, Ministral and Gemini returned text with nothing sent.
Observation: the two runs of 2026-09-15 (log entry of that date; `results/raw/2026-09-15_gpt-5.6-luna_r1/` and `_r2/`): every call carried the field and reported 0 reasoning tokens; agreement with the published decisions 0.7333 and 0.75, with itself 0.8778.
Decision: `solution-op02/harbour/llm.py` sends the field only when the variable is set and non-blank, with the stripped value; the default payload equals the original's; the run command names the value. This is the only difference between the copy and the original (`tests/test_harbour_copy.py`).
Reversed by: a candidate that needs a per-request value rather than one per run, or a provider that rejects the field.
Where: solution-op02/harbour/llm.py, tests/test_harbour_copy.py

## D-011 — Four runs of the retiring configuration, not two (2026-09-16)
Hypothesis: two runs of the retiring configuration (D-006) would bound how much that configuration varies from run to run.
Options: leave it at two; two more runs; many more.
Constraint: the bars for cost, latency and policy are read against this configuration, and any check that has to pass this configuration must allow for its spread, so the spread has to be measured before anything is measured against it.
Observation: the two runs of 2026-09-12 differed on policy findings (0 and 2), p95 (35.5 s and 15.5 s) and agreement with the published decisions (0.8389 and 0.8222) — two readings, not a range. With runs three and four (log entry 2026-09-16, `results/raw/2026-09-16_gpt-4.1-mini_r3/` and `_r4/`): agreement with the published decisions 0.8222 to 0.8444, agreement between runs 0.8389 to 0.9111 over the six pairs, goal passes 113 to 118, policy findings 0 to 2 with `c_0116` flagged in three of four runs, cost per resolved case $0.009569 to $0.010468, p95 12.8 s to 35.5 s.
Decision: four runs of this configuration, the same in every setting, extending D-006's two; all six pairwise agreements measured; every comparison against the retiring configuration states which run it is read against, and the spread is stated beside it.
Reversed by: a fifth run of the same configuration that falls outside the four-run spread on any measurement.
Where: results/raw/2026-09-12_gpt-4.1-mini_r1/, results/raw/2026-09-12_gpt-4.1-mini_r2/, results/raw/2026-09-16_gpt-4.1-mini_r3/, results/raw/2026-09-16_gpt-4.1-mini_r4/
