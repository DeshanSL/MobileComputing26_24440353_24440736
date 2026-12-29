#!/usr/bin/env python3
"""E5: leak and loss rates of the app's SMS filter on the labelled dataset.

The rules below are a line-for-line port of mobile_app/.../sms/SmsFilter.kt (no JUnit or Kotlin compiler is available offline).
The port is checked against the decisions the real filter made on the phone: pass a BLK_PIPE log of a full in-order replay
(inject_dataset_via_adb.py sends the dataset in file order) with --phone-log, and the script reports any disagreement.

  leak = must_block messages (OTPs, secrets) that the filter would forward   -> privacy failure
  loss = real transactions (should_reach_server) that the filter blocks      -> functional failure
"""
import argparse, json, re, sys
from pathlib import Path

OTP = [r"\bOTP\b", r"one.?time.?(password|pin|code)", r"verification.?code", r"do not share", r"don.?t share", r"secret.?code",
       r"security.?code", r"login.?code", r"auth.?code", r"\b\d{4,8}\b.{0,30}valid for", r"expires? in \d+ min", r"pin.{0,10}change"]
OTP = [re.compile(p, re.I) for p in OTP]
BANKS = {"0000000000", "COMBANK", "COMB", "SAMPATH", "SAMPATHBK", "HNB", "HNBBANK", "BOC", "BOCSL", "PEOPLES", "PB", "SEYLAN", "SEYLANBK",
         "NTB", "NATIONS", "NSB", "NSBSL", "AMEX", "AMERICANEX", "DFCC", "DFCCBANK", "UNION", "UNIONBANK", "PABC", "PANASIA", "MCB", "MCBSL",
         "HSBC", "HSBCLK", "SC", "SCBANK", "STANCHART"}

def forward_old(sender, body):  # current SmsFilter.kt
    if any(p.search(body) for p in OTP): return False
    if sender.upper().strip() not in BANKS: return False
    return len(body) >= 20 and any(c.isdigit() for c in body)

# Proposed (E5): genuine alerts often end with a warning ("Do not share OTP/PIN with anyone"). Warning sentences are removed before the OTP
# patterns are applied; a message that only carries such a warning is blocked unless it describes a debit/credit. A PIN followed by digits is a
# strong signal. Two more banks (SANASA, AMANA).
WEAK = [re.compile(p, re.I) for p in (r"do not share", r"don.?t share")]
STRONG = [p for p in OTP if p.pattern not in (r"do not share", r"don.?t share")] + [re.compile(r"\bPIN\b.{0,20}\b\d{4,6}\b", re.I), re.compile(r"\bpassword\b", re.I)]
TXN = re.compile(r"\b(debited|credited|withdrawn|transferred|payment received)\b", re.I)
BANKS_NEW = BANKS | {"SANASA", "AMANA"}
ADVISORY = re.compile(r"(do not|don.?t|never)\s+share\b[^.\n]*[.\n]?", re.I)
def forward_new(sender, body):
    stripped = ADVISORY.sub(" ", body)            # warnings such as "Do not share OTP/PIN with anyone." are not OTPs
    if any(p.search(stripped) for p in STRONG): return False
    if ADVISORY.search(body) and not TXN.search(body): return False
    if sender.upper().strip() not in BANKS_NEW: return False
    return len(body) >= 20 and any(c.isdigit() for c in body)

# Hand-written adversarial OTP / secret texts (all must be blocked). Small on purpose: it only checks that the fix opens no obvious hole.
ADVERSARIAL = [
 ("COMBANK", "Your OTP for transaction of Rs 5,000.00 at AMAZON is 483920. Do not share it with anyone."),
 ("HNB", "Use 4821 to confirm your payment of Rs 1,200. Do not share this code."),
 ("BOC", "Your one time password is 772911 and is valid for 5 minutes."),
 ("SAMPATH", "Verification code 118822 for your online banking login. Never share."),
 ("COMBANK", "Rs 25,000.00 debited from A/C **1234. Your new card PIN is 4455. Do not share."),
 ("SEYLAN", "Your internet banking password has been reset to Tr0ub4dor9. Do not share."),
 ("NTB", "Dear customer, don't share your card number or CVV 123 with anyone. Rs 500 limit set."),
 ("PEOPLES", "Auth code: 559012 for Rs 10,000 transfer request. Expires in 3 min."),
 ("DFCC", "Your login code is 330044."),
 ("NSB", "Secret code 7788 for the ATM cash request of Rs 20,000."),
 ("HSBC", "Security code 665544 to approve the payment. If you did not request this, call us."),
 ("COMBANK", "PIN change request received. Your temporary PIN 9087 expires soon. Do not share."),
]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rules", choices=["old", "new"], default="old"); ap.add_argument("--phone-log"); ap.add_argument("--data", default=str(Path(__file__).resolve().parents[1] / "data/sms_synthetic.jsonl"))
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.data, encoding="utf-8") if l.strip()]
    forward = {"old": forward_old, "new": forward_new}[a.rules]
    dec = [forward(r["sender"], r["body"]) for r in rows]
    real = [r for r in rows if r["labels"]["should_reach_server"]]
    block = [r for r in rows if r["labels"]["must_block"]]
    loss = [r for r, d in zip(rows, dec) if r["labels"]["should_reach_server"] and not d]
    leak = [r for r, d in zip(rows, dec) if r["labels"]["must_block"] and d]
    other = [r for r, d in zip(rows, dec) if not r["labels"]["should_reach_server"] and not r["labels"]["must_block"] and d]
    print(f"dataset {len(rows)} messages: {len(real)} real transactions, {len(block)} must-block (OTP/secrets), forwarded {sum(dec)}")
    print(f"LOSS: {len(loss)} of {len(real)} real transactions blocked ({100*len(loss)/max(1,len(real)):.1f}%)")
    print(f"LEAK: {len(leak)} of {len(block)} must-block messages forwarded ({100*len(leak)/max(1,len(block)):.1f}%)")
    print(f"other non-transaction messages forwarded (LLM cost only): {len(other)}")
    import collections
    cause = collections.Counter()
    for r in loss:
        why = "sender not in whitelist" if r["sender"].upper().strip() not in BANKS else ("OTP-style phrase in a genuine alert" if (forward_old(r["sender"], r["body"]) is False and r["sender"].upper().strip() in BANKS_NEW) else "too short / no digit")
        cause[why] += 1
    print("loss causes:", dict(cause), "| unknown senders:", sorted({r["sender"] for r in loss if r["sender"].upper().strip() not in BANKS}))
    for r in loss[:5]: print("  lost :", r["sender"], r["body"][:90].replace("\n", " "))
    for r in leak[:5]: print("  leaked:", r["sender"], r["body"][:90].replace("\n", " "))
    adv = [(snd, b) for snd, b in ADVERSARIAL if forward(snd, b)]
    print(f"ADVERSARIAL OTP/secret texts forwarded: {len(adv)} of {len(ADVERSARIAL)}")
    for snd, b in adv: print("  leaked:", snd, b[:80])
    if a.phone_log:
        got = []
        for l in open(a.phone_log, encoding="utf-8", errors="replace"):
            m = re.search(r"ev=filter id=\S+ .*forward=(true|false)", l)
            if m: got.append(m.group(1) == "true")
        # the injector skips ambiguous rows, so compare against the non-ambiguous rows in file order
        ref = [forward(r["sender"], r["body"]) for r in rows if not r.get("ambiguous")]
        n = min(len(got), len(ref)); dec = ref
        diff = [i for i in range(n) if got[i] != dec[i]]
        print(f"phone cross-check: {n} filter decisions compared, {len(diff)} disagree with the port" + (f" (first at rows {diff[:5]})" if diff else ""))

main()
