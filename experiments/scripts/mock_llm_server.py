#!/usr/bin/env python3
"""Mock OpenRouter-style LLM server with fault injection (experiment task 0.4).

It answers POST /api/v1/chat/completions (and /chat/completions) with the tool call the real LLM
would be expected to make, taken from the labelled dataset (ground truth), so the whole pipeline
can be exercised repeatably, for free, with controlled latency and failures. Standard library only.

Run:      python mock_llm_server.py --port 8089 [--seed 26] [--log ../results/mock_requests.jsonl]
Backend:  OPENROUTER_BASE_URL=http://127.0.0.1:8089/api/v1 STORE_BACKEND=memory API_TOKEN=test npm run dev

Behaviour knobs (CLI flags set the start-up values; change them live with POST /__config):
  latency_median_ms  median response time (lognormal). Default 900.
  latency_sigma      lognormal sigma. 0 = fixed latency. Default 0.35 (p95 about 1.8x median).
  error_rate         fraction answered with HTTP error_status (default 503) after the latency
  retry_after_s      if > 0, error responses carry a Retry-After header
  timeout_rate       fraction that hang for hang_ms without answering (default 60000 ms)
  drop_rate          fraction where the connection is closed with no response
  bad_body_rate      fraction answered 200 with a non-JSON body (HTML error page)
  bad_args_rate      fraction answered 200 with tool-call arguments that are not valid JSON
  override_args      (E5) dict merged into every tool call's arguments, to test server-side validation
  forge_call         (E5) dict: non-transaction SMS also get a tool call with these arguments (simulated prompt injection)
  fail_first_n       the first N attempts for each distinct SMS fail with error_status (transient failure)
  rate_limit_per_s   if > 0, a sliding 1 s window; arrivals above N are answered 429 immediately with
                     Retry-After (retry_after_s, default 1). By default only accepted arrivals count toward the
                     limit; rate_limit_counts_rejected=1 makes rejected ones count too.
Control endpoints:  GET/POST /__config   POST /__reset[?seed=N]   GET /__stats   GET /__health

Limits: latency numbers are an ASSUMED profile, not measured from a real provider. With concurrent
requests the order in which random faults are drawn is not deterministic. It never leaves ground truth
mode: it cannot be fooled by prompt injection, so attack tests need a separate, deliberately vulnerable mode.
"""
import argparse
import hashlib
import json
import math
import random
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

DEFAULTS = {
    "latency_median_ms": 900.0, "latency_sigma": 0.35,
    "error_rate": 0.0, "error_status": 503, "retry_after_s": 0,
    "timeout_rate": 0.0, "hang_ms": 60000,
    "drop_rate": 0.0, "bad_body_rate": 0.0, "bad_args_rate": 0.0,
    "fail_first_n": 0,
    "override_args": {},  # E5 attack tests: dict merged into every tool call's arguments (a model that was talked into odd values)
    "forge_call": {},     # E5 attack tests: if non-empty, SMS that are NOT transactions also get a tool call with these arguments
    "rate_limit_counts_rejected": 0,  # 1 = rejected (429) arrivals also count toward the limit (punishes retries harder)
    "rate_limit_per_s": 0,   # provider rate limit: more than N arrivals in any 1 s window -> HTTP 429 (0 = off)
}


class State:
    def __init__(self, seed, data_dir, log_path):
        self.lock = threading.Lock()
        self.cfg = dict(DEFAULTS)
        self.seed = seed
        self.rng = random.Random(seed)
        self.truth = load_truth(data_dir)
        self.log_path = log_path
        self.log_f = open(log_path, "a", encoding="utf-8") if log_path else None
        self.reset_counters()

    def reset_counters(self, seed=None):
        with self.lock:
            if seed is not None:
                self.seed = seed
            self.rng = random.Random(self.seed)
            self.n = 0
            self.outcomes = {}
            self.attempts = {}   # body hash -> number of requests seen
            self.lat_sum = 0.0
            self.arrivals = []  # arrival times for the rate limit

    def log(self, rec):
        if self.log_f:
            self.log_f.write(json.dumps(rec) + "\n")
            self.log_f.flush()


def load_truth(data_dir):
    truth = {}
    for f in sorted(Path(data_dir).glob("sms_*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                truth[r["body"]] = r["labels"]["transactions"]
    return truth


def parse_user_message(text):
    # "Sender: X\nSMS: <body>\nReceived at: <ts>"  (body may contain newlines)
    m = re.match(r"Sender: (.*?)\nSMS: (.*)\nReceived at: (.*)$", text, re.S)
    return (m.group(1), m.group(2), m.group(3)) if m else (None, text, "")


def tool_calls_for(body, received_at, truth, bad_args, override=None, forge=None):
    txns = truth.get(body, [])
    if not txns and forge:
        txns = [dict(forge)]
    calls = []
    for i, t in enumerate(txns):
        args = {k: v for k, v in t.items() if v is not None}
        args["received_at"] = received_at
        if override:
            args.update(override)
        s = json.dumps(args)
        if bad_args:
            s = s[: max(10, len(s) // 2)]  # truncated JSON
        calls.append({"id": f"call_{i}", "type": "function",
                      "function": {"name": "store_transaction", "arguments": s}})
    return calls


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    state: State = None

    def log_message(self, *a):  # quiet
        pass

    # ---- helpers
    def send_json(self, code, obj, headers=None):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, str(v))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def read_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    # ---- routes
    def do_GET(self):
        st = self.state
        path = urlparse(self.path).path
        if path == "/__health":
            return self.send_json(200, {"status": "ok"})
        if path == "/__config":
            return self.send_json(200, st.cfg)
        if path == "/__stats":
            with st.lock:
                dup = sum(c - 1 for c in st.attempts.values() if c > 1)
                return self.send_json(200, {
                    "requests": st.n, "outcomes": st.outcomes,
                    "distinct_sms": len(st.attempts), "duplicate_calls": dup,
                    "max_attempts_for_one_sms": max(st.attempts.values(), default=0),
                    "mean_planned_latency_ms": round(st.lat_sum / st.n, 1) if st.n else 0,
                    "seed": st.seed,
                })
        self.send_json(404, {"error": "not found"})

    def do_POST(self):
        st = self.state
        u = urlparse(self.path)
        if u.path == "/__config":
            try:
                upd = json.loads(self.read_body() or b"{}")
            except json.JSONDecodeError:
                return self.send_json(400, {"error": "invalid JSON"})
            bad = [k for k in upd if k not in DEFAULTS]
            if bad:
                return self.send_json(400, {"error": f"unknown keys {bad}", "known": list(DEFAULTS)})
            st.cfg.update(upd)
            return self.send_json(200, st.cfg)
        if u.path == "/__reset":
            seed = parse_qs(u.query).get("seed")
            st.reset_counters(int(seed[0]) if seed else None)
            return self.send_json(200, {"status": "reset", "seed": st.seed})
        if u.path.endswith("/chat/completions"):
            return self.chat(st)
        self.send_json(404, {"error": "not found"})

    # ---- the LLM endpoint
    def chat(self, st):
        raw = self.read_body()
        t0 = time.time()
        try:
            req = json.loads(raw)
            user = next(m["content"] for m in reversed(req["messages"]) if m["role"] == "user")
        except Exception:
            return self.send_json(400, {"error": {"message": "malformed request"}})
        sender, body, received_at = parse_user_message(user)
        key = hashlib.sha256(user.encode()).hexdigest()[:12]  # sender+body+received_at, same as the server dedupe key
        cfg = st.cfg

        with st.lock:  # decide this request's fate
            st.n += 1
            rid = st.n
            st.attempts[key] = st.attempts.get(key, 0) + 1
            attempt = st.attempts[key]
            r = [st.rng.random() for _ in range(6)]
            sigma = cfg["latency_sigma"]
            lat = cfg["latency_median_ms"] * (math.exp(st.rng.gauss(0, sigma)) if sigma > 0 else 1.0)
            now = time.time()
            st.arrivals = [a for a in st.arrivals if now - a < 1.0]
            limited = bool(cfg["rate_limit_per_s"]) and len(st.arrivals) >= cfg["rate_limit_per_s"]
            if not limited or cfg["rate_limit_counts_rejected"]:
                st.arrivals.append(now)
            if limited:
                outcome = "rate_limited"
            elif attempt <= cfg["fail_first_n"]:
                outcome = "error"
            elif r[0] < cfg["drop_rate"]:
                outcome = "dropped"
            elif r[1] < cfg["timeout_rate"]:
                outcome = "timeout"
            elif r[2] < cfg["error_rate"]:
                outcome = "error"
            elif r[3] < cfg["bad_body_rate"]:
                outcome = "bad_body"
            elif r[4] < cfg["bad_args_rate"]:
                outcome = "bad_args"
            else:
                outcome = "ok"
            st.outcomes[outcome] = st.outcomes.get(outcome, 0) + 1
            st.lat_sum += lat if outcome not in ("dropped", "timeout", "rate_limited") else 0

        rec = {"ts": t0, "req": rid, "sms": key, "attempt": attempt, "outcome": outcome,
               "planned_latency_ms": round(lat, 1), "sender": sender}

        if outcome == "dropped":
            st.log(rec)
            self.close_connection = True
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            return
        if outcome == "timeout":
            st.log(rec)
            time.sleep(cfg["hang_ms"] / 1000)
            return self.send_json(504, {"error": {"message": "mock gateway timeout"}})

        if outcome == "rate_limited":
            st.log(rec)
            return self.send_json(429, {"error": {"message": "mock rate limit"}},
                                  {"Retry-After": cfg["retry_after_s"] or 1})
        time.sleep(lat / 1000)
        if outcome == "error":
            hdr = {"Retry-After": cfg["retry_after_s"]} if cfg["retry_after_s"] else None
            st.log(rec)
            return self.send_json(cfg["error_status"], {"error": {"message": "mock upstream error"}}, hdr)
        if outcome == "bad_body":
            st.log(rec)
            data = b"<html><body>502 Bad Gateway (mock)</body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        calls = tool_calls_for(body, received_at, st.truth, bad_args=(outcome == "bad_args"),
                               override=st.cfg.get("override_args"), forge=st.cfg.get("forge_call"))
        msg = {"role": "assistant", "content": None if calls else "No transaction found."}
        if calls:
            msg["tool_calls"] = calls
        usage_in = (len(user) + 3000) // 4  # rough: ~3000 chars of system prompt and tools
        usage_out = sum(len(c["function"]["arguments"]) for c in calls) // 4 + 5
        st.log(rec)
        self.send_json(200, {
            "id": f"mock-{rid}", "object": "chat.completion", "model": req.get("model", "mock"),
            "choices": [{"index": 0, "finish_reason": "tool_calls" if calls else "stop", "message": msg}],
            "usage": {"prompt_tokens": usage_in, "completion_tokens": usage_out,
                      "total_tokens": usage_in + usage_out, "estimated": True},
        })


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8089)
    ap.add_argument("--seed", type=int, default=26)
    ap.add_argument("--data-dir", default=str(here.parent / "data"))
    ap.add_argument("--log", help="append one JSON line per request to this file")
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k.replace("_", "-"), type=type(v), default=v)
    a = ap.parse_args()

    st = State(a.seed, a.data_dir, a.log)
    for k in DEFAULTS:
        st.cfg[k] = getattr(a, k)
    Handler.state = st
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    srv.daemon_threads = True
    print(f"mock LLM on http://{a.host}:{a.port}  truth rows: {len(st.truth)}  seed: {a.seed}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
