#!/usr/bin/env python3
"""E2 unplugged session helper (talks only to com.budgetlk.app.exp).

  e2_session.py start --label A1_w120 --variant A1 --window 120   # checks link, resets stats, arms the on-device trace, prints when to unplug
  e2_session.py collect --label A1_w120                            # after re-plugging: pulls logcat + batterystats into results/e2/<label>/

The phone runs the trace by itself (alarms), so USB can be unplugged right after `start`. Plug back in only after the printed time.
"""
import argparse, json, os, re, subprocess, sys, time
from datetime import datetime, timedelta
from pathlib import Path

ADB = os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe")
PKG = "com.budgetlk.app.exp"
ROOT = Path(__file__).resolve().parents[1] / "results" / "e2"
SERVER = "192.168.137.1"
PIPE_FILE = f"/sdcard/Android/data/{PKG}/files/blk_pipe.log"
TRACE = Path(__file__).resolve().parents[2] / "mobile_app/app/src/exp/assets/trace.jsonl"

def adb(*a, check=True):
    r = subprocess.run([ADB, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode: sys.exit(f"adb {' '.join(a)} failed: {r.stderr}")
    return r.stdout

def broadcast(action, **extras):
    args = ["shell", "am", "broadcast", "-n", f"{PKG}/com.budgetlk.app.sms.DebugSmsInjector", "-a", action]
    for k, v in extras.items(): args += ["--es", k, str(v)]
    adb(*args)

def link_check():
    out = adb("shell", f"ping -c 40 -i 0.2 {SERVER}", check=False)
    m = re.search(r"(\d+)% packet loss", out); loss = int(m.group(1)) if m else 100
    rtt = re.search(r"= [\d.]+/([\d.]+)/", out)
    return loss, float(rtt.group(1)) if rtt else None

def start(a):
    d = ROOT / a.label; d.mkdir(parents=True, exist_ok=True)
    loss, rtt = link_check()
    print(f"link check: {loss}% loss, avg RTT {rtt} ms")
    if loss > 2 and not a.force: sys.exit("link not clean (>2% loss): fix the link or rerun with --force")
    h = adb("shell", f"printf 'GET /health HTTP/1.0\\r\\n\\r\\n' | toybox nc -w 3 {SERVER} 3000")
    if "200 OK" not in h: sys.exit("server not reachable from the phone")
    lines = [l for l in TRACE.read_text().splitlines() if l.strip()]
    duration = json.loads(lines[-1])["offset_s"]
    adb("shell", f"rm -f {PIPE_FILE}"); adb("logcat", "-c")  # the on-device file is the primary log (logcat wraps in ~35 min)
    adb("shell", "dumpsys", "batterystats", "--reset")
    batt = adb("shell", "dumpsys battery")
    level0 = int(re.search(r"level: (\d+)", batt).group(1))
    broadcast("com.budgetlk.app.SET_CONFIG", variant=a.variant, window_s=a.window, max_batch=a.max_batch,
              require_unmetered=str(a.unmetered).lower(), battery_not_low=str(a.battery_not_low).lower())
    broadcast("com.budgetlk.app.START_TRACE", delay_s=a.delay, repeats=a.repeats, gap_s=a.gap)
    t0 = datetime.now()
    total = a.delay + a.repeats * duration + (a.repeats - 1) * a.gap + a.window + 240
    end = t0 + timedelta(seconds=total)
    meta = dict(label=a.label, variant=a.variant, window_s=a.window, max_batch=a.max_batch, repeats=a.repeats, gap_s=a.gap,
                delay_s=a.delay, trace_duration_s=duration, link_loss_pct=loss, link_rtt_ms=rtt, battery_level_start=level0,
                started=t0.isoformat(timespec="seconds"), expected_end=end.isoformat(timespec="seconds"))
    (d / "meta.json").write_text(json.dumps(meta, indent=1))
    adb("shell", "input", "keyevent", "KEYCODE_SLEEP")  # screen off
    print(json.dumps(meta, indent=1))
    print(f"\nNOW: unplug the USB cable and leave the phone untouched (screen off, on the table).\n"
          f"Plug it back in only after {end:%H:%M} (about {total/60:.0f} min from now). Then run: e2_session.py collect --label {a.label}")

def collect(a):
    d = ROOT / a.label
    if not (d / "meta.json").exists(): sys.exit("no meta.json: run start first")
    (d / "session.logcat").write_text(adb("logcat", "-d", "-s", "BLK_PIPE:I"), encoding="utf-8")
    adb("pull", PIPE_FILE, str(d / "session.pipe.log"))
    (d / "batterystats.txt").write_text(adb("shell", "dumpsys", "batterystats"), encoding="utf-8")
    batt = adb("shell", "dumpsys battery"); (d / "battery_end.txt").write_text(batt)
    meta = json.loads((d / "meta.json").read_text())
    meta["battery_level_end"] = int(re.search(r"level: (\d+)", batt).group(1))
    meta["link_after"] = dict(zip(("loss_pct", "rtt_ms"), link_check()))
    (d / "meta.json").write_text(json.dumps(meta, indent=1))
    n = sum(1 for _ in open(d / "session.pipe.log", encoding="utf-8"))
    print(f"saved {n} log lines to {d}; battery {meta['battery_level_start']}% -> {meta['battery_level_end']}%; link after: {meta['link_after']}")

if __name__ == "__main__":
    p = argparse.ArgumentParser(); sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("start"); s.add_argument("--label", required=True); s.add_argument("--variant", default="A0")
    s.add_argument("--window", type=int, default=120); s.add_argument("--max-batch", type=int, default=20)
    s.add_argument("--repeats", type=int, default=3); s.add_argument("--gap", type=int, default=360)
    s.add_argument("--delay", type=int, default=150); s.add_argument("--unmetered", action="store_true")
    s.add_argument("--battery-not-low", action="store_true"); s.add_argument("--force", action="store_true"); s.set_defaults(f=start)
    c = sp.add_parser("collect"); c.add_argument("--label", required=True); c.set_defaults(f=collect)
    a = p.parse_args(); a.f(a)
