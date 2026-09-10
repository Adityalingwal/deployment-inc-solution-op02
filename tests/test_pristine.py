"""Pristine check for the inherited files under original/deployment-inc/.

The folder holds Deployment.inc's own files, copied unchanged from their public
repository at commit d87699bb97de6504b33f681eed66918a4d433ba0, plus one file of
ours (UPSTREAM.md). These tests fail if any inherited byte changes, if a file
disappears, if an unexpected file appears, or if the manifest itself is swapped.

Standard library and pytest only. Nothing here reads the upstream clone: the
repository has to be able to verify itself on a clean machine.
"""

import hashlib
import json
from pathlib import Path

ORIGINAL = Path(__file__).resolve().parents[1] / "original" / "deployment-inc"
MANIFEST = ORIGINAL / "RELEASE_MANIFEST.json"

# SHA-256 of original/deployment-inc/RELEASE_MANIFEST.json, computed on
# 10 September 2026 from board commit d87699b.
MANIFEST_SHA256 = "2748064afacbfda95641068c61e6fdb54d1eb5da895722306ee990085a5345dc"

# Files ours to own inside that folder, i.e. not covered by the manifest.
OURS = {"UPSTREAM.md"}

# The 34 board-relative paths we imported that have a hash in the manifest.
# Listed explicitly so that a silently missing file fails too.
EXPECTED_FILES = (
    "LICENSE.md",
    "MODELS.md",
    "references/HARBOUR.md",
    "references/OP-01/cases/README.md",
    "references/OP-01/cases/cases.jsonl",
    "references/OP-01/contract_check/README.md",
    "references/OP-01/contract_check/__init__.py",
    "references/OP-01/contract_check/check.py",
    "references/OP-01/contract_check/otel_collector.py",
    "references/OP-01/contract_check/prices.yaml",
    "references/OP-01/contract_check/proxy.py",
    "references/OP-01/contract_check/requirements.txt",
    "references/OP-01/contract_check/tests/__init__.py",
    "references/OP-01/contract_check/tests/example_service.py",
    "references/OP-01/contract_check/tests/test_check.py",
    "references/OP-01/eval/README.md",
    "references/OP-01/eval/suite.py",
    "references/OP-01/goal_scorer.py",
    "references/OP-01/harbour/__init__.py",
    "references/OP-01/harbour/agent.py",
    "references/OP-01/harbour/backend.py",
    "references/OP-01/harbour/llm.py",
    "references/OP-01/harbour/policy.md",
    "references/OP-01/harbour/policy.py",
    "references/OP-01/harbour/seed.json",
    "references/OP-01/harbour/seed_data.py",
    "references/OP-01/harbour/service.py",
    "references/OP-01/harbour/tests/conftest.py",
    "references/OP-01/harbour/tests/test_agent.py",
    "references/OP-01/harbour/tests/test_backend.py",
    "references/OP-01/harbour/tracing.py",
    "references/OP-02/README.md",
    "references/OP-02/policy_scorer.py",
    "references/OP-02/retiring-decisions.jsonl",
)

# Cache and OS noise that git ignores anyway. This is the only thing the
# inventory test skips; it is deliberately stricter than .gitignore otherwise.
NOISE_DIRS = {"__pycache__", ".pytest_cache"}
NOISE_NAMES = {".DS_Store"}
NOISE_SUFFIX = ".pyc"


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _is_noise(path):
    if NOISE_DIRS & set(path.parts):
        return True
    return path.name in NOISE_NAMES or path.suffix == NOISE_SUFFIX


def test_every_original_file_matches_manifest():
    """Each imported file still hashes to the value the manifest published."""
    manifest_files = _load_manifest()["files"]
    problems = []
    for rel in EXPECTED_FILES:
        path = ORIGINAL / rel
        if not path.is_file():
            problems.append(f"{rel}: missing from original/deployment-inc/")
            continue
        expected = manifest_files.get(rel)
        if expected is None:
            problems.append(f"{rel}: no entry in RELEASE_MANIFEST.json")
            continue
        actual = _sha256(path)
        if actual != expected:
            problems.append(f"{rel}: sha256 {actual} != manifest {expected}")
    assert not problems, "original files differ from the manifest:\n" + "\n".join(
        problems
    )


def test_no_unexpected_files_in_original():
    """The folder holds exactly the import plus UPSTREAM.md — nothing else."""
    found = set()
    for path in ORIGINAL.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ORIGINAL)
        if _is_noise(rel):
            continue
        found.add(rel.as_posix())
    expected = set(EXPECTED_FILES) | {"RELEASE_MANIFEST.json"} | OURS
    unexpected = sorted(found - expected)
    missing = sorted(expected - found)
    assert not unexpected and not missing, (
        "original/deployment-inc/ inventory is wrong:\n"
        f"  unexpected files: {unexpected}\n"
        f"  missing files: {missing}"
    )


def test_manifest_is_the_published_one():
    """The manifest excludes itself (self_excluded: true), so it cannot hash
    itself; this one file is pinned by its own SHA-256, taken from board commit
    d87699b. Without this pin, a swapped manifest plus edited files would pass
    tests 1 and 2."""
    assert MANIFEST.is_file(), f"missing {MANIFEST}"
    actual = _sha256(MANIFEST)
    assert actual == MANIFEST_SHA256, (
        f"RELEASE_MANIFEST.json sha256 {actual} != published {MANIFEST_SHA256}"
    )
    manifest = _load_manifest()
    assert manifest["hash_algorithm"] == "sha256", (
        f"unexpected hash_algorithm {manifest['hash_algorithm']!r}"
    )
    assert manifest.get("self_excluded") is True, (
        "manifest no longer declares self_excluded: true"
    )
