#!/usr/bin/env python3
"""Smoke test for the mock stack (task 0.4). Assumes both servers are already running:

  python mock_llm_server.py --port 8089 --latency-median-ms 20 --latency-sigma 0
  (in backend/)  STORE_BACKEND=memory API_TOKEN=test OPENROUTER_BASE_URL=http://127.0.0.1:8089/api/v1 node dist/index.js

Usage: python smoke_test_mock_stack.py [--backend URL] [--mock URL] [--token test] [--n 40]
Checks: normal parsing, non-transactions, every fault mode, duplicates, transient failures, listing.
Exit code 0 = all checks passed.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def call(method, url, token=None, body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode()
            return r.status, (json.loads(txt) if txt else None)
    except urllib.error.HTTPError as e:
        txt = e.read().decode()
        try:
            return e.code, json.loads(txt)
        except json.JSONDecodeError:
            return e.code, txt
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        return -1, str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="http://127.0.0.1:3000")
    ap.add_argument("--mock", default="http://127.0.0.1:8089")
    ap.add_argument("--token", default="test")
    ap.add_argument("--n", type=int, default=40)
    a = ap.parse_args()

    rows = [json.loads(l) for l in (ROOT / "data" / "sms_synthetic.jsonl").read_text(encoding="utf-8").splitlines()]
    rows = [r for r in rows if not r["ambiguous"] and r["labels"]["should_reach_server"] is not None]
    txn_rows = [r for r in rows if r["labels"]["transactions"]]
    non_rows = [r for r in rows if not r["labels"]["transactions"]]
    failures = []

    def check(name, cond, detail=""):
        print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
        if not cond:
            failures.append(name)

    def post(row, shift=0):
        # shift (seconds) makes the SMS unique per scenario: the server de-duplicates on sender+body+received_at
        ts = (datetime.fromisoformat(row["received_at"]) + timedelta(seconds=shift)).isoformat()
        return call("POST", a.backend + "/sms", a.token,
                    {"sender": row["sender"], "body": row["body"], "received_at": ts})

    def mock_cfg(**kw):
        call("POST", a.mock + "/__config", body=kw)

    call("POST", a.mock + "/__reset")
    mock_cfg(error_rate=0, timeout_rate=0, drop_rate=0, bad_body_rate=0, bad_args_rate=0, fail_first_n=0)

    s, _ = call("GET", a.backend + "/health")
    check("backend health", s == 200, s)
    s, _ = call("GET", a.mock + "/__health")
    check("mock health", s == 200, s)
    s, _ = call("POST", a.backend + "/sms", "wrong-token", {"sender": "X", "body": "y", "received_at": "z"})
    check("bad token rejected (401)", s == 401, s)

    # 1. normal operation
    ok_t = sum(1 for r in txn_rows[: a.n] if post(r)[0] == 201)
    n_t = len(txn_rows[: a.n])
    check(f"transactions stored (201): {ok_t}/{n_t}", ok_t == n_t)
    ok_n = sum(1 for r in non_rows[: a.n] if post(r)[0] == 422)
    n_n = len(non_rows[: a.n])
    check(f"non-transactions answered 422: {ok_n}/{n_n}", ok_n == n_n)

    # 2. duplicate is detected before the LLM is called
    before = call("GET", a.mock + "/__stats")[1]["requests"]
    s, b = post(txn_rows[0])
    after = call("GET", a.mock + "/__stats")[1]["requests"]
    check("duplicate answered 200 'duplicate'", s == 200 and (b or {}).get("status") == "duplicate", (s, b))
    check("duplicate did not call the LLM", after == before, (before, after))

    # 3. fault modes (each uses a fresh SMS)
    fresh = iter(txn_rows[a.n % len(txn_rows):] + txn_rows)
    def one(shift):
        return post(next(fresh), shift)

    mock_cfg(error_rate=1.0, error_status=503)
    s, _ = one(1)
    check("upstream 503 -> server answers 500", s == 500, s)
    mock_cfg(error_rate=0, bad_body_rate=1.0)
    s, _ = one(2)
    check("non-JSON LLM body -> 422 (silent data loss)", s == 422, s)
    mock_cfg(bad_body_rate=0, bad_args_rate=1.0)
    s, _ = one(3)
    check("invalid tool-call JSON -> 422 (silent data loss)", s == 422, s)
    mock_cfg(bad_args_rate=0, drop_rate=1.0)
    s, _ = one(4)
    check("dropped connection -> server answers 500", s == 500, s)
    mock_cfg(drop_rate=0, fail_first_n=1)
    call("POST", a.mock + "/__reset")
    row = next(fresh)
    s1, _ = post(row, 5)
    s2, _ = post(row, 5)
    check("fail_first_n=1: first attempt 500, retry 201", (s1, s2) == (500, 201), (s1, s2))
    mock_cfg(fail_first_n=0)

    # 4. listing and summary read what was stored
    s, b = call("GET", a.backend + "/transactions?from=2026-01-01&to=2026-12-31&limit=200", a.token)
    check("GET /transactions works", s == 200 and isinstance(b, dict) and len(b.get("data", [])) > 0, s)
    s, b = call("GET", a.backend + "/transactions/summary?from=2026-01-01&to=2026-12-31", a.token)
    check("GET /transactions/summary works", s == 200 and "total_spending" in (b or {}), s)

    print(f"\n{'ALL CHECKS PASSED' if not failures else 'FAILED: ' + ', '.join(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
