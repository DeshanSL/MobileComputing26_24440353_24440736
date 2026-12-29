#!/usr/bin/env python3
"""Aggregate E1 runs into a table: one row per (condition, mode, variant), mean (min-max) over repeats."""
import json, statistics, sys
from collections import defaultdict
from pathlib import Path

d = Path(sys.argv[1]); G = defaultdict(list)
for f in sorted(d.glob("*.replay.jsonl.summary.json")):
    v, c, rest = f.name.split("__"); m = rest.split("_r")[0]
    S = json.loads(f.read_text()); sc = S["status_counts"]; n = S["labelled_transactions"]
    G[(c, m, v)].append({
        "stored_pct": 100 * S["stored"] / n, "lost_422": S["silently_lost_as_422"], "failed": S["failed_5xx_or_timeout"],
        "p50_ms": S["latency_ms"]["p50"], "p95_ms": S["latency_ms"]["p95"], "p99_ms": S["latency_ms"]["p99"],
        "attempts": S.get("total_attempts", S["requests"]), "llm_calls": S.get("mock_stats", {}).get("requests"),
        "dup_llm": S.get("mock_stats", {}).get("duplicate_calls"), "bytes_sent": S["bytes_sent"]})
cols = ["stored_pct", "lost_422", "failed", "p50_ms", "p95_ms", "p99_ms", "attempts", "llm_calls", "dup_llm"]
L = ["| condition | mode | variant | n | " + " | ".join(cols) + " |", "|" + "---|" * (len(cols) + 4)]
for (c, m, v), rs in sorted(G.items()):
    cells = []
    for k in cols:
        x = [r[k] for r in rs if r[k] is not None]
        cells.append("-" if not x else f"{statistics.mean(x):.1f} ({min(x):.0f}-{max(x):.0f})")
    L.append(f"| {c} | {m} | {v} | {len(rs)} | " + " | ".join(cells) + " |")
(d / "e1_table.md").write_text("\n".join(L) + "\n"); print("\n".join(L))
