#!/usr/bin/env python3
"""Turn a BLK_PIPE logcat file into one row per SMS (CSV) and print a summary.

  python parse_pipeline_log.py ../results/phone/run1.logcat [--server ../results/phone/run1.server.jsonl]

Per SMS (id = first 12 hex of SHA-256(sender+body+received_at), same as the backend's `sms` field):
filtered (forward/blocked), queue_delay_ms (enqueue -> first attempt), attempts, final http code, request ms,
queued_room, end-to-end ms (received -> last http). With --server, joins the backend's llm_ms/outcome by id.
"""
import csv, json, re, statistics, sys
from collections import defaultdict
from pathlib import Path

LINE = re.compile(r"BLK_PIPE.*?ev=(\S+) id=(\S+) wall=(\d+) mono=(\d+)(.*)$")

def pct(v, p):
    v = sorted(v)
    if not v: return None
    k = (len(v) - 1) * p / 100; f = int(k)
    return round(v[f] + (v[min(f + 1, len(v) - 1)] - v[f]) * (k - f), 1)

def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    path = Path(sys.argv[1]); srv = {}
    if "--server" in sys.argv:
        for l in Path(sys.argv[sys.argv.index("--server") + 1]).read_text().splitlines():
            r = json.loads(l)
            if r.get("path") == "/sms" and "sms" in r: srv[r["sms"]] = r
    S = defaultdict(lambda: {"attempts": 0, "http": []})
    for l in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = LINE.search(l)
        if not m: continue
        ev, i, wall, mono, rest = m.group(1), m.group(2), int(m.group(3)), int(m.group(4)), m.group(5)
        kv = dict(x.split("=", 1) for x in rest.split() if "=" in x)
        s = S[i]
        if ev == "received": s["t_recv"] = wall
        elif ev == "filter": s["forward"] = kv.get("forward") == "true"
        elif ev == "enqueued": s["t_enq"] = wall
        elif ev == "attempt":
            s["attempts"] += 1
            if s["attempts"] == 1: s["queue_delay_ms"] = int(kv.get("queue_delay_ms", -1))
        elif ev == "http": s["http"].append((int(kv["code"]), int(kv["ms"]), wall))
        elif ev == "queued_room": s["queued_room"] = True
    rows = []
    for i, s in S.items():
        last = s["http"][-1] if s["http"] else None
        row = {"id": i, "forwarded": s.get("forward"), "attempts": s["attempts"], "queue_delay_ms": s.get("queue_delay_ms"),
               "final_code": last[0] if last else None, "last_request_ms": last[1] if last else None,
               "end_to_end_ms": (last[2] - s["t_recv"]) if last and "t_recv" in s else None,
               "queued_room": bool(s.get("queued_room"))}
        if i in srv: row.update(server_llm_ms=srv[i].get("llm_ms"), server_outcome=srv[i].get("outcome"))
        rows.append(row)
    out = path.with_suffix(".csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=sorted({k for r in rows for k in r})); w.writeheader(); w.writerows(rows)
    fw = [r for r in rows if r["forwarded"]]
    e2e = [r["end_to_end_ms"] for r in fw if r["end_to_end_ms"] is not None]
    codes = defaultdict(int)
    for r in fw: codes[r["final_code"]] += 1
    print(f"SMS seen: {len(rows)}; blocked by filter: {len(rows) - len(fw)}; forwarded: {len(fw)}")
    print("final HTTP codes:", dict(sorted(codes.items(), key=lambda x: str(x[0]))))
    print("retried (attempts > 1):", sum(1 for r in fw if r["attempts"] > 1), "| queued to Room:", sum(r["queued_room"] for r in fw))
    print("queue delay ms p50/p95:", pct([r["queue_delay_ms"] for r in fw if r["queue_delay_ms"] is not None], 50),
          pct([r["queue_delay_ms"] for r in fw if r["queue_delay_ms"] is not None], 95))
    print("end-to-end ms p50/p95/p99:", pct(e2e, 50), pct(e2e, 95), pct(e2e, 99))
    print("wrote", out)

if __name__ == "__main__":
    main()
