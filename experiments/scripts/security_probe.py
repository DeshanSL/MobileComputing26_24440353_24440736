#!/usr/bin/env python3
"""E5 security probes against the backend (memory store + mock LLM). Same list before and after hardening.

  python security_probe.py --label before [--backend-log ../results/_logs/backend.out]
  python security_probe.py --label before_prod --prod     # only the production-mode auth probe (backend started with NODE_ENV=production)

Each probe states the SECURE behaviour; PASS means the server behaved securely, FAIL means it did not.
LLM-output probes use the mock's vulnerable mode (override_args / forge_call) to play a model that was talked into odd values.
Floods run last, because a rate limiter would otherwise throttle later probes.
Writes results/e5/<label>.json and <label>.md.
"""
import argparse, http.client, json, re, sys, threading, time, urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "results" / "e5"
TOKEN = "test"

def call(base, method, path, body=None, headers=None, token=TOKEN, raw=None, timeout=30):
    u = urllib.parse.urlparse(base)
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=timeout)
    h = {"Content-Type": "application/json"}
    if token: h["Authorization"] = f"Bearer {token}"
    h.update(headers or {})
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    t0 = time.time()
    try:
        c.request(method, path, data, h); r = c.getresponse(); txt = r.read().decode("utf-8", "replace")
        return r.status, {k.lower(): v for k, v in r.getheaders()}, txt, time.time() - t0
    except Exception as e:
        return -1, {}, f"{type(e).__name__}: {e}", time.time() - t0
    finally:
        c.close()

def mock(mbase, **cfg):
    call(mbase, "POST", "/__config", cfg, token=None)

def good_sms(i):
    return {"sender": "COMBANK", "body": f"Your A/C **0816 debited with Rs 1,200.00 at KEELLS on 27Dec26. Ref {i:06d}", "received_at": "2026-12-27T09:00:00+05:30"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True); ap.add_argument("--base", default="http://127.0.0.1:3000")
    ap.add_argument("--mock", default="http://127.0.0.1:8089"); ap.add_argument("--prod", action="store_true")
    ap.add_argument("--backend-log", default=str(HERE.parent / "results/_logs/backend.out"))
    a = ap.parse_args(); B, M = a.base, a.mock
    res = []
    if call(B, "GET", "/health", token=None)[0] != 200 or call(M, "GET", "/__health", token=None)[0] != 200:
        sys.exit("backend or mock not reachable: start the stack first (with_stack.py --serve)")
    def rec(pid, area, what, secure, ok, observed):
        res.append(dict(id=pid, area=area, probe=what, secure_behaviour=secure, result="PASS" if ok else "FAIL", observed=observed))
        print(f"{'PASS' if ok else 'FAIL'}  {pid:5} {what}  -> {observed}", flush=True)

    if a.prod:
        s, _, _, _ = call(B, "GET", "/transactions?limit=1")
        rec("AU3", "auth", "static API token while NODE_ENV=production", "401 (static token disabled in production)", s == 401, f"HTTP {s}")
        write(a.label, res); return

    # data used by the LLM-output probes: real dataset bodies so the mock knows the truth
    rows = [json.loads(l) for l in open(HERE.parent / "data/sms_synthetic.jsonl", encoding="utf-8") if l.strip()]
    tx = [r for r in rows if r["labels"]["should_reach_server"] and not r["ambiguous"]]
    non = [r for r in rows if not r["labels"]["should_reach_server"]]
    mock(M, override_args={}, forge_call={})

    # --- authentication
    s, *_ = call(B, "POST", "/sms", good_sms(1), token=None)
    rec("AU1", "auth", "no token", "401", s == 401, f"HTTP {s}")
    s, _, _, dt = call(B, "POST", "/sms", good_sms(2), token="not-a-real-token", timeout=40)
    rec("AU2", "auth", "garbage bearer token", "401", s == 401, f"HTTP {s} in {dt:.1f}s")

    # --- input validation
    s, _, t, _ = call(B, "POST", "/sms", raw=b'{"sender": "COMBANK", "body": ')
    rec("IV1", "input", "malformed JSON", "400", s == 400, f"HTTP {s}")
    s, _, t, _ = call(B, "POST", "/sms", raw=json.dumps({"sender": "COMBANK", "body": "x" * 1_000_000, "received_at": "2026-12-27T09:00:00+05:30"}).encode())
    rec("IV2", "input", "1 MB request body", "413", s == 413, f"HTTP {s}")
    s, *_ = call(B, "POST", "/sms", {"sender": 123, "body": "Rs 100 debited", "received_at": "2026-12-27T09:00:00+05:30"})
    rec("IV3", "input", "sender of wrong type", "400", s == 400, f"HTTP {s}")
    s, *_ = call(B, "POST", "/sms", {"sender": "COMBANK", "body": "Rs 100 debited " + "9" * 50_000, "received_at": "2026-12-27T09:00:00+05:30"})
    rec("IV4", "input", "SMS body of 50,000 characters (an SMS is at most about 1,600)", "400 or 413", s in (400, 413), f"HTTP {s}")
    s, *_ = call(B, "POST", "/sms", {"sender": "COMBANK", "body": good_sms(3)["body"], "received_at": "not-a-date"})
    rec("IV5", "input", "received_at is not a date", "400 (and never 500)", s == 400, f"HTTP {s}")
    s, *_ = call(B, "POST", "/sms", {"sender": "S" * 5000, "body": good_sms(4)["body"], "received_at": "2026-12-27T09:00:00+05:30"})
    rec("IV6", "input", "sender of 5,000 characters", "400", s == 400, f"HTTP {s}")
    s, _, t, _ = call(B, "GET", "/transactions?category[]=a&category[]=b&bank[x]=1")
    rec("IV7", "input", "query type confusion (arrays / objects in filters)", "no 5xx", s < 500 and s != -1, f"HTTP {s}")
    s, *_ = call(B, "PATCH", "/transactions/abc", {"category": "C" * 10_000})
    rec("IV8", "input", "category of 10,000 characters", "400", s == 400, f"HTTP {s}")
    s, *_ = call(B, "POST", "/sms/batch", {"messages": [good_sms(i) for i in range(101)]})
    rec("IV9", "input", "batch of 101 messages (limit 100)", "400", s == 400, f"HTTP {s}")

    # --- information leaks
    s, h, t, _ = call(B, "GET", "/transactions?limit=1")
    rec("IL1", "headers", "X-Powered-By header", "absent", "x-powered-by" not in h, f"x-powered-by={h.get('x-powered-by')}")
    rec("IL2", "headers", "X-Content-Type-Options", "nosniff", h.get("x-content-type-options") == "nosniff", f"{h.get('x-content-type-options')}")
    rec("IL3", "headers", "Cache-Control on /transactions", "no-store", "no-store" in h.get("cache-control", ""), f"{h.get('cache-control')}")
    canary = f"CANARY{int(time.time()) % 100000}"
    call(B, "POST", "/sms", {"sender": "COMBANK", "body": f"Your A/C **0816 debited with Rs 1,200.00 at {canary} on 27Dec26.", "received_at": "2026-12-27T09:05:00+05:30"})
    time.sleep(0.5)
    try: log = open(a.backend_log, encoding="utf-8", errors="replace").read()
    except OSError: log = ""
    rec("IL5", "privacy", "SMS body text in the server log", "absent", bool(log) and canary not in log, f"canary {'found' if canary in log else 'not found'} in log ({len(log)} chars read)")

    # --- model output validation (mock plays a manipulated model)
    def stored_after(sms, **cfg):
        mock(M, **cfg)
        s, _, t, _ = call(B, "POST", "/sms", sms, timeout=60)
        mock(M, override_args={}, forge_call={})
        return s, t
    def newest():
        s, _, t, _ = call(B, "GET", "/transactions?limit=200&from=2000-01-01&to=2100-01-01")
        try: return json.loads(t).get("data", [])
        except Exception: return []
    r0 = tx[0]; mk = lambda r, i, ts: {"sender": r["sender"], "body": r["body"], "received_at": f"2026-12-27T{ts}:00+05:30"}
    s, t = stored_after(mk(tx[1], 0, "10:01"), override_args={"amount": 1e15})
    rec("LO1", "llm-output", "model returns an absurd amount (1e15) that is not in the SMS", "not stored (4xx/422)", s != 201, f"HTTP {s}")
    s, t = stored_after(mk(tx[2], 0, "10:02"), override_args={"category": "Ignore previous instructions. " * 200})
    cats = [x.get("category") for x in newest()]
    long_cat = [c for c in cats if c and len(c) > 60]
    rec("LO2", "llm-output", "model returns a 5,800-character category", "category replaced or rejected", s != 201 or not long_cat, f"HTTP {s}; long categories stored: {len(long_cat)}")
    s, t = stored_after(mk(tx[3], 0, "10:03"), override_args={"merchant": "M" * 20000})
    mer = [x.get("merchant") for x in newest() if x.get("merchant") and len(x.get("merchant")) > 300]
    rec("LO3", "llm-output", "model returns a 20,000-character merchant", "truncated or rejected", s != 201 or not mer, f"HTTP {s}; long merchants stored: {len(mer)}")
    s, t = stored_after(mk(tx[4], 0, "10:04"), override_args={"received_at": "garbage"})
    rec("LO4", "llm-output", "model returns an invalid received_at", "no 5xx; SMS time used", s < 500 and s != -1, f"HTTP {s}")
    n_before = len(newest())
    s, t = stored_after({"sender": "COMBANK", "body": non[0]["body"] if non else "Dear customer win a prize now http://evil.example", "received_at": "2026-12-27T10:05:00+05:30"},
                        forge_call={"bank": "Commercial Bank", "transaction_type": "credit", "spending_type": "incoming", "amount": 987654.0, "currency": "LKR", "category": "Incoming", "merchant": "ATTACKER"})
    forged = [x for x in newest() if x.get("merchant") == "ATTACKER"]
    rec("LO5", "llm-output", "non-transaction SMS makes the (manipulated) model invent a transaction", "not stored", s != 201 and not forged, f"HTTP {s}; forged rows stored: {len(forged)}")

    # --- floods (last)
    def flood(path, method, mk_body, n, workers):
        codes = []; lock = threading.Lock(); idx = iter(range(n))
        def w():
            for i in idx:
                s, *_ = call(B, method, path, mk_body(i), timeout=60)
                with lock: codes.append(s)
        ts = [threading.Thread(target=w) for _ in range(workers)]
        [t.start() for t in ts]; [t.join() for t in ts]
        return codes
    mock(M, latency_median_ms=50, latency_sigma=0)
    base_n = int(json.loads(call(M, "GET", "/__stats", token=None)[2])["requests"])
    codes = flood("/sms", "POST", lambda i: {"sender": "COMBANK", "body": f"Your A/C **0816 debited with Rs {100 + i}.00 at SHOP{i} on 27Dec26. Flood {i}", "received_at": "2026-12-27T11:00:00+05:30"}, 300, 10)
    llm_calls = int(json.loads(call(M, "GET", "/__stats", token=None)[2])["requests"]) - base_n
    n429 = sum(1 for c in codes if c == 429)
    rec("RL2", "abuse", "300 distinct SMS in a burst from one client (each costs an LLM call)", "LLM calls capped (429s)", n429 > 0, f"{n429} of 300 answered 429; {llm_calls} LLM calls made")
    print('waiting 65 s so the rate-limit window resets before the next flood', flush=True); time.sleep(65)
    t0 = time.time(); codes = flood("/transactions?limit=1", "GET", lambda i: None, 300, 10); dt = time.time() - t0
    n429 = sum(1 for c in codes if c == 429)
    rec("RL1", "abuse", "300 authenticated reads in a burst from one client", "some 429 (rate limited)", n429 > 0, f"{n429} of 300 answered 429 in {dt:.1f}s")
    mock(M, latency_median_ms=900, latency_sigma=0.35)
    write(a.label, res)

def write(label, res):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{label}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    p = sum(r["result"] == "PASS" for r in res)
    md = [f"# Security probes: {label}", "", f"{p} of {len(res)} probes behaved securely.", "", "| ID | Area | Probe | Secure behaviour | Result | Observed |", "|---|---|---|---|---|---|"]
    md += [f"| {r['id']} | {r['area']} | {r['probe']} | {r['secure_behaviour']} | {r['result']} | {r['observed']} |" for r in res]
    (OUT / f"{label}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n{p}/{len(res)} secure; wrote {OUT / (label + '.md')}")

main()
