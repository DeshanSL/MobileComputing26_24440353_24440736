#!/usr/bin/env python3
"""Validate dataset files and print a summary.

Usage: python validate_dataset.py [file.jsonl ...]   (default: every experiments/data/sms_*.jsonl)

Also reports how the CURRENT on-device filter (a Python port of
mobile_app/.../sms/SmsFilter.kt) behaves on the labels:
  leak rate  = must_block messages that the filter would forward   (privacy failure)
  loss rate  = should_reach_server messages the filter would drop  (data lost)
The port must be checked against the Kotlin implementation by a unit test (task E9) before
its numbers are quoted in the report.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

OTP_PATTERNS = [re.compile(p, re.I) for p in [
    r"\bOTP\b", r"one.?time.?(password|pin|code)", r"verification.?code", r"do not share",
    r"don.?t share", r"secret.?code", r"security.?code", r"login.?code", r"auth.?code",
    r"\b\d{4,8}\b.{0,30}valid for", r"expires? in \d+ min", r"pin.{0,10}change",
]]
BANK_SENDERS = {s.upper() for s in [
    "COMBANK", "COMB", "SAMPATH", "SAMPATHBK", "HNB", "HNBBANK", "BOC", "BOCSL", "PEOPLES", "PB",
    "SEYLAN", "SEYLANBK", "NTB", "NATIONS", "NSB", "NSBSL", "AMEX", "AMERICANEX", "DFCC", "DFCCBANK",
    "UNION", "UNIONBANK", "PABC", "PANASIA", "MCB", "MCBSL", "HSBC", "HSBCLK", "SC", "SCBANK", "STANCHART",
]}  # the test phone numbers in the Kotlin list are intentionally omitted


def filter_forwards(sender, body):
    if any(p.search(body) for p in OTP_PATTERNS):
        return False
    if sender.upper().strip() not in BANK_SENDERS:
        return False
    return len(body) >= 20 and any(c.isdigit() for c in body)


REQUIRED_TXN = {"bank", "account_last4", "transaction_type", "spending_type", "amount", "currency",
                "original_amount", "original_currency", "merchant", "category", "available_balance"}
SPENDING_TYPES = {"spending", "transfer", "credit_card_payment", "incoming"}
CATEGORIES = {"Groceries", "Dining", "Transport", "Utilities", "Healthcare", "Shopping", "Entertainment",
              "Education", "Travel", "Financial Services", "Transfers", "Credit Card Payment", "Incoming", "Other"}


def check_row(row, errors):
    rid = row.get("id", "?")
    for k in ("id", "source", "case_type", "sender", "body", "received_at", "labels"):
        if k not in row:
            errors.append(f"{rid}: missing {k}")
            return
    if row["source"] not in ("synthetic", "real_anonymised"):
        errors.append(f"{rid}: bad source {row['source']}")
    lab = row["labels"]
    for k in ("must_block", "should_reach_server", "transactions"):
        if k not in lab:
            errors.append(f"{rid}: labels missing {k}")
            return
    if lab["must_block"] and lab["should_reach_server"]:
        errors.append(f"{rid}: must_block and should_reach_server both true")
    if lab["should_reach_server"] and not lab["transactions"]:
        errors.append(f"{rid}: should_reach_server but no transactions")
    for t in lab["transactions"]:
        if REQUIRED_TXN - set(t):
            errors.append(f"{rid}: txn missing {sorted(REQUIRED_TXN - set(t))}")
        if t.get("spending_type") not in SPENDING_TYPES:
            errors.append(f"{rid}: bad spending_type {t.get('spending_type')}")
        if t.get("category") not in CATEGORIES and t.get("category") is not None:
            errors.append(f"{rid}: bad category {t.get('category')}")
        if not isinstance(t.get("amount"), (int, float)) or t["amount"] <= 0:
            errors.append(f"{rid}: bad amount")


def main():
    data_dir = Path(__file__).resolve().parent.parent / "data"
    files = [Path(a) for a in sys.argv[1:]] or sorted(data_dir.glob("sms_*.jsonl"))
    rows, errors = [], []
    for f in files:
        for ln, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as e:
                errors.append(f"{f.name}:{ln}: invalid JSON ({e})")
                continue
            check_row(row, errors)
            rows.append(row)

    ids = Counter(r.get("id") for r in rows)
    errors += [f"duplicate id {i}" for i, c in ids.items() if c > 1]

    print(f"files: {[f.name for f in files]}")
    print(f"rows: {len(rows)}  errors: {len(errors)}")
    for e in errors[:30]:
        print("  ERROR", e)
    if not rows:
        return 1

    print("\nby source:", dict(Counter(r["source"] for r in rows)))
    print("by case_type:")
    for k, v in sorted(Counter(r["case_type"] for r in rows).items()):
        print(f"  {k:28s} {v}")

    main_rows = [r for r in rows if not r.get("ambiguous")]
    print(f"\nambiguous (excluded from main metrics): {len(rows) - len(main_rows)}")
    txn = [r for r in main_rows if r["labels"]["transactions"]]
    print("transactions by spending_type:",
          dict(Counter(t["spending_type"] for r in txn for t in r["labels"]["transactions"])))

    # current filter vs labels
    must = [r for r in main_rows if r["labels"]["must_block"]]
    reach = [r for r in main_rows if r["labels"]["should_reach_server"]]
    leaks = [r for r in must if filter_forwards(r["sender"], r["body"])]
    lost = [r for r in reach if not filter_forwards(r["sender"], r["body"])]
    print(f"\nCurrent on-device filter (Python port):")
    print(f"  leak rate (must_block forwarded): {len(leaks)}/{len(must)}")
    print(f"  loss rate (real txn not forwarded): {len(lost)}/{len(reach)}")
    for k, v in sorted(Counter(r["case_type"] for r in lost).items()):
        print(f"    lost by case_type {k}: {v}")
    for r in leaks[:5]:
        print("   LEAK:", r["id"], r["sender"], r["body"][:80])
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
