#!/usr/bin/env python3
"""Anonymise exported SMS and produce a CSV for manual labelling.

Usage:
  python anonymise_sms.py [--in raw_private/sms_raw.jsonl | --xml backup.xml] [--seed 1] [--max 150]

What it does automatically:
  * account / card numbers  -> consistent fake 4-digit pseudonyms (same real number, same fake number)
  * long digit runs (>= 9)   -> masked (phone numbers, long references)
  * reference / txn ids      -> REF000000
  * balances (after Bal / Avl / Available) -> multiplied by one random factor for the whole run
What it does NOT do (you must review every row by hand):
  * names of people ("received from J PERERA"), addresses, free text. Rows that look like they
    contain a name are flagged in the review_flags column. Edit the CSV before committing.
Output: experiments/data/sms_real_to_label.csv (safe to commit AFTER your manual review).
"""
import argparse
import csv
import hashlib
import json
import random
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
ACC = re.compile(r"(?i)((?:\*{2,}|x{2,}|a/c\s*(?:no\.?)?\s*|acc(?:ount)?\s*(?:no\.?)?\s*|card\s*(?:no\.?)?\s*(?:ending\s*)?|ending\s*)\s*)(\d{4,16})")
LONG = re.compile(r"\b\d{9,}\b")
REF = re.compile(r"(?i)\b(ref(?:erence)?|txn|trx|transaction id|id)\s*(?:no\.?)?\s*[:#.\-]?\s*([A-Z0-9]{6,})")
BAL = re.compile(r"(?i)((?:avl\.?|avail\.?|available)?\s*bal(?:ance)?\.?\s*(?:is|:)?\s*(?:rs\.?|lkr)?\s*)([\d,]+(?:\.\d+)?)")
NAME_HINT = re.compile(r"\b(?:from|by|to|beneficiary|payee)\s+[A-Z][A-Za-z.]*\s+[A-Z][A-Za-z.]+")

LABEL_COLUMNS = ["must_block", "should_reach_server", "case_type", "bank", "account_last4",
                 "transaction_type", "spending_type", "amount", "currency", "original_amount",
                 "original_currency", "merchant", "category", "available_balance", "ambiguous", "notes"]


def pseudo(num, salt):
    h = hashlib.sha256((salt + num).encode()).hexdigest()
    digits = "".join(str(int(c, 16) % 10) for c in h)
    return digits[: len(num)] if len(num) <= 4 else digits[: len(num)]


def anonymise(body, salt, factor):
    def acc(m):
        return m.group(1) + pseudo(m.group(2), salt)
    body = ACC.sub(acc, body)
    body = LONG.sub(lambda m: "0" * len(m.group(0)), body)
    body = REF.sub(lambda m: f"{m.group(1)} REF000000", body)

    def bal(m):
        raw = m.group(2).replace(",", "")
        try:
            v = float(raw) * factor
        except ValueError:
            return m.group(0)
        return m.group(1) + (f"{v:,.2f}" if "," in m.group(2) or "." in m.group(2) else f"{v:.0f}")
    return BAL.sub(bal, body)


def read_jsonl(p):
    for line in Path(p).read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            yield d["sender"], d["body"], d["received_at"]


def read_xml(p):
    tz = timezone(timedelta(hours=5, minutes=30))
    for e in ET.parse(p).getroot().iter("sms"):
        ms = int(e.get("date", "0"))
        yield e.get("address", ""), e.get("body", ""), datetime.fromtimestamp(ms / 1000, tz).isoformat()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default=str(DATA / "raw_private" / "sms_raw.jsonl"))
    ap.add_argument("--xml")
    ap.add_argument("--out", default=str(DATA / "sms_real_to_label.csv"))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--max", type=int, default=150)
    ap.add_argument("--keep-numeric-senders", action="store_true")
    args = ap.parse_args()

    rnd = random.Random(args.seed)
    salt = f"salt-{rnd.random()}"
    factor = round(rnd.uniform(0.4, 2.5), 3)
    src = read_xml(args.xml) if args.xml else read_jsonl(args.inp)

    seen, rows = set(), []
    for sender, body, ts in src:
        if not args.keep_numeric_senders and not re.search(r"[A-Za-z]", sender):
            continue
        key = (sender, body)
        if key in seen or not body.strip():
            continue
        seen.add(key)
        clean = anonymise(body, salt, factor)
        flags = []
        if NAME_HINT.search(clean):
            flags.append("name?")
        if re.search(r"https?://|www\.", clean):
            flags.append("url")
        if any(re.search(r"[1-9]", m) for m in re.findall(r"\b\d{9,}\b", clean)):
            flags.append("long-digits")
        rows.append((sender, clean, ts[:16] + ":00" + ts[19:], ",".join(flags)))
    rnd.shuffle(rows)
    rows = rows[: args.max]

    out = Path(args.out)
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "source", "sender", "body", "received_at", "review_flags"] + LABEL_COLUMNS)
        for i, (s, b, ts, fl) in enumerate(rows, 1):
            w.writerow([f"real-{i:04d}", "real_anonymised", s, b, ts, fl] + [""] * len(LABEL_COLUMNS))
    print(f"wrote {len(rows)} rows to {out}")
    print("NEXT: review every row by hand (names, addresses, anything personal), then fill the label columns.")
    print("      Then run: python labelled_csv_to_jsonl.py")


if __name__ == "__main__":
    main()
