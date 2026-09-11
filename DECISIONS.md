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

