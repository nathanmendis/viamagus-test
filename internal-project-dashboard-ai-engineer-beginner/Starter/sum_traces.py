#!/usr/bin/env python3
"""Sum latency, tokens and cost per trace_id. Prints every trace found in the log."""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description="Sum log rows by trace_id.")
    p.add_argument("log", nargs="?", default="llm_calls.jsonl")
    args = p.parse_args()
    path = Path(args.log)
    if not path.exists():
        print(f"no log at {path}", file=sys.stderr)
        sys.exit(1)
    groups = defaultdict(lambda: {
        "rows": 0, "latency_ms": 0.0, "tokens": 0, "cost": 0.0,
        "missing_cost": 0, "errors": 0,
    })
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            tid = row.get("trace_id") or "_missing_trace_id"
            g = groups[tid]
            g["rows"] += 1
            g["latency_ms"] += float(row.get("latency_ms") or 0)
            g["tokens"] += int(row.get("tokens") or 0)
            if row.get("cost") is None:
                g["missing_cost"] += 1
            else:
                g["cost"] += float(row["cost"])
            if row.get("error"):
                g["errors"] += 1
    print("trace_id\trows\tlatency_ms\ttokens\tcost\tmissing_cost\terrors")
    for tid in groups:
        g = groups[tid]
        print(f"{tid}\t{g['rows']}\t{round(g['latency_ms'], 3)}\t{g['tokens']}\t"
              f"{g['cost']}\t{g['missing_cost']}\t{g['errors']}")


if __name__ == "__main__":
    main()
