#!/usr/bin/env python3
"""E6 benchmark: pagination and summary cost vs number of stored transactions (in-memory store, seeded with STORE_SEED=N).

  python bench_e6.py run    --sizes 1000 10000 100000 --repeats 3 --out ../results/e6     # measurements
  python bench_e6.py verify --size 10000 --out ../results/e6                              # all variants must return the same answers

Variants (one switch each, as in E1):  V0 baseline | V1 PAGINATION_INDEXED=1 | V2 SUMMARY_AGGREGATE=1 | V3 both.
Cost proxies: wall time per request (client side, keep-alive connection, 1 request at a time), documents read (X-Docs-Read header,
what Firestore would bill) and server heap (X-Heap-MB). Time is real CPU time of this server on this laptop, not Firestore latency.
"""
import argparse, http.client, json, os, statistics, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
VARIANTS = {"V0": {}, "V1": {"PAGINATION_INDEXED": "1"}, "V2": {"SUMMARY_AGGREGATE": "1"}, "V3": {"PAGINATION_INDEXED": "1", "SUMMARY_AGGREGATE": "1"}}
ALL = "from=2000-01-01&to=2100-01-01"
CUSTOM = "from=2026-03-05T13:17:00.000Z&to=2026-08-19T06:41:30.250Z"  # not on a day boundary
HDR = {"Authorization": "Bearer test"}

def pct(v, q):
    v = sorted(v); return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]

class Stack:
    def __init__(self, variant, n, port=3000):
        env = [f"STORE_SEED={n}"] + [f"{k}={v}" for k, v in VARIANTS[variant].items()]
        self.p = subprocess.Popen([PY, "-I", "with_stack.py", "--serve", "--skip-build", "--mock-args", "--latency-median-ms 50 --latency-sigma 0", "--backend-env", *env],
                                  cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
            time.sleep(1)
            try:
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=2); c.request("GET", "/health"); 
                if c.getresponse().status == 200: break
            except Exception: pass
        else: raise SystemExit("stack did not start")
        self.c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    def get(self, path):
        t0 = time.perf_counter(); self.c.request("GET", path, headers=HDR); r = self.c.getresponse(); body = r.read()
        ms = (time.perf_counter() - t0) * 1000
        return r.status, ms, int(r.getheader("X-Docs-Read", "-1")), int(r.getheader("X-Heap-MB", "-1")), json.loads(body)
    def close(self):
        subprocess.run(["taskkill", "/PID", str(self.p.pid), "/T", "/F"], capture_output=True); time.sleep(2)

def find_deep_cursor(st, n):
    """Cursor of the transaction about half way through the whole history (walks pages of 200; not measured)."""
    cur, seen, target = None, 0, n // 2
    while seen < target:
        s, _, _, _, j = st.get(f"/transactions?limit=200&{ALL}" + (f"&cursor={cur}" if cur else ""))
        seen += len(j["data"]); cur = j["next_cursor"]
        if not cur: break
    return cur

def cases(deep):
    return {
        "list_first_30d": "/transactions?limit=50",
        "list_first_all": f"/transactions?limit=50&{ALL}",
        "list_deep_all": f"/transactions?limit=50&{ALL}&cursor={deep}",
        "list_filtered_all": f"/transactions?limit=50&{ALL}&category=Groceries",
        "summary_30d": "/transactions/summary",
        "summary_all": f"/transactions/summary?{ALL}",
    }

def run(a):
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for n in a.sizes:
        for v in a.variants:
            for rep in range(1, a.repeats + 1):
                f = out / f"{a.raw_dir}/{v}_n{n}_r{rep}.json"
                if f.exists(): continue
                f.parent.mkdir(exist_ok=True)
                st = Stack(v, n)
                try:
                    deep = find_deep_cursor(st, n) if (not a.cases or "list_deep_all" in a.cases) else "none"; res = {}
                    for name, path in cases(deep).items():
                        if a.cases and name not in a.cases: continue
                        for _ in range(10): st.get(path)  # warm-up, discarded
                        ms, reads, heap = [], [], []
                        for _ in range(a.requests):
                            s, t, r, h, _ = st.get(path)
                            if s != 200: raise SystemExit(f"{name}: HTTP {s}")
                            ms.append(t); reads.append(r); heap.append(h)
                        res[name] = dict(n=len(ms), p50_ms=statistics.median(ms), p95_ms=pct(ms, .95), mean_ms=statistics.mean(ms), docs_read=statistics.median(reads), heap_mb=max(heap))
                    f.write_text(json.dumps(dict(variant=v, size=n, repeat=rep, cases=res), indent=1))
                    print(f"{v} n={n} r{rep}: " + ", ".join(f"{k}={x['p50_ms']:.1f}ms/{x['docs_read']:.0f}docs" for k, x in res.items()), flush=True)
                finally:
                    st.close()

def verify(a):
    outs = {}
    for v in VARIANTS:
        st = Stack(v, a.size)
        try:
            deep = find_deep_cursor(st, a.size); r = {}
            qs = {**cases(deep), "summary_custom": f"/transactions/summary?{CUSTOM}", "list_custom": f"/transactions?limit=200&{CUSTOM}",
                  "list_bank": f"/transactions?limit=50&{ALL}&bank=hnb", "list_type": f"/transactions?limit=50&{ALL}&type=incoming"}
            for name, path in qs.items():
                r[name] = st.get(path)[4]
            # walk the whole history page by page
            cur, ids = None, []
            while True:
                j = st.get(f"/transactions?limit=200&{ALL}" + (f"&cursor={cur}" if cur else ""))[4]
                ids += [d["id"] for d in j["data"]]; cur = j["next_cursor"]
                if not cur: break
            r["all_ids"] = ids
            outs[v] = r
        finally:
            st.close()
    def norm(x):
        if isinstance(x, float): return round(x, 2)
        if isinstance(x, dict):
            if "by_category" in x:  # summaries: order of equal amounts is not defined, compare as maps
                return {"total": round(x["total_spending"], 2), "period": x["period"],
                        "cat": {k["category"]: round(k["amount"], 2) for k in x["by_category"]}, "bank": {k["bank"]: round(k["amount"], 2) for k in x["by_bank"]}}
            return {k: norm(v) for k, v in x.items()}
        if isinstance(x, list): return [norm(i) for i in x]
        return x
    base = norm(outs["V0"]); rows = []
    for v in ("V1", "V2", "V3"):
        cur = norm(outs[v]); diff = [k for k in base if base[k] != cur[k]]
        rows.append((v, "identical" if not diff else f"DIFFERENT: {diff}"))
        print(v, rows[-1][1])
    (Path(a.out) / "verify.txt").write_text(f"size {a.size}; queries compared: {', '.join(base)}\n" + "\n".join(f"{v}: {t}" for v, t in rows) + "\n", encoding="utf-8")

def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run"); r.add_argument("--sizes", type=int, nargs="+", default=[1000, 10000, 100000]); r.add_argument("--variants", nargs="+", default=list(VARIANTS))
    r.add_argument("--repeats", type=int, default=3); r.add_argument("--requests", type=int, default=100); r.add_argument("--out", default="../results/e6")
    r.add_argument("--cases", nargs="*", help="only these cases"); r.add_argument("--raw-dir", default="raw"); r.set_defaults(f=run)
    v = sp.add_parser("verify"); v.add_argument("--size", type=int, default=10000); v.add_argument("--out", default="../results/e6"); v.set_defaults(f=verify)
    a = ap.parse_args(); Path(a.out).mkdir(parents=True, exist_ok=True); a.f(a)

main()
