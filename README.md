# deployment-inc-solution-op02

A solution to Open Problem 02 (The Deprecation Notice) from the Deployment.inc Season 1 hiring challenge: migrating the Harbour loan-servicing agent off its retiring model snapshot onto a budget-class successor, and producing the evidence that its behaviour did not change.

Deployment.inc's own files are copied unchanged into `original/deployment-inc/`; their provenance and licence are in [original/deployment-inc/UPSTREAM.md](original/deployment-inc/UPSTREAM.md). Everything else in this repository is ours, listed file by file in [OWNERSHIP.md](OWNERSHIP.md).

## Commands

- `make test-original` — Deployment.inc's own offline Harbour suite, run from inside `original/deployment-inc/`.
- `make test` — our tests, including the pristine check of `original/deployment-inc/`.
- `make test-all` — both.
- `make run RUN_ID=…` — run the published cases against the configuration in the environment, writing `results/raw/<RUN_ID>/`.
- `make score RUN_ID=…` — decisions, agreement against the reference, ledger, policy report for that run.

