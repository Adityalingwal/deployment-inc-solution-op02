#!/usr/bin/env python3
"""Turn several runs of one configuration on one case file into gate thresholds.

A threshold has to allow for how much a configuration varies from run to run,
or a suite rejects the very configuration it was built from. The rule: take the
worst value the runs showed, widen it by two standard errors of a share, and
round outwards.

    worst      the highest count for a `failure` gate, the lowest for `success`
    p          worst / n, where n is the number of cases that gate looks at
    SE         sqrt(p * (1 - p) / n)
    margin     2 * SE * n, in cases; zero when p is 0 or 1, and zero when n is 0
    failure    threshold = min(n, floor(worst + margin)); a run passes at or below
    success    threshold = max(0, ceil(worst - margin)); a run passes at or above

The zero gates get no threshold: their bar is zero whatever any run showed.

Every folder must be the same configuration on the same case file — the caller
asserts the configuration, and the case file is checked by its sha256 and its
case count. Two folders are the fewest that say anything about spread.

    python3 solution-op02/eval/thresholds.py --runs <folder> <folder> … \
        [--cases <file>] --out <path>

`--out` is required and has no default, so no run of this program can calibrate
the suite by accident.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import checks  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]

#: Two standard errors of a share. Wide enough that the configuration the
#: thresholds came from passes them, narrow enough that a worse one does not.
STANDARD_ERRORS = 2


def margin_cases(worst: int, n: int) -> float:
    """How many cases of room two standard errors buy at this observed rate."""
    if n <= 0:
        return 0.0
    share = worst / n
    if share <= 0 or share >= 1:
        return 0.0
    return STANDARD_ERRORS * math.sqrt(share * (1 - share) / n) * n


def threshold_for(kind: str, worst: int, n: int) -> tuple[float, int]:
    """The margin and the threshold for one gate, rounded outwards.

    The arithmetic above cannot leave the 0…n range on its own, so `min` and
    `max` here are a safety bound rather than a case that arises; the rule is
    written with them because that is the rule.
    """
    margin = margin_cases(worst, n)
    if kind == "failure":
        return margin, min(n, math.floor(worst + margin))
    return margin, max(0, math.ceil(worst - margin))


def default_cases_path(first: Path) -> Path:
    """The case file the first run recorded, resolved against the repository."""
    path = Path(first) / "run.json"
    if not path.is_file():
        raise checks.Invalid(f"no {path}; name the case file with --cases")
    try:
        recorded = json.loads(path.read_text(encoding="utf-8")).get("cases_path")
    except (OSError, json.JSONDecodeError) as exc:
        raise checks.Invalid(f"{path}: {exc}") from exc
    if not recorded:
        raise checks.Invalid(f"{path} records no cases_path; name the case file with --cases")
    return (REPO_ROOT / Path(recorded)).resolve()


def observations(
    folders: list[Path], cases_path: Path, cases: dict
) -> tuple[dict, dict, list[str]]:
    """Per gate, the value each folder showed, plus the shared n and the run ids."""
    digest = checks.sha256_of(cases_path)
    per_gate: dict[str, list[int]] = {gate: [] for gate in checks.THRESHOLD_GATES}
    counts: dict[str, int] = {}
    run_ids: list[str] = []
    for folder in folders:
        run = checks.load_run(folder)
        run_json = run.run_json or {}
        recorded = run_json.get("input_sha256")
        if recorded and recorded != digest:
            raise checks.Invalid(
                f"{folder} ran case file {recorded}, not {digest} — thresholds cover one case file"
            )
        if len(run.rows) != len(cases):
            raise checks.Invalid(
                f"{folder} holds {len(run.rows)} cases, the case file has {len(cases)}"
            )
        report = checks.evaluate(run, cases, None)
        for gate in report["gates"]:
            if gate["id"] in per_gate:
                per_gate[gate["id"]].append(gate["value"])
                counts[gate["id"]] = gate["n"]
        run_ids.append(str(run_json.get("run_id") or folder.name))
    return per_gate, counts, run_ids


def build(folders: list[Path], cases_path: Path) -> dict:
    """The threshold document for these folders on this case file."""
    if len(folders) < 2:
        raise checks.Invalid("at least two run folders are needed to see any spread")
    if not cases_path.is_file():
        raise checks.Invalid(f"no case file at {cases_path}; name one with --cases")
    cases = checks.load_cases(cases_path, checks.load_injection_map())
    per_gate, counts, run_ids = observations(folders, cases_path, cases)

    gates = {}
    for gate_id in checks.THRESHOLD_GATES:
        kind = checks.GATE_KIND[gate_id]
        observed = per_gate[gate_id]
        n = counts.get(gate_id, 0)
        worst = (max(observed) if kind == "failure" else min(observed)) if observed else 0
        margin, threshold = threshold_for(kind, worst, n)
        gates[gate_id] = {
            "kind": kind,
            "n": n,
            "observed": observed,
            "worst": worst,
            "margin_cases": round(margin, 6),
            "threshold": threshold,
        }
    return {
        "cases_sha256": checks.sha256_of(cases_path),
        "cases": len(cases),
        "runs": run_ids,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + "Z",
        "gates": gates,
    }


def format_table(document: dict) -> str:
    lines = [f"{'gate':<26}{'kind':<9}{'n':>5}{'observed':>22}{'worst':>7}{'margin':>9}{'threshold':>11}"]
    for gate_id, entry in document["gates"].items():
        observed = ",".join(str(v) for v in entry["observed"])
        lines.append(
            f"{gate_id + ' ' + checks.GATE_NAME[gate_id]:<26}{entry['kind']:<9}{entry['n']:>5}"
            f"{observed:>22}{entry['worst']:>7}{entry['margin_cases']:>9.3f}{entry['threshold']:>11}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build gate thresholds from several runs.")
    parser.add_argument("--runs", required=True, nargs="+", type=Path)
    parser.add_argument("--cases", type=Path, default=None)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    try:
        folders = [Path(folder) for folder in args.runs]
        cases_path = args.cases if args.cases is not None else default_cases_path(folders[0])
        document = build(folders, Path(cases_path))
    except checks.Invalid as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2

    checks.write_report(args.out, document)
    if not args.quiet:
        print(format_table(document))
        print(f"thresholds over {len(document['runs'])} runs -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
