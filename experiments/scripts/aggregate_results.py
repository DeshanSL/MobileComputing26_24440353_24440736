#!/usr/bin/env python3
"""Aggregate replay summaries + server metrics of a results folder into a table (markdown + CSV).
Usage: python aggregate_results.py ../results/baseline
Reports per condition: mean and min-max over repeats (n = number of repeats; with 3 repeats treat the
spread as indicative, not as a confidence interval)."""
import csv, json, statistics, sys
from collections import defaultdict
from pathlib import Path

def pct(v, p):
    v = sorted(v)
    if not v: return None
    k = (len(v) - 1) * p / 100; f = int(k)
    return v[f] + (v[min(f + 1, len(v) - 1)] - v[f]) * (k - f)

d = Path(sys.argv[1]); runs = defaultdict(list)
for s in sorted(d.glob("*.replay.jsonl.summary.json")):
    cond = s.name.split("_r")[0]; tag = s.name.replace(".replay.jsonl.summary.json", "")
    S = json.loads(s.read_text()); row = {"tag": tag, "requests": S["requests"],
        "ok_pct": round(100 * (S["status_counts"].get("201", 0) + S["status_counts"].get("200", 0) + S["status_counts"].get("422", 0)) / S["requests"], 1),
        "http_5xx_or_timeout": sum(v for k, v in S["status_counts"].items() if k in ("500", "502", "503", "-1")),
        "txn_stored_pct": round(100 * S["stored"] / S["labelled_transactions"], 1),
        "txn_silently_lost": S["silently_lost_as_422"], "txn_failed": S["failed_5xx_or_timeout"],
        "p50_ms": S["latency_ms"]["p50"], "p95_ms": S["latency_ms"]["p95"], "p99_ms": S["latency_ms"]["p99"],
        "bytes_sent": S["bytes_sent"], "bytes_recv": S["bytes_received"],
        "total_attempts": S.get("total_attempts"),
        "llm_calls": S.get("mock_stats", {}).get("requests"), "duplicate_llm_calls": S.get("mock_stats", {}).get("duplicate_calls")}
    sv = d / f"{tag}.server.jsonl"
    if sv.exists():
        L = [json.loads(l) for l in sv.read_text().splitlines() if l.strip()]
        sms = [r for r in L if r["path"] == "/sms"]
        llm = [r["llm_ms"] for r in sms if "llm_ms" in r]
        row["server_llm_p95_ms"] = round(pct(llm, 95), 1) if llm else None
        row["server_aborted"] = sum(1 for r in sms if r.get("aborted"))
    runs[cond].append(row)

keys = [k for k in next(iter(runs.values()))[0] if k != "tag"]
with open(d / "baseline_runs.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["condition", "run"] + keys)
    for c, rs in runs.items():
        for r in rs: w.writerow([c, r["tag"]] + [r.get(k) for k in keys])
show = ["ok_pct", "txn_stored_pct", "txn_silently_lost", "txn_failed", "p50_ms", "p95_ms", "p99_ms", "llm_calls", "duplicate_llm_calls", "server_aborted"]
lines = ["| condition (n runs) | " + " | ".join(show) + " |", "|" + "---|" * (len(show) + 1)]
for c, rs in runs.items():
    cells = []
    for k in show:
        v = [r[k] for r in rs if r.get(k) is not None]
        cells.append("-" if not v else (f"{statistics.mean(v):.1f} ({min(v):.0f}-{max(v):.0f})" if len(v) > 1 else f"{v[0]}"))
    lines.append(f"| {c} ({len(rs)}) | " + " | ".join(cells) + " |")
(d / "baseline_table.md").write_text("\n".join(lines) + "\n"); print("\n".join(lines))
