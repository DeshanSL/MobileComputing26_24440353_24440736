#!/usr/bin/env python3
"""Export bank SMS from YOUR OWN connected Android phone for building the real test set.

Privacy: this reads your SMS inbox through adb. Output goes to experiments/data/raw_private/
which is git-ignored. NEVER commit or share that folder. Run anonymise_sms.py next and only
use its output in the repository.

Usage:
  python export_sms_from_phone.py [--adb PATH] [--senders-file FILE] [--include-numeric]

By default only alphanumeric sender IDs (COMBANK, HNB, ...) are exported, never phone numbers,
so personal conversations are not touched. Enable USB debugging (or wireless debugging) first.

If `adb shell content query` is denied on your phone, export with an SMS backup app (XML) and
pass that file to anonymise_sms.py --xml instead.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

DEFAULT_ADB = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk", "platform-tools", "adb.exe")
ROW = re.compile(r"^Row: \d+ address=(.*?), date=(\d+), body=", re.S)


def find_adb(arg):
    for c in (arg, "adb", DEFAULT_ADB):
        if not c:
            continue
        try:
            subprocess.run([c, "version"], capture_output=True, check=True)
            return c
        except (OSError, subprocess.CalledProcessError):
            continue
    sys.exit("adb not found. Pass --adb <path to adb.exe> (usually <Android SDK>/platform-tools).")


def query(adb):
    cmd = [adb, "shell", "content", "query", "--uri", "content://sms/inbox",
           "--projection", "address:date:body"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0 or "Permission" in p.stderr:
        sys.exit(f"adb query failed: {p.stderr.strip() or p.stdout.strip()}\n"
                 "Try an SMS backup app (XML export) and use anonymise_sms.py --xml.")
    return p.stdout


def parse(out):
    # rows start with 'Row: N ' at line start; the body may contain newlines
    chunks = re.split(r"(?m)^(?=Row: \d+ )", out)
    for ch in chunks:
        m = ROW.match(ch)
        if not m:
            continue
        sender, ms = m.group(1), int(m.group(2))
        body = ch[m.end():].rstrip("\r\n")
        yield sender, ms, body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--adb")
    ap.add_argument("--include-numeric", action="store_true",
                    help="also export numeric senders (may include personal messages)")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data" / "raw_private" / "sms_raw.jsonl"))
    args = ap.parse_args()

    adb = find_adb(args.adb)
    rows = []
    tz = timezone(timedelta(hours=5, minutes=30))
    for sender, ms, body in parse(query(adb)):
        if not args.include_numeric and not re.search(r"[A-Za-z]", sender):
            continue
        rows.append({"sender": sender, "body": body,
                     "received_at": datetime.fromtimestamp(ms / 1000, tz).isoformat()})
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"exported {len(rows)} messages to {out}")
    print("This folder is git-ignored. Do not share it. Next: python anonymise_sms.py")


if __name__ == "__main__":
    main()
