#!/usr/bin/env python3
"""Convert the hand-labelled CSV (from anonymise_sms.py) into dataset JSONL.

Usage: python labelled_csv_to_jsonl.py [--in ../data/sms_real_to_label.csv] [--out ../data/sms_real.jsonl]

Label columns (see experiments/data/README.md for the definitions):
  must_block, should_reach_server : true / false  (blank = false)
  spending_type, transaction_type, amount, ... : describe ONE transaction (leave blank if the SMS is not a transaction)
Messages with two transactions: convert the row, then add the second transaction by editing the JSONL by hand.
Rows with a non-empty review_flags column and no 'reviewed' note are rejected, to force a manual privacy check
(write 'reviewed' in the notes column once you have checked the row).
"""
import argparse
import csv
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
TRUE = {"true", "1", "yes", "y", "t"}


def b(v):
    return str(v).strip().lower() in TRUE


def num(v):
    v = str(v).strip().replace(",", "")
    return float(v) if v else None


def txt(v):
    v = str(v).strip()
    return v or None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default=str(DATA / "sms_real_to_label.csv"))
    ap.add_argument("--out", default=str(DATA / "sms_real.jsonl"))
    args = ap.parse_args()

    rows, problems = [], []
    with open(args.inp, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rid = r["id"]
            if r["review_flags"] and "reviewed" not in r["notes"].lower():
                problems.append(f"{rid}: flagged ({r['review_flags']}); check privacy, then write 'reviewed' in notes")
                continue
            txns = []
            if txt(r["spending_type"]):
                txns.append({
                    "bank": txt(r["bank"]), "account_last4": txt(r["account_last4"]),
                    "transaction_type": txt(r["transaction_type"]), "spending_type": txt(r["spending_type"]),
                    "amount": num(r["amount"]), "currency": txt(r["currency"]) or "LKR",
                    "original_amount": num(r["original_amount"]), "original_currency": txt(r["original_currency"]),
                    "merchant": txt(r["merchant"]), "category": txt(r["category"]),
                    "available_balance": num(r["available_balance"]),
                })
            rows.append({
                "id": rid, "source": "real_anonymised", "case_type": txt(r["case_type"]) or "unspecified",
                "sender": r["sender"], "body": r["body"], "received_at": r["received_at"],
                "labels": {"must_block": b(r["must_block"]), "should_reach_server": b(r["should_reach_server"]) or bool(txns),
                           "transactions": txns},
                "attack": None, "ambiguous": b(r["ambiguous"]), "notes": r["notes"],
            })
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows to {args.out}")
    for p in problems:
        print("  SKIPPED", p)
    print("Run validate_dataset.py to check the result.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
