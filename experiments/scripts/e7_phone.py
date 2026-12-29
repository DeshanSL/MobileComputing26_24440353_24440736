#!/usr/bin/env python3
"""E7b on the phone (USB attached): read path with and without the local cache, online and offline, plus offline edits.

Prerequisites: the E7 build of com.budgetlk.app.exp is installed, the phone reaches the laptop server, and the server runs with
  python with_stack.py --serve --skip-build --backend-env DELTA_SYNC=1 STORE_SEED=2000
Run:   python e7_phone.py run --repeats 10 --out ../results/e7/phone
It changes ONLY com.budgetlk.app.exp (force-stop, config, probes) and switches the phone's Wi-Fi off and on for the offline cases.
Each measurement is a fresh process: force-stop, then the probe broadcast starts the app cold and times the repository call
(DebugSmsInjector.e7Probe: the same calls the list and dashboard screens make, without rendering).
"""
import argparse, json, os, re, statistics, subprocess, sys, time, urllib.request
from pathlib import Path

ADB = os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe")
PKG = "com.budgetlk.app.exp"
CMP = f"{PKG}/com.budgetlk.app.sms.DebugSmsInjector"
SERVER = "192.168.137.1"

def adb(*a):
    return subprocess.run([ADB, *a], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout

def cfg(**kv):
    args = ["shell", "am", "broadcast", "-n", CMP, "-a", "com.budgetlk.app.SET_CONFIG"]
    for k, v in kv.items(): args += ["--es", k, str(v).lower()]
    adb(*args)

def probe(what, wait=4.0, **extra):
    adb("logcat", "-c")
    args = ["shell", "am", "broadcast", "-n", CMP, "-a", "com.budgetlk.app.E7_PROBE", "--es", "what", what]
    for k, v in extra.items(): args += ["--es", k, str(v)]
    adb(*args)
    for _ in range(int(wait * 10)):
        time.sleep(0.1)
        out = adb("logcat", "-d", "-s", "BLK_PIPE:I")
        m = [l for l in out.splitlines() if f"ev=probe_{what}" in l]
        if m: return dict(re.findall(r"(\w+)=(\S+)", m[-1].split("mono=")[1]))
    return {"ok": "timeout"}

def wifi(on):
    adb("shell", "svc", "wifi", "enable" if on else "disable")
    if on:
        for _ in range(40):
            time.sleep(1)
            if "200 OK" in adb("shell", f"printf 'GET /health HTTP/1.0\\r\\n\\r\\n' | toybox nc -w 2 {SERVER} 3000"): return
        sys.exit("Wi-Fi did not come back")
    else: time.sleep(3)

def server_get(path):
    req = urllib.request.Request("http://127.0.0.1:3000" + path, headers={"Authorization": "Bearer test"})
    return json.load(urllib.request.urlopen(req, timeout=20))

def pct(v, q): v = sorted(v); return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]

def run(a):
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True); res = {}
    print("health:", adb("shell", f"printf 'GET /health HTTP/1.0\\r\\n\\r\\n' | toybox nc -w 3 {SERVER} 3000").splitlines()[:1])
    cfg(cache=True); adb("shell", "am", "force-stop", PKG)
    first = probe("sync", wait=30); print("initial sync:", first)   # fills the cache (and tests the 3->4 database migration)
    for state in ("online", "offline"):
        if state == "offline": print("switching the phone's Wi-Fi OFF (it will be turned back on)"); wifi(False)
        for mode, cache in (("network_only", False), ("cache", True)):
            cfg(cache=cache)
            for what in ("list", "summary"):
                ms, oks, src = [], 0, set()
                for _ in range(a.repeats):
                    adb("shell", "am", "force-stop", PKG); time.sleep(1)
                    r = probe(what)
                    if r.get("ok") == "true": oks += 1; ms.append(float(r["ms"])); src.add(r.get("source"))
                res[f"{state}/{mode}/{what}"] = dict(runs=a.repeats, ok=oks, p50_ms=statistics.median(ms) if ms else None, p95_ms=pct(ms, .95) if ms else None, source=sorted(src))
                print(state, mode, what, res[f"{state}/{mode}/{what}"], flush=True)
    # offline edit and delete, then reconnect and check the server
    cfg(cache=True)
    print("offline edit/delete test (Wi-Fi is still off)")
    ids = [t["id"] for t in server_get("/transactions?limit=3&from=2000-01-01&to=2100-01-01")["data"]]
    e = probe("edit", id=ids[0], category="Dining"); d = probe("delete", id=ids[1])
    res["offline_edit"] = dict(edit=e, delete=d)
    wifi(True)
    s = probe("sync", wait=30); st = probe("state")
    srv = server_get("/transactions?limit=200&from=2000-01-01&to=2100-01-01")["data"]
    res["after_reconnect"] = dict(sync=s, state=st, server_category_of_edited=next((t["category"] for t in srv if t["id"] == ids[0]), None), deleted_still_on_server=any(t["id"] == ids[1] for t in srv))
    print(res["after_reconnect"])
    (out / "e7_phone.json").write_text(json.dumps(res, indent=1))
    md = ["| network | read path | screen call | ok / runs | p50 ms | p95 ms | served from |", "|---|---|---|---|---|---|---|"]
    for k, v in res.items():
        if k.count("/") == 2:
            s_, m_, w_ = k.split("/"); f = lambda x: "-" if x is None else f"{x:.0f}"
            md.append(f"| {s_} | {m_} | {w_} | {v['ok']} / {v['runs']} | {f(v['p50_ms'])} | {f(v['p95_ms'])} | {','.join(map(str, v['source'])) or '-'} |")
    (out / "e7_phone.md").write_text("\n".join(md) + "\n"); print("\n".join(md))

ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
r = sp.add_parser("run"); r.add_argument("--repeats", type=int, default=10); r.add_argument("--out", default="../results/e7/phone"); r.set_defaults(f=run)
a = ap.parse_args(); a.f(a)
