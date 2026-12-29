#!/usr/bin/env python3
"""Replay the labelled SMS dataset against POST /sms and record what a client sees (task 0.5, server side).

Each row is sent once (no client retries: this measures the CURRENT server behaviour, the baseline).
Per request it records status, client latency, request/response bytes. The summary reports success
rates, p50/p95/p99 latency and how many labelled transactions ended up lost.

  python replay_dataset.py --data ../data/sms_synthetic.jsonl --out ../results/baseline/run1.jsonl \
      [--rate 5 | --concurrency 1] [--repeat 1] [--include-ambiguous]

Pacing: --concurrency N sends N in flight back to back (default 1); --rate R sends R requests/s
open loop (Poisson arrivals, seeded) regardless of how slow the server is.
Each repeat shifts received_at by a fixed offset so the server does not treat it as a duplicate.
Standard library only. Needs the stack running (see with_stack.py).
"""
import argparse, json, random, statistics, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path


def send(url, token, payload, timeout):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    t0 = time.perf_counter()
    status, resp = None, b""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, resp = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, resp = e.code, e.read()
    except Exception as e:  # timeout / connection error
        status, resp = -1, str(e).encode()
    return status, (time.perf_counter() - t0) * 1000, len(data), len(resp)


def pct(vals, p):
    if not vals:
        return None
    v = sorted(vals)
    k = (len(v) - 1) * p / 100
    f = int(k)
    return round(v[f] + (v[min(f + 1, len(v) - 1)] - v[f]) * (k - f), 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(Path(__file__).resolve().parent.parent / "data" / "sms_synthetic.jsonl"))
    ap.add_argument("--url", default="http://127.0.0.1:3000/sms")
    ap.add_argument("--token", default="test")
    ap.add_argument("--out", required=True)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--concurrency", type=int, default=1)
    ap.add_argument("--rate", type=float, default=0, help="requests/s, open loop (overrides concurrency pacing)")
    ap.add_argument("--timeout", type=float, default=30, help="client timeout, seconds")
    ap.add_argument("--retries", type=int, default=0,
                    help="MODELLED phone retry: on 5xx or timeout retry up to N more times (422/2xx/4xx are final)")
    ap.add_argument("--backoff-ms", type=float, default=1000, help="retry backoff base: base*2^k, scaled down from the app's 30 s")
    ap.add_argument("--dup", type=int, default=1,
                    help="send each message N times at the same moment (models a retry racing the original, or two jobs for one SMS)")
    ap.add_argument("--mock-schedule", default="",
                    help='change the mock during the run, e.g. "0:timeout_rate=1;40:timeout_rate=0" (seconds from start)')
    ap.add_argument("--seed", type=int, default=26)
    ap.add_argument("--mock", default="http://127.0.0.1:8089", help="mock LLM URL, to read its /__stats at the end")
    ap.add_argument("--include-ambiguous", action="store_true")
    a = ap.parse_args()

    rows = [json.loads(l) for l in Path(a.data).read_text(encoding="utf-8").splitlines() if l.strip()]
    if not a.include_ambiguous:
        rows = [r for r in rows if not r.get("ambiguous")]
    jobs = []
    for rep in range(a.repeat):
        for r in rows:
            ts = (datetime.fromisoformat(r["received_at"]) + timedelta(days=0, seconds=rep)).isoformat()
            jobs.append((rep, r, {"sender": r["sender"], "body": r["body"], "received_at": ts}))
    rng = random.Random(a.seed)
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    f = open(out, "w", encoding="utf-8"); lock = threading.Lock()
    results = []

    def run(job):
        if a.dup > 1:
            ths = [threading.Thread(target=run_one, args=(job, c)) for c in range(a.dup)]
            [t.start() for t in ths]; [t.join() for t in ths]
        else:
            run_one(job, 0)

    def run_one(job, copy):
        rep, r, payload = job
        t_first = time.perf_counter(); attempts = 0; rb_tot = sb_tot = 0
        while True:
            status, ms, rb, sb = send(a.url, a.token, payload, a.timeout)
            attempts += 1; rb_tot += rb; sb_tot += sb
            if not (status == -1 or status >= 500) or attempts > a.retries:
                break
            time.sleep(a.backoff_ms * 2 ** (attempts - 1) / 1000)
        ms = (time.perf_counter() - t_first) * 1000  # end to end, including retries and backoff
        rb, sb = rb_tot, sb_tot
        rec = {"rep": rep, "id": r["id"], "case": r.get("case_type"), "status": status, "attempts": attempts, "copy": copy,
               "t0_ms": round((t_first - t_start) * 1000, 1),
               "latency_ms": round(ms, 1), "req_bytes": rb, "res_bytes": sb,
               "expected_txns": len(r["labels"]["transactions"]),
               "should_reach_server": r["labels"]["should_reach_server"]}
        with lock:
            f.write(json.dumps(rec) + "\n"); results.append(rec)

    def apply_schedule():
        for item in sorted(((float(x.split(":", 1)[0]), x.split(":", 1)[1]) for x in a.mock_schedule.split(";") if x.strip())):
            d = t_start + item[0] - time.perf_counter()
            if d > 0: time.sleep(d)
            upd = {k: (float(v) if "." in v else int(v)) for k, v in (kv.split("=") for kv in item[1].split(","))}
            try:
                req = urllib.request.Request(a.mock + "/__config", data=json.dumps(upd).encode(), method="POST",
                                             headers={"Content-Type": "application/json"})
                urllib.request.urlopen(req, timeout=3).read()
            except Exception as e:
                print("schedule failed:", e, file=sys.stderr)

    t_start = time.perf_counter()
    if a.mock_schedule:
        threading.Thread(target=apply_schedule, daemon=True).start()
    if a.rate > 0:
        with ThreadPoolExecutor(max_workers=256) as ex:
            nxt = time.perf_counter()
            for j in jobs:
                nxt += rng.expovariate(a.rate)
                d = nxt - time.perf_counter()
                if d > 0: time.sleep(d)
                ex.submit(run, j)
    else:
        with ThreadPoolExecutor(max_workers=a.concurrency) as ex:
            list(ex.map(run, jobs))
    wall = time.perf_counter() - t_start
    f.close()

    results = [r for r in results if r["copy"] == 0] if a.dup > 1 else results  # per-message stats use the first copy
    n = len(results)
    lat = [r["latency_ms"] for r in results]
    by = {}
    for r in results: by[r["status"]] = by.get(r["status"], 0) + 1
    txn = [r for r in results if r["expected_txns"] > 0]
    stored = sum(1 for r in txn if r["status"] in (200, 201))
    lost_422 = sum(1 for r in txn if r["status"] == 422)  # real transaction answered "not a transaction"
    failed = sum(1 for r in txn if r["status"] not in (200, 201, 422))
    summary = {
        "requests": n, "wall_s": round(wall, 2), "throughput_rps": round(n / wall, 2) if wall else None,
        "status_counts": dict(sorted(by.items())),
        "latency_ms": {"mean": round(statistics.mean(lat), 1) if lat else None,
                       "p50": pct(lat, 50), "p95": pct(lat, 95), "p99": pct(lat, 99), "max": max(lat, default=None)},
        "labelled_transactions": len(txn), "stored": stored,
        "silently_lost_as_422": lost_422, "failed_5xx_or_timeout": failed,
        "total_attempts": sum(r["attempts"] for r in results),
        "requests_retried": sum(1 for r in results if r["attempts"] > 1),
        "bytes_sent": sum(r["req_bytes"] for r in results), "bytes_received": sum(r["res_bytes"] for r in results),
    }
    try:
        with urllib.request.urlopen(a.mock + "/__stats", timeout=3) as r:
            summary["mock_stats"] = json.loads(r.read())
    except Exception:
        pass
    Path(str(out) + ".summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    sys.exit(main())
