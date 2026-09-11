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
