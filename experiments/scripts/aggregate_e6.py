#!/usr/bin/env python3
"""Aggregate E6 raw runs into a markdown table: median across repeats of (p50, p95, docs read), heap = max.
For V2 and V3 the summary cases come from raw_fix (after the day-loop fix); their list cases are unchanged code, so they come from raw_v1_daily_loop."""
import json, statistics, sys
from pathlib import Path
d = Path(sys.argv[1] if len(sys.argv) > 1 else "../results/e6")
CASES = ["list_first_30d", "list_first_all", "list_deep_all", "list_filtered_all", "summary_30d", "summary_all"]
NAMES = {"V0": "V0 baseline", "V1": "V1 indexed pages", "V2": "V2 daily totals", "V3": "V1+V2"}
data = {}
def load(folder, pick):
    for f in sorted((d / folder).glob("*.json")):
        r = json.loads(f.read_text())
        for case, x in r["cases"].items():
            if pick(r["variant"], case): data.setdefault((r["variant"], r["size"], case), []).append(x)
load("raw", lambda v, c: v in ("V0", "V1"))
load("raw_v1_daily_loop", lambda v, c: v in ("V2", "V3") and c.startswith("list"))
load("raw_fix", lambda v, c: True)
sizes = sorted({k[1] for k in data})
out = ["| case | N | variant | p50 ms | p95 ms | docs read | heap MB (max) | runs |", "|---|---|---|---|---|---|---|---|"]
for case in CASES:
    for n in sizes:
        for v in NAMES:
            xs = data.get((v, n, case))
            if not xs: continue
            out.append(f"| {case} | {n} | {NAMES[v]} | {statistics.median(x['p50_ms'] for x in xs):.1f} | {statistics.median(x['p95_ms'] for x in xs):.1f} | "
                       f"{statistics.median(x['docs_read'] for x in xs):.0f} | {max(x['heap_mb'] for x in xs)} | {len(xs)}x{xs[0]['n']} |")
# compact speed-up view at the largest size
n = sizes[-1]; out += ["", f"### Largest size (N = {n}): median p50 in ms and documents read", "", "| case | V0 baseline | V1 indexed pages | V2 daily totals | V1+V2 |", "|---|---|---|---|---|"]
for case in CASES:
    cells = []
    for v in NAMES:
        xs = data.get((v, n, case)); cells.append("-" if not xs else f"{statistics.median(x['p50_ms'] for x in xs):.1f} ms / {statistics.median(x['docs_read'] for x in xs):.0f}")
    out.append(f"| {case} | " + " | ".join(cells) + " |")
(d / "e6_table.md").write_text("\n".join(out) + "\n", encoding="utf-8"); print("\n".join(out[-9:]))
