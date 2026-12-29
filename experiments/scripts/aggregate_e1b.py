#!/usr/bin/env python3
"""Aggregate E1 part 2 runs (storm, storm_hard, burst, race, outage). Cells: mean (min-max) over repeats.
Columns: stored_pct = labelled transactions stored; failed = real transactions answered 5xx/timeout;
llm_calls = requests that reached the mock provider; rate_limited = of those, answered 429;
p95/p99 = client latency; wasted_calls = provider calls beyond one per distinct SMS (race/retry cost);
fail_p50_ms = median client latency of failed requests (how long a failing client waits);
recovery_s = outage only: seconds from the outage ending (t=20 s) to the first stored transaction."""
import json, statistics, sys
from collections import defaultdict
from pathlib import Path

OUTAGE_END_S = 20.0
d = Path(sys.argv[1]); G = defaultdict(list)
for f in sorted(d.glob("*.replay.jsonl.summary.json")):
    exp, rest = f.name.split("__"); v = rest.split("_r")[0]
    S = json.loads(f.read_text()); n = S["labelled_transactions"]; M = S.get("mock_stats", {})
    base = f.name.replace(".summary.json", ""); recs = [json.loads(l) for l in (d / base).read_text().splitlines() if l.strip()]
    recs0 = [r for r in recs if r.get("copy", 0) == 0]
    failed = [r["latency_ms"] for r in recs0 if r["status"] == -1 or r["status"] >= 500]
    row = {"stored_pct": 100 * S["stored"] / n, "failed": S["failed_5xx_or_timeout"],
           "llm_calls": M.get("requests"), "rate_limited": M.get("outcomes", {}).get("rate_limited", 0),
           "p95_ms": S["latency_ms"]["p95"], "p99_ms": S["latency_ms"]["p99"],
           "wasted_calls": (M.get("requests") or 0) - M.get("distinct_sms", 0),
           "fail_p50_ms": statistics.median(failed) if failed else None}
    if exp == "outage":
        ok = [r["t0_ms"] + r["latency_ms"] for r in recs0 if r["status"] in (200, 201) and r["t0_ms"] / 1000 >= OUTAGE_END_S - 1]
        after = [t / 1000 - OUTAGE_END_S for t in ok if t / 1000 >= OUTAGE_END_S]
        row["recovery_s"] = min(after) if after else None
    G[(exp, v)].append(row)

cols = ["stored_pct", "failed", "llm_calls", "rate_limited", "wasted_calls", "p95_ms", "p99_ms", "fail_p50_ms", "recovery_s"]
L = ["| experiment | variant | n | " + " | ".join(cols) + " |", "|" + "---|" * (len(cols) + 3)]
for (e, v), rs in sorted(G.items()):
    cells = []
    for k in cols:
        x = [r[k] for r in rs if r.get(k) is not None]
        cells.append("-" if not x else f"{statistics.mean(x):.1f} ({min(x):.0f}-{max(x):.0f})")
    L.append(f"| {e} | {v} | {len(rs)} | " + " | ".join(cells) + " |")
(d / "e1b_table.md").write_text("\n".join(L) + "\n"); print("\n".join(L))
