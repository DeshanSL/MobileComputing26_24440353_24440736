#!/usr/bin/env python3
"""Replay the labelled dataset into the phone's EXPERIMENT build through adb broadcasts (task 0.5, phone side).

Each row goes through the app's real path (SmsFilter -> WorkManager job -> POST /sms). Only the .exp app is addressed
(explicit component), never your real app. received_at is rewritten to the current time (keeps the 7-day check out of play).

  python inject_dataset_via_adb.py --rate 1 [--limit 50] [--serial <adb serial>] [--logcat ../results/phone/run1.logcat]
Pacing: --rate N messages per second (default 1), Poisson arrivals with --seed, or --rate 0 for back to back.
With --logcat the script clears logcat, injects, waits --settle seconds, then saves only the BLK_PIPE lines.
Standard library only; needs adb (found automatically under %LOCALAPPDATA%\\Android\\Sdk\\platform-tools).
"""
import argparse, base64, json, os, random, shutil, subprocess, sys, time
from datetime import datetime
from pathlib import Path

PKG = "com.budgetlk.app.exp"
CMP = f"{PKG}/com.budgetlk.app.sms.DebugSmsInjector"


def find_adb(explicit):
    if explicit: return explicit
    p = shutil.which("adb")
    if p: return p
    cand = Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk" / "platform-tools" / "adb.exe"
    if cand.exists(): return str(cand)
    sys.exit("adb not found; pass --adb")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(Path(__file__).resolve().parent.parent / "data" / "sms_synthetic.jsonl"))
    ap.add_argument("--adb"); ap.add_argument("--serial")
    ap.add_argument("--rate", type=float, default=1.0); ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--seed", type=int, default=26); ap.add_argument("--settle", type=float, default=20)
    ap.add_argument("--include-ambiguous", action="store_true")
    ap.add_argument("--logcat", help="save the BLK_PIPE log lines of this run to this file")
    a = ap.parse_args()
    adb = [find_adb(a.adb)] + (["-s", a.serial] if a.serial else [])

    def run(*args, **kw):
        return subprocess.run(adb + list(args), capture_output=True, text=True, **kw)

    pk = run("shell", "pm", "list", "packages", PKG)
    if PKG not in pk.stdout:
        sys.exit(f"{PKG} is not installed on the device (adb said: {pk.stdout.strip() or pk.stderr.strip()})")
    rows = [json.loads(l) for l in Path(a.data).read_text(encoding="utf-8").splitlines() if l.strip()]
    if not a.include_ambiguous: rows = [r for r in rows if not r.get("ambiguous")]
    if a.limit: rows = rows[: a.limit]
    if a.logcat: run("logcat", "-c")
    rng = random.Random(a.seed); t0 = time.time(); nxt = t0; sent = failed = 0
    for r in rows:
        if a.rate > 0:
            nxt += rng.expovariate(a.rate)
            d = nxt - time.time()
            if d > 0: time.sleep(d)
        ts = datetime.now().astimezone().isoformat(timespec="seconds")
        b64 = base64.b64encode(r["body"].encode("utf-8")).decode()
        out = run("shell", "am", "broadcast", "-n", CMP, "-a", "com.budgetlk.app.INJECT_SMS",
                  "--es", "sender", r["sender"], "--es", "body_b64", b64, "--es", "received_at", ts)
        if "Broadcast completed" in out.stdout: sent += 1
        else: failed += 1; print("broadcast failed:", r["id"], out.stdout.strip()[:200], out.stderr.strip()[:200])
    print(f"injected {sent}/{len(rows)} in {time.time() - t0:.1f}s ({failed} failed)")
    if a.logcat:
        print(f"waiting {a.settle:.0f}s for the jobs to finish...")
        time.sleep(a.settle)
        log = run("logcat", "-d", "-s", "BLK_PIPE:I").stdout
        Path(a.logcat).parent.mkdir(parents=True, exist_ok=True)
        Path(a.logcat).write_text(log, encoding="utf-8")
        print("saved", sum(1 for l in log.splitlines() if "BLK_PIPE" in l), "log lines to", a.logcat)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
