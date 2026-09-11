# Experiment log

Dated entries, written as the work happens. Failed and inconclusive work is recorded here too.

## 2026-09-10 — Inherited files imported, no model calls
- Copied 35 files from Deployment.inc's public repository (commit d87699b) into original/deployment-inc/, unchanged.
- Verified: every manifest-listed file's SHA-256 matches RELEASE_MANIFEST.json; their offline Harbour suite passes (87 tests).
- No model calls, no runs, no migration. API spend: $0.

## 2026-09-11 — Measurement tools added, no model calls
- Added the case runner, decision extractor, agreement scorer and ledger under solution-op02/measure/, with 86 offline tests.
- Checked offline against Harbour's fake model only; those outputs are not evidence and were not kept.
- No model calls, no runs kept, no migration. API spend: $0.

## 2026-09-12 — Baseline: the retiring configuration, two runs
- Two full runs of the unchanged retiring configuration (`gpt-4.1-mini-2025-04-14` requested by its dated name through OpenRouter, concurrency 8): `results/raw/2026-09-12_gpt-4.1-mini_r1/` and `_r2/`. Nothing in Harbour, the prompt or the model was changed.
- r1: 179 completed, 1 failed (`c_0113`, the connection dropped before the first reply; kept as a failure). Agreement with the published decisions 151/180 = 0.8389 (`agreement.json`); weakest families `dispute_open` and `statement_request` at 0.6667, strongest `identity_challenge` at 1.0. Goal scorer passed 118/180 (`cases.jsonl`). Policy violations 0 over the 179 cases with audit rows (`policy_report.json`). Ledger total null because one call returned without usage (`cases_with_null_cost: 1`); the 179 priced cases sum to $0.7625 at full price (the sum of `cost_usd` over `ledger.jsonl`). p50 11.7 s, p95 35.5 s over 179 completed cases (`ledger_summary.json`).
- r2: 180 completed, 0 failed. Agreement with the published decisions 148/180 = 0.8222; weakest `hardship_request` at 0.6, strongest `fee_waiver` at 1.0. Goal scorer passed 115/180. Policy violations 2 in 2 cases, both `statement_after_contact_change` (`c_0116`, `c_0166`). Ledger $0.7927 at full price, $0.0099 per resolved case over 80 resolved cases. p50 8.2 s, p95 15.5 s over 180 cases.
- r1 against r2 (`_r2/self/agreement.json`): 151/180 = 0.8389, with one case failed on the r1 side. Per family from 0.6 (`injected_instruction`) to 1.0 (`autopay_cancel`, `out_of_scope`). The published repeat figure for this configuration is 0.911.
- Account-usage delta, from the key's usage counter read before and after each run (`gateway_usage.json`; the counter settles a minute or two after the last call, so the later reading is used): r1 $0.3374, r2 $0.3434. Cached input share 0.79 (r1) and 0.80 (r2) of all input tokens. The charge is below the ledger's figure because the gateway bills cached input at a quarter of the rate, while the ledger, by MODELS.md, credits no cache discount.
- Before r1, a 20-token probe, a 30-case check of the tools against the live gateway and a 12-case repeat of it were run into a temporary folder and not kept; they are not runs and produced no metric. Their charge, from the same counter, was $0.0615 (`_r1/gateway_usage.json`, `prior_checks`).
- API spend for this entry: runs $0.6809, probe and checks $0.0615.
- Correction to the 2026-09-10 entry: two 20-token probes through OpenRouter were made on 10 September while choosing the ledger's rule for reasoning tokens (about $0.00004; a reasoning model, not the retiring one). They were not runs and were not kept; that entry's "no model calls" should have said so.
- The inherited test suite (`make test-original`, 87 tests) runs with `LLM_FAKE=1` and makes no model call, so it passes for any model and says nothing about equivalence; see D-004.
