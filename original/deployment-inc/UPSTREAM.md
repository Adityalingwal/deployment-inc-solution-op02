# Upstream provenance

The files in this folder are copied unchanged from Deployment.inc's public Season 1 hiring-challenge repository, `https://github.com/Deployment-inc/Deployment.inc-Hiring-Problems`, at commit `d87699bb97de6504b33f681eed66918a4d433ba0`. That commit's `PINS.md` is dated 7 September 2026. The copy was made on 10 September 2026. Each copied file's path inside this folder is identical to its path in that repository; this `UPSTREAM.md` is the one file here with no upstream counterpart.

Licence: code under `references/` is MIT; the documents and cases are CC BY 4.0. See `LICENSE.md` in this folder. Copyright Deployment.inc.

Verification: `RELEASE_MANIFEST.json` in this folder is Deployment.inc's published SHA-256 list, and its own SHA-256 is `2748064afacbfda95641068c61e6fdb54d1eb5da895722306ee990085a5345dc`. `tests/test_pristine.py` at the repository root pins the manifest to that hash, recomputes every manifest-listed file in this folder against the manifest, and checks that nothing else is in the folder. Nothing copied into this folder is edited after import; this `UPSTREAM.md` is the only file here that is ours, and all other changes live outside this folder.

Copied:

- `LICENSE.md`
- `MODELS.md`
- `RELEASE_MANIFEST.json`
- `references/HARBOUR.md`
- `references/OP-01/goal_scorer.py`
- `references/OP-01/harbour/` (all files, including `tests/`)
- `references/OP-01/cases/`
- `references/OP-01/eval/`
- `references/OP-01/contract_check/` (all files, including `tests/`)
- `references/OP-02/` (all files)

Not copied: references for OP-03 to OP-06; OP-01's `README.md`, `contract.md` and `scripts/`; the problem statements; assets.
