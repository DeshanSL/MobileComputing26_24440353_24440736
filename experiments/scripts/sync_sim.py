#!/usr/bin/env python3
"""E7a: reference client for the delta-sync protocol, run against the real backend (in-memory store, DELTA_SYNC=1).

  python sync_sim.py bytes    # bytes moved to refresh a cache after k changes: full re-download vs delta (vs today's first-page load)
  python sync_sim.py fuzz     # randomized operations on two "devices"; the client cache must equal the server after the final sync
  python sync_sim.py conflicts# edit after delete, delete vs edit, tombstone older than its TTL, duplicate SMS after a user edit

The Kotlin client in the app implements the same protocol (see docs/mock-stack.md); this script tests the protocol and the server.
"""
import argparse, gzip, http.client, json, random, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "results" / "e7"
ALL = "from=2000-01-01&to=2100-01-01"
HDR = {"Authorization": "Bearer test", "Content-Type": "application/json"}

class Stack:
    def __init__(self, n, extra_env=()):
        env = [f"STORE_SEED={n}", "DELTA_SYNC=1", *extra_env]
        self.p = subprocess.Popen([sys.executable, "-I", "with_stack.py", "--serve", "--skip-build", "--mock-args", "--latency-median-ms 20 --latency-sigma 0", "--backend-env", *env],
                                  cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
            time.sleep(1)
            try:
                c = http.client.HTTPConnection("127.0.0.1", 3000, timeout=2); c.request("GET", "/health")
                if c.getresponse().status == 200: break
            except Exception: pass
        else: raise SystemExit("stack did not start")
    def close(self):
        subprocess.run(["taskkill", "/PID", str(self.p.pid), "/T", "/F"], capture_output=True); time.sleep(2)

class Api:
    """Plain HTTP with byte counting. Retrofit/OkHttp sends gzip when the server supports it; we report raw and gzip-compressed body sizes."""
    def __init__(self): self.c = http.client.HTTPConnection("127.0.0.1", 3000, timeout=60); self.raw = 0; self.gz = 0; self.requests = 0
    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        for attempt in (0, 1):
            try: self.c.request(method, path, data, HDR); r = self.c.getresponse(); b = r.read(); break
            except (ConnectionError, http.client.HTTPException):   # server closed an idle keep-alive connection
                self.c.close(); self.c = http.client.HTTPConnection("127.0.0.1", 3000, timeout=60)
                if attempt: raise
        self.raw += len(b); self.gz += len(gzip.compress(b)) if b else 0; self.requests += 1
        return r.status, (json.loads(b) if b and r.getheader("Content-Type", "").startswith("application/json") else None)
    def reset(self): self.raw = self.gz = self.requests = 0

class Client:
    def __init__(self, api): self.api = api; self.cache = {}; self.cursor = None; self.queue = []; self.conflicts = 0; self.resyncs = 0
    def edit(self, id, cat): # offline-capable: apply locally, queue for the server
        if id in self.cache: self.cache[id]["category"] = cat; self.queue.append(("patch", id, cat))
    def delete(self, id):
        if id in self.cache: del self.cache[id]; self.queue.append(("delete", id, None))
    def push(self):
        q, self.queue = self.queue, []
        for op, id, cat in q:
            s, _ = self.api.call("PATCH", f"/transactions/{id}", {"category": cat}) if op == "patch" else self.api.call("DELETE", f"/transactions/{id}")
            if s == 404: self.conflicts += 1          # the record is already gone on the server: drop the edit
            elif s >= 500 or s == -1: self.queue.append((op, id, cat))
    def pull(self):
        while True:
            s, j = self.api.call("GET", "/transactions/changes?limit=200" + (f"&cursor={self.cursor}" if self.cursor else ""))
            if s == 410: self.cache.clear(); self.cursor = None; self.resyncs += 1; continue
            assert s == 200, s
            for c in j["changes"]:
                if c["op"] == "upsert": self.cache[c["txn"]["id"]] = c["txn"]
                else: self.cache.pop(c["id"], None)
            self.cursor = j["next_cursor"]
            if not j["has_more"]: return
    def sync(self): self.push(); self.pull()

def server_state(api):
    out, cur = {}, None
    while True:
        s, j = api.call("GET", f"/transactions?limit=200&{ALL}" + (f"&cursor={cur}" if cur else ""))
        for d in j["data"]: out[d["id"]] = d
        cur = j["next_cursor"]
        if not cur: return out

def bodies():
    rows = [json.loads(l) for l in open(HERE.parent / "data/sms_synthetic.jsonl", encoding="utf-8") if l.strip()]
    return [r for r in rows if r["labels"]["should_reach_server"] and not r["ambiguous"]]

class Other:
    """The 'other device': creates transactions (through POST /sms with the mock LLM), edits and deletes on the server."""
    def __init__(self, api, seed=1): self.api = api; self.rng = random.Random(seed); self.pool = bodies(); self.n = 0
    def create(self):
        r = self.rng.choice(self.pool); self.n += 1
        s, _ = self.api.call("POST", "/sms", {"sender": r["sender"], "body": r["body"], "received_at": f"2026-{1 + self.n % 12:02d}-{1 + self.n % 27:02d}T{self.n % 24:02d}:{self.n % 60:02d}:{(self.n * 7) % 60:02d}+05:30"})
        return s
    def edit(self, id, cat): return self.api.call("PATCH", f"/transactions/{id}", {"category": cat})[0]
    def delete(self, id): return self.api.call("DELETE", f"/transactions/{id}")[0]

def scenario_bytes(a):
    rows = []
    for n in (1000, 10000):
        st = Stack(n)
        try:
            for k in (1, 10, 100):
                api = Api(); other = Other(api, seed=k); cl = Client(api)
                cl.pull(); snap = (api.raw, api.gz, api.requests); api.reset()
                ids = list(cl.cache)
                rng = random.Random(k); nn = int(k * .7) or 1; ne = int(k * .2); nd = k - nn - ne
                for _ in range(nn): other.create()
                for i in rng.sample(ids, ne): other.edit(i, "Dining")
                for i in rng.sample([x for x in ids], nd): other.delete(i)
                api.reset()
                cl.pull(); delta = (api.raw, api.gz, api.requests); api.reset()
                # full re-download (what a cache without a change feed would have to do)
                cur = None
                while True:
                    s, j = api.call("GET", f"/transactions?limit=200&{ALL}" + (f"&cursor={cur}" if cur else "")); cur = j["next_cursor"]
                    if not cur: break
                full = (api.raw, api.gz, api.requests); api.reset()
                api.call("GET", "/transactions?limit=50"); first = (api.raw, api.gz, api.requests)
                ok = cl.cache.keys() == server_state(api).keys()
                rows.append(dict(N=n, changes=k, delta_raw=delta[0], delta_gz=delta[1], delta_req=delta[2], full_raw=full[0], full_gz=full[1], full_req=full[2],
                                 today_first_page_raw=first[0], snapshot_raw=snap[0], snapshot_req=snap[2], cache_matches_server=ok))
                print(rows[-1], flush=True)
        finally: st.close()
    OUT.mkdir(parents=True, exist_ok=True); (OUT / "bytes.json").write_text(json.dumps(rows, indent=1))
    md = ["| N | changes k | delta bytes (raw / gzip) | full re-download bytes (raw / gzip) | full / delta | requests delta / full | today's first page (raw) | cache == server |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['N']} | {r['changes']} | {r['delta_raw']:,} / {r['delta_gz']:,} | {r['full_raw']:,} / {r['full_gz']:,} | {r['full_raw'] / max(1, r['delta_raw']):.0f}x | {r['delta_req']} / {r['full_req']} | {r['today_first_page_raw']:,} | {r['cache_matches_server']} |")
    md += ["", "Initial snapshot (empty cache, one-time cost): " + ", ".join(f"N={r['N']}: {r['snapshot_raw']:,} bytes in {r['snapshot_req']} requests" for r in rows if r['changes'] == 1)]
    (OUT / "bytes.md").write_text("\n".join(md) + "\n"); print("\n".join(md))

def scenario_fuzz(a):
    st = Stack(200); bad = 0; total_ops = 0
    try:
        api = Api()
        for seq in range(a.sequences):
            rng = random.Random(seq); other = Other(api, seed=seq); cl = Client(api); cl.sync()
            for _ in range(a.ops):
                total_ops += 1
                r = rng.random(); live = list(cl.cache) or list(server_state(api))
                if r < .25: other.create()
                elif r < .40: other.edit(rng.choice(live), rng.choice(["Dining", "Travel", "Other"]))
                elif r < .50: other.delete(rng.choice(live))
                elif r < .65: cl.edit(rng.choice(live), rng.choice(["Utilities", "Shopping", "Other"]))   # offline edit: queued
                elif r < .72: cl.delete(rng.choice(live))                                                # offline delete: queued
                else: cl.sync()
            cl.sync()
            srv = server_state(api)
            same = cl.cache.keys() == srv.keys() and all(cl.cache[i]["category"] == srv[i]["category"] for i in srv)
            if not same:
                bad += 1; print("MISMATCH in sequence", seq, "missing", len(srv.keys() - cl.cache.keys()), "extra", len(cl.cache.keys() - srv.keys()), flush=True)
        res = dict(sequences=a.sequences, ops_per_sequence=a.ops, total_ops=total_ops, mismatches=bad)
        OUT.mkdir(parents=True, exist_ok=True); (OUT / "fuzz.json").write_text(json.dumps(res, indent=1)); print(res)
    finally: st.close()

def scenario_conflicts(a):
    res = []
    def rec(name, ok, note): res.append(dict(case=name, passed=bool(ok), note=note)); print(("PASS " if ok else "FAIL ") + name + ": " + note, flush=True)
    st = Stack(50, ["TOMBSTONE_TTL_DAYS=0.00006"])  # about 5 s
    try:
        api = Api(); other = Other(api); cl = Client(api); cl.sync(); ids = list(cl.cache)
        # C1 the client edits a record that another device deleted
        cl.edit(ids[0], "Travel"); other.delete(ids[0]); cl.sync(); srv = server_state(api)
        rec("C1 edit after remote delete", ids[0] not in cl.cache and ids[0] not in srv and cl.conflicts == 1, f"conflicts counted: {cl.conflicts}; record gone on both sides")
        # C2 the client deletes a record that another device edited: delete wins
        cl.delete(ids[1]); other.edit(ids[1], "Dining"); cl.sync(); srv = server_state(api)
        rec("C2 delete vs remote edit (delete wins)", ids[1] not in cl.cache and ids[1] not in srv, "record deleted everywhere")
        # C3 duplicate SMS after the user deleted the transaction, and after the user edited it
        o = Other(api, seed=9); row = o.pool[0]; ts = "2026-02-02T10:00:00+05:30"
        s1 = api.call("POST", "/sms", {"sender": row["sender"], "body": row["body"], "received_at": ts})[0]; cl.sync()
        tid = next(i for i, d in cl.cache.items() if d["raw_sms"] == row["body"]); cl.edit(tid, "Education"); cl.sync()
        s2 = api.call("POST", "/sms", {"sender": row["sender"], "body": row["body"], "received_at": ts})[0]; cl.sync()
        rec("C3a duplicate SMS keeps the user's category", s1 == 201 and s2 == 200 and cl.cache[tid]["category"] == "Education", f"POST codes {s1},{s2}; category {cl.cache[tid]['category']}")
        cl.delete(tid); cl.sync(); s3 = api.call("POST", "/sms", {"sender": row["sender"], "body": row["body"], "received_at": ts})[0]; cl.sync()
        rec("C3b a deleted transaction does not come back when its SMS is re-sent", s3 == 200 and tid not in cl.cache, f"POST code {s3}")
        # C4 tombstone older than its TTL: an offline client must resync from scratch
        victim = next(i for i in cl.cache if i not in (tid,)); other.delete(victim)
        time.sleep(7)
        api2 = Api(); fresh = Client(api2); fresh.sync()  # any request triggers the server's cleanup
        before = cl.resyncs; cl.sync(); srv = server_state(api)
        rec("C4 cursor older than the forgotten tombstones forces a resync", cl.resyncs == before + 1 and victim not in cl.cache and cl.cache.keys() == srv.keys(), f"resyncs {cl.resyncs - before}; cache equals server: {cl.cache.keys() == srv.keys()}")
        # C5 refused cursors
        s = api.call("GET", "/transactions/changes?cursor=nonsense")[0]; s2 = api.call("GET", "/transactions/changes?cursor=" + "a" * 100)[0]
        rec("C5 malformed cursor answered with 410, oversized cursor with 400", s == 410 and s2 == 400, f"{s}, {s2}")
    finally: st.close()
    OUT.mkdir(parents=True, exist_ok=True); (OUT / "conflicts.json").write_text(json.dumps(res, indent=1))

ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
sp.add_parser("bytes").set_defaults(f=scenario_bytes)
fz = sp.add_parser("fuzz"); fz.add_argument("--sequences", type=int, default=60); fz.add_argument("--ops", type=int, default=40); fz.set_defaults(f=scenario_fuzz)
sp.add_parser("conflicts").set_defaults(f=scenario_conflicts)
a = ap.parse_args(); a.f(a)
