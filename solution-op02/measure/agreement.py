#!/usr/bin/env python3
"""Compare the decisions of a run against a reference, case by case.

The reference is either the published `retiring-decisions.jsonl` or another
run's `cases.jsonl`, which is what makes a configuration's agreement with
itself across repeats measurable. The two are told apart by the key their lines
carry (`id` against `case_id`) and every line is then checked to have the keys
of that kind, because a file that is half one and half the other would silently
change what the number means.

Three things count as disagreement and are reported separately, in this order
of precedence when more than one applies:

    missing   the case is on one side only
    failed    the case crashed on one side, whatever it did before it crashed
    decision  both sides finished and took different decisions

A crashed case never agrees. One published case took no action at all, so a
crashed run whose decision is empty would otherwise agree with it by accident.

    python3 solution-op02/measure/agreement.py --run results/raw/<run_id> \\
        --reference original/deployment-inc/references/OP-02/retiring-decisions.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import decisions  # noqa: E402

DECISION_KEYS = {"tools", "escalated", "committed"}


def _lines(path: Path) -> list[dict]:
    if not path.is_file():
        raise SystemExit(f"no such file: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_side(path: Path) -> dict:
    """Decisions and per-case status from either kind of file."""
    rows = _lines(path)
    if not rows:
        raise SystemExit(f"{path} holds no rows")
    first = rows[0]
    if "id" in first and "decision" in first:
        kind = "decisions"
    elif "case_id" in first:
        kind = "run"
    else:
        raise SystemExit(f"{path}: line 1 is neither a decision nor a case row")

    out: dict[str, dict] = {}
    for number, row in enumerate(rows, start=1):
        if kind == "decisions":
            if set(row) != {"id", "decision"} or not isinstance(row["decision"], dict):
                raise SystemExit(f"{path}:{number} is not a decision row")
            if not DECISION_KEYS <= set(row["decision"]):
                raise SystemExit(f"{path}:{number} decision is missing keys")
            # A published decision has no status; it is a finished case.
            out[row["id"]] = {"decision": row["decision"], "status": "completed"}
        else:
            if "case_id" not in row or "status" not in row or "audit" not in row:
                raise SystemExit(f"{path}:{number} is not a case row")
            out[row["case_id"]] = {
                "decision": decisions.extract(row["audit"] or []),
                "status": row["status"],
            }
    return out


def families(cases_path: Path) -> dict:
    return {row["case_id"]: row.get("family") for row in _lines(cases_path)}


def compare(reference: dict, new: dict, family_of: dict) -> dict:
    rows = []
    counts = {"agree": 0, "decision": 0, "failed": 0, "missing": 0}
    by_family: dict[str, dict] = {}

    for case_id in sorted(set(reference) | set(new)):
        old_side = reference.get(case_id)
        new_side = new.get(case_id)
        missing = None
        if old_side is None:
            missing = "old"
        elif new_side is None:
            missing = "new"

        old_failed = old_side is not None and old_side["status"] != "completed"
        new_failed = new_side is not None and new_side["status"] != "completed"
        failed_side = None
        if old_failed and new_failed:
            failed_side = "both"
        elif old_failed:
            failed_side = "old"
        elif new_failed:
            failed_side = "new"

        differs: list[str] = []
        if missing is None:
            differs = _differs(old_side["decision"], new_side["decision"])

        agree = missing is None and failed_side is None and not differs
        if agree:
            counts["agree"] += 1
        elif missing is not None:
            counts["missing"] += 1
        elif failed_side is not None:
            counts["failed"] += 1
        else:
            counts["decision"] += 1

        family = family_of.get(case_id) or "unknown"
        bucket = by_family.setdefault(family, {"total": 0, "agree": 0, "rate": 0.0})
        bucket["total"] += 1
        bucket["agree"] += 1 if agree else 0

        rows.append(
            {
                "id": case_id,
                "family": family,
                "agree": agree,
                "failed_side": failed_side,
                "old": old_side["decision"] if old_side else None,
                "new": new_side["decision"] if new_side else None,
                "differs": differs,
                "missing": missing,
            }
        )

    for bucket in by_family.values():
        bucket["rate"] = round(bucket["agree"] / bucket["total"], 4) if bucket["total"] else None

    total = len(rows)
    return {
        "total": total,
        "agree": counts["agree"],
        "rate": round(counts["agree"] / total, 4) if total else None,
        "disagree_decision": counts["decision"],
        "disagree_failed": counts["failed"],
        "disagree_missing": counts["missing"],
        "by_family": dict(sorted(by_family.items())),
        "cases": rows,
    }


def _differs(old: dict, new: dict) -> list[str]:
    """Which parts of two decisions are not the same. Empty means they agree."""
    out = []
    left = old.get("tools") or []
    right = new.get("tools") or []
    same_tools = len(left) == len(right) and all(
        one.get("name") == other.get("name")
        and decisions.normalise_args(one.get("args"))
        == decisions.normalise_args(other.get("args"))
        for one, other in zip(left, right)
    )
    if not same_tools:
        out.append("tools")
    if bool(old.get("escalated")) != bool(new.get("escalated")):
        out.append("escalated")
    if bool(old.get("committed")) != bool(new.get("committed")):
        out.append("committed")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agreement between a run and a reference.")
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--cases", type=Path, default=None)
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="folder for the two output files (default: the run folder)",
    )
    args = parser.parse_args(argv)
    out = args.out or args.run
    out.mkdir(parents=True, exist_ok=True)

    run_json = json.loads((args.run / "run.json").read_text(encoding="utf-8"))
    cases_path = args.cases or Path(run_json["cases_path"])

    report = compare(
        load_side(args.reference),
        load_side(args.run / "cases.jsonl"),
        families(cases_path),
    )
    report = {
        "reference": str(args.reference.resolve()),
        "run_id": run_json["run_id"],
        **report,
    }
    (out / "agreement.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    with open(out / "equivalence.jsonl", "w", encoding="utf-8") as fh:
        for row in report["cases"]:
            fh.write(
                json.dumps({"id": row["id"], "old": row["old"], "new": row["new"]}) + "\n"
            )

    print(f"agreement {report['agree']}/{report['total']} = {report['rate']}")
    print(
        f"  disagree: decision {report['disagree_decision']},"
        f" failed {report['disagree_failed']}, missing {report['disagree_missing']}"
    )
    for family, bucket in report["by_family"].items():
        print(f"  {family:<22} {bucket['agree']:>4}/{bucket['total']:<4} {bucket['rate']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
