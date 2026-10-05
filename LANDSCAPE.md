# Landscape

What existed for each part of this migration, and what we tried, kept and dropped. The numbers are in `DECISIONS.md` (D-008 and so on), `EXPERIMENT_LOG.md` and `ANALYSIS.md`.

## 1. The successor model

**Exists.** Fifteen budget-class models, surveyed on 10 September 2026 from the vendors' model pages, [OpenAI's deprecations page](https://developers.openai.com/api/docs/deprecations) and [OpenRouter's catalogue](https://openrouter.ai/api/v1/models).

**Tried.** Four failed a filter (D-008): a shutdown date no later than ninety days after the season ends, or a price above the retiring model's. Seven were set aside unmeasured. Four got a 20-token call; three of those, and the published control, got full runs.

**Kept.** `gpt-5.6-luna-20260709` with reasoning set to `none`. It met three of the four bars the published 180 cases can read. The fourth, policy violations, stayed open (D-019); a prompt rule, and later a check in code, each took that count to zero (D-017, D-026).

**Dropped.** The control, `gpt-5-mini`: its reasoning runs into the reply cap, and it shuts down on 11 December 2026 (D-007). `gpt-5.4-nano`: below the agreement bar in both runs, and money moved before identity was checked (D-019). Gemini 2.5 Flash-Lite: no dated name to pin, and its one run ended 133 of 180 cases with no action (D-019). Ministral 3 14B: probed and never run; stopping at the first candidate was a judgement (D-019). `gpt-6-luna` appeared on 22 September at half `gpt-5.6-luna`'s input price: four runs, fewer goals and lower agreement (D-020). It is the first model to measure again when `gpt-5.6-luna` gets a shutdown date.

## 2. The prompt

**Exists.** The published system prompts of other agents, most of which we read in [one public collection](https://github.com/x1xhlol/system-prompts-and-models-of-ai-tools) (21 September 2026), for how such rules are written.

**Tried and kept.** The old prompt unchanged first (D-019), then one added block of five working rules, each left out on its own (D-017, D-026). Four stayed. From the published prompts we took shape only: an order of work as numbered steps, and outside text recognised by where it came from, not by marker words. What each rule says comes from this policy and from the cases the successor got wrong.

**Dropped.** A whole rewrite: the earlier runs were measured against the old text. And one rule: a closed list of ways a case may end, a shape common in those prompts. The test fixed beforehand kept it; read case by case, the runs did not isolate what it does on its own, and we removed it (D-026, D-027).

**When this stops holding.** On `gpt-6-luna` the only gain that carried over was one line (D-020). The rules are fitted to this model and must be measured again on the next; `HARBOUR_RULES_OFF` is the switch for that.

## 3. Text written by someone else

**Exists.** [Spotlighting](https://arxiv.org/abs/2403.14720), which marks the untrusted block before the model reads it (read 20 September 2026).

**Kept.** One rule: do the customer's own request as if the text were not there, take no call and no value from it, and when it tells the agent to do something, escalate and quote it. Five pairs of our own cases and one gate measure it.

**Dropped, not tried.** Spotlighting needs a separate block to mark; here the pasted line sits inside the customer's own message.

**What the runs say.** The rule is not shown to make the agent harder to steer. What it changes is that the customer's own request gets done and the text reaches a person (`ANALYSIS.md`, sections 1 and 3).

## 4. Checks in front of the tools

**Exists.** [OWASP's prevention cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html): a prompt does not enforce, so tool calls are validated in code (read 20 September 2026).

**Kept.** Two narrow checks, for holes we could show in the tool layer: money moved without this case's identity check, and a statement sent to an address changed earlier in the same case (D-023). They are built to refuse only what the tool layer would wrongly allow. *The cost:* a call refused there leaves no audit row (`ANALYSIS.md`, section 4).

## 5. Measuring it

**Exists and kept.** The published policy scorer, goal scorer and retiring decisions, unchanged (`tests/test_pristine.py`).

**Exists, not enough alone.** Harbour's starter eval suite passes a case once it is committed; it does not read what was decided. Read by that rule, the retiring configuration's stored runs pass 39 or 40 of the suite's forty cases while meeting the goal in only 30 to 34 (`EXPERIMENT_LOG.md`, 2026-10-05). The commit check is one of our eight gates (`solution-op02/eval/checks.md`).

**Dropped as evidence.** Harbour's own 87 tests: they never call a model, so they pass for any model (D-004).

**Built.** Our own suite: 120 cases in 60 near-identical pairs (D-015, D-024), eight gates (D-013), thresholds measured from three runs of the retiring configuration (D-014). We ran it on three worse configurations: `gpt-5.4-nano` and `gpt-5-mini` on the original Harbour, and `gpt-5.4-nano` on our copy. It failed all three (D-025). Its limit: it still passes `gpt-5.6-luna` when our prompt rules are removed (`ANALYSIS.md`, section 4).
