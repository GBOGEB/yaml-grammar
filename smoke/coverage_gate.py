#!/usr/bin/env python3
"""Fail when Devel::Cover reports too little coverage of the grammar tools.

Usage: cover DB -report text | coverage_gate.py [--receipt FILE --source-sha SHA]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# tool: minimum statement %, minimum branch % (None: the tool has no branches)
FLOORS = {
    "bin/yaml-grammar-html-to-yaml": (95.0, 90.0),
    "bin/yaml-grammar-to-comments": (100.0, None),
    "smoke/yaml_json_parity.pl": (95.0, 85.0),
}
ROW = re.compile(r"^(\S+)\s+([\d.]+|n/a)\s+([\d.]+|n/a)\s", re.M)


def measured(report: str) -> dict[str, tuple[float | None, float | None]]:
    def num(v: str) -> float | None:
        return None if v == "n/a" else float(v)

    # The first table holds the summary; the per-file details follow it.
    summary = report.split("\nRun:", 1)[0]
    return {f: (num(s), num(b)) for f, s, b in ROW.findall(summary) if f in FLOORS}


def problems(rows: dict[str, tuple[float | None, float | None]]) -> list[str]:
    out = []
    for tool, floors in FLOORS.items():
        if tool not in rows:
            out.append(f"{tool}: not measured")
            continue
        for kind, got, floor in zip(("statement", "branch"), rows[tool], floors):
            if floor is None:
                if got is not None:
                    out.append(f"{tool}: now has branches; set a floor")
            elif got is None or got < floor:
                out.append(f"{tool}: {kind} coverage {got} is below {floor}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--receipt", type=Path)
    ap.add_argument("--source-sha", default="")
    args = ap.parse_args(argv)
    rows = measured(sys.stdin.read())
    bad = problems(rows)
    for line in bad:
        print(f"::error title=Coverage floor::{line}")
    if args.receipt:
        files = sorted(p for p in ROOT.glob("yaml-spec-1.2*") if p.is_file())
        args.receipt.write_text(json.dumps({
            "schema": "yaml-grammar.artifact_receipt.v1",
            "source_git_sha": args.source_sha,
            "coverage": {t: {"statement": s, "branch": b} for t, (s, b) in sorted(rows.items())},
            "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
            "status": "FAIL" if bad else "PASS",
        }, indent=2) + "\n", encoding="utf-8")
    if not bad:
        print("coverage OK: " + ", ".join(f"{t} {s}/{b}" for t, (s, b) in sorted(rows.items())))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
