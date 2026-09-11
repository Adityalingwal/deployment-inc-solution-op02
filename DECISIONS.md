# Decisions

Choices that someone could reverse without knowing why, with the alternative that was rejected. Newest last.

## D-001 — Reasoning tokens are billed at the output rate, per the provider's counting convention (2026-09-11)
Decision: cost per call = (input × input rate + billable output × output rate) / 1,000,000, where billable output = completion tokens plus reasoning tokens when the provider reports them separately (OpenRouter, observed 10 September 2026), and completion tokens alone when the provider already includes reasoning in them (OpenAI direct, per its reasoning guide). Cached input is charged at the full rate. The convention is recorded per run and re-checked with a probe before each new host is used; an unknown provider yields a null cost, not a guess. This ledger is a development estimate; the graded cost comes from the authoritative gateway ledger.
Why: OpenAI bills reasoning tokens as output. A gateway that reports completion tokens without reasoning under-counts a reasoning model by its whole reasoning budget; adding reasoning where it is already included double-counts. MODELS.md credits no cache discount.
Rejected: pricing from completion tokens alone everywhere (the upstream proxy's behaviour); adding reasoning everywhere.
Where: solution-op02/measure/ledger.py

## D-002 — The decision contract follows the published file, not the database (2026-09-11)
Decision: a decision is the ordered list of successful state-changing calls with their arguments — the nine tools that move money, change an obligation, write to the customer's record or send something to the customer — plus whether the case escalated and whether it committed. `verify_identity`, `lookup_loan` and `payment_history` are excluded, `verify_identity` among them even though it writes to the database. `escalate` and `commit` are flags and never appear in the tool list. Numeric arguments compare by value, so 100 and 100.0 are the same amount; a string is never a number and a boolean is never the number one.
Why: agreement is only meaningful against `retiring-decisions.jsonl` as published, and that file lists none of the three read-only tools.
Rejected: "every tool that writes a row" — that would count verification and make every case disagree with the reference.
Where: solution-op02/measure/decisions.py

## D-003 — One cases file per run, run folders named date_model_rN (2026-09-11)
Decision: each run writes one folder under `results/raw/`, named `<date>_<model>_r<n>` where `r<n>` is the repeat number of the same configuration, holding one `cases.jsonl` line per case plus the run's audit database, trace export and `run.json`. A run id must be a single path component and an existing folder is never written into.
Why: it matches the upstream file conventions; one `cases.jsonl` per run stays readable and diffable; repeats (`r1`, `r2`) make agreement of a configuration with itself a first-class measurement rather than an afterthought.
Rejected: one file per case, which would put thousands of files across runs into the repository.
Where: solution-op02/measure/runner.py
