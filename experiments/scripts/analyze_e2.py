#!/usr/bin/env python3
"""Analyse one E2 session (results/e2/<label>/session.logcat): requests, radio bursts, staleness, modelled energy per repeat.

Energy model (Week 5): E = n_req * P_active * t_tx + P_tail * (sum of min(gap, T_tail) between requests + T_tail after the last).
Parameters from the slides: P_active 1.2 W, t_tx 0.2 s, P_tail 1.0 W, T_tail 10 s. A burst is a run of requests whose gaps are <= T_tail.
It is a relative model of the schedule, not a measurement of this phone's radio.
"""
import json, re, statistics, sys
from pathlib import Path

P_ACTIVE, T_TX, P_TAIL, T_TAIL = 1.2, 0.2, 1.0, 10.0
EV = re.compile(r"ev=(\S+) id=(\S+) wall=(\d+) mono=\d+(.*)")

def pct(v, q):
    if not v: return None
    v = sorted(v); return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]

def parse(path):
    ev = []
    for l in open(path, encoding="utf-8", errors="replace"):
        m = EV.search(l)
        if m:
            kv = dict(re.findall(r"(\w+)=(\S+)", m.group(4)))
            ev.append((m.group(1), m.group(2), int(m.group(3)) / 1000.0, kv))
    return ev

def analyse(d):
    d = Path(d); meta = json.loads((d / "meta.json").read_text()); ev = parse(d / ("session.pipe.log" if (d / "session.pipe.log").exists() else "session.logcat"))
    reps = sorted(w for e, _, w, kv in ev if e == "trace_rep_start")
    # Real HTTP requests = radio use. A0: http (not batched). A1: batch_http. Failed attempts also use the radio.
    reqs = []
    for e, i, w, kv in ev:
        if (e == "http" and kv.get("batched") != "true") or e == "batch_http":
            ms = float(kv.get("ms", 0)); reqs.append((w - ms / 1000.0, w, e, int(kv.get("size", 1)), int(kv.get("payload_chars", 0))))
    # per-message result: first final answer
    recv = {i: w for e, i, w, kv in ev if e == "received" and kv.get("source") == "trace"}
    done = {}
    for e, i, w, kv in ev:
        if e == "http" and i in recv and kv.get("code") in ("200", "201", "422") and i not in done: done[i] = w
    blocked = {i for e, i, w, kv in ev if e == "filter" and kv.get("forward") == "false"}
    recv = {i: w for i, w in recv.items() if i not in blocked}
    late = [float(kv["late_ms"]) for e, _, _, kv in ev if e == "trace_inject" and "late_ms" in kv]
    out = []
    for k, start in enumerate(reps):
        end = reps[k + 1] if k + 1 < len(reps) else float("inf")
        rr = sorted(r for r in reqs if start <= r[0] < end)
        gaps = [max(0.0, rr[j + 1][0] - rr[j][1]) for j in range(len(rr) - 1)]
        bursts = 1 + sum(1 for g in gaps if g > T_TAIL) if rr else 0
        e_j = len(rr) * P_ACTIVE * T_TX + P_TAIL * (sum(min(g, T_TAIL) for g in gaps) + (T_TAIL if rr else 0))
        st = [done[i] - w for i, w in recv.items() if start <= w < end and i in done]
        lost = sum(1 for i, w in recv.items() if start <= w < end and i not in done)
        out.append(dict(rep=k + 1, messages=sum(1 for w in recv.values() if start <= w < end), requests=len(rr),
                        bursts=bursts, energy_J=round(e_j, 1), stale_p50_s=pct(st, .5), stale_p95_s=pct(st, .95), stale_max_s=max(st) if st else None,
                        unanswered=lost, payload_chars=sum(r[4] for r in rr)))
    return meta, out, late

def batterystats(d):
    t = (Path(d) / "batterystats.txt").read_text(encoding="utf-8", errors="replace")
    lines = [l.strip() for l in t.splitlines() if re.search(r"Uid u0a\d+: .*budgetlk|Uid u0a305|Computed drain|Screen on:|Uid u0a\d+:", l) and "budget" in l.lower()]
    m = re.search(r"Estimated power use.*?\n(.*?)\n\n", t, re.S)
    uid = re.search(r"\n\s+(Uid u0a\d+): ([\d.]+) \(([^)]*)\)", t)
    return dict(first_uid_line=uid.group(0).strip() if uid else None)

if __name__ == "__main__":
    for d in sys.argv[1:]:
        meta, rows, late = analyse(d)
        print(f"\n== {meta['label']}: variant {meta['variant']} window {meta['window_s']} s; battery {meta['battery_level_start']}% -> {meta.get('battery_level_end')}%")
        print(f"   late injection (planned vs actual): p50 {pct(late, .5)} ms, p95 {pct(late, .95)} ms, max {max(late) if late else None} ms (n={len(late)})")
        print(f"   {'rep':>3} {'msgs':>4} {'req':>4} {'bursts':>6} {'E_model_J':>9} {'stale_p50':>9} {'p95':>6} {'max':>6} {'unans':>5}")
        for r in rows:
            f = lambda v: "-" if v is None else f"{v:.1f}"
            print(f"   {r['rep']:>3} {r['messages']:>4} {r['requests']:>4} {r['bursts']:>6} {r['energy_J']:>9} {f(r['stale_p50_s']):>9} {f(r['stale_p95_s']):>6} {f(r['stale_max_s']):>6} {r['unanswered']:>5}")
        print("   batterystats:", batterystats(d))
