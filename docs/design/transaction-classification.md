# Transaction Classification Spec

This document defines how SMS messages are filtered on-device, how transactions are classified by the LLM, what counts as "spending", and what categories are available.

---

## Stage 1 — On-Device Safety Filter (Android)

Runs before any network call. A message is **dropped silently** if:

### Block List — OTP and sensitive patterns

| Pattern (regex, case-insensitive) | Rationale |
|---|---|
| `\bOTP\b` | One-time password |
| `one.?time.?(password\|pin\|code)` | Variations of OTP phrasing |
| `verification.?code` | Login/2FA codes |
| `do not share` | Bank warning text on OTPs |
| `don.?t share` | Variation |
| `secret.?code` | Variation |
| `security.?code` | Variation |
| `login.?code` | App login codes |
| `auth.?code` | Authentication codes |
| `\b\d{4,8}\b.{0,30}valid for` | "123456 valid for 10 mins" pattern |
| `expires? in \d+ min` | Short-lived code indicator |
| `pin.{0,10}change` | PIN change confirmations |

If any of these match, the SMS is discarded regardless of sender.

### Sender whitelist

Only SMS from known Sri Lankan bank sender IDs proceed. See `android-spec.md` for the full list.

### Minimum content check

Message body under 20 characters or containing no digits is discarded.

---

## Stage 2 — LLM Transaction Classification

The LLM receives messages that passed Stage 1 and determines:

### Is this a transaction at all?

Not every bank SMS is a transaction. The LLM should call `store_transaction` **only** for messages that describe money movement. Messages that should be ignored:

- Balance enquiry responses ("Your balance is Rs.X")
- Login OTPs that somehow slipped Stage 1
- Marketing / promotional messages
- Cheque book request confirmations
- Interest credit notifications that are not a real credit (some banks send these as "interest accrued")
- Statement ready notifications

### Transaction type

| `transaction_type` | Meaning |
|---|---|
| `debit` | Money left the account |
| `credit` | Money entered the account |

### Spending type

| `spending_type` | Is it spending? | Description |
|---|---|---|
| `spending` | **Yes** | A debit for goods/services at a merchant |
| `transfer` | **No** | Money moved between the user's own accounts (same person, different accounts) |
| `credit_card_payment` | **No** | Settling a credit card bill from a bank account |
| `incoming` | **No** | Salary, remittance, inter-person transfer received |

#### Why credit card payments are not spending

When a credit card is swiped at a merchant, that debit is already recorded as `spending` against the card account. When the cardholder later pays the credit card bill from their savings account, that payment is a liability settlement — the money was already "spent" at purchase time. Counting it again would double-count every credit card transaction.

#### Why own-account transfers are not spending

A transfer from savings to a current account (or to another bank account owned by the same person) is reallocation, not consumption.

Both types are **stored** so the user can see the full picture, but they are **excluded** from all spending totals, charts, and summaries.

---

## Classifying Transfers vs. Credit Card Payments

The LLM should look for these signals:

| Signal in SMS | Classification |
|---|---|
| "credit card payment", "card payment", "card settlement" | `credit_card_payment` |
| Payee is a credit card number or "Visa", "Mastercard" in the payee field | `credit_card_payment` |
| "own transfer", "self transfer", "inter-account", "own account" | `transfer` |
| Same bank, two account numbers in the SMS (from/to) | `transfer` |
| "salary", "payroll", "pay credited" | `incoming` |
| "received from", "credited by", "inward remittance" | `incoming` |
| Any merchant name present + debit | `spending` |

When ambiguous, prefer `spending` over `transfer` — a false positive spending record is less harmful than a missed expense.

---

## Spending Categories

The LLM should pick the single best-fit category. If none fit, use `Other`.

| Category | Examples |
|---|---|
| Groceries | Supermarket, Keells, Cargills, Laugfs, Arpico |
| Dining | Restaurants, cafes, fast food, bakeries |
| Transport | Fuel, parking, Uber/PickMe, bus, train |
| Utilities | Electricity (CEB/LECO), water (NWS&DB), internet (SLT/Dialog/Mobitel), phone bill |
| Healthcare | Pharmacy, hospital, clinic, lab |
| Shopping | Clothing, electronics, general retail |
| Entertainment | Streaming, cinema, events, games |
| Education | School fees, tuition, books, courses |
| Travel | Hotels, airline tickets, holiday packages |
| Financial Services | Bank charges, ATM fees, insurance premiums |
| Transfers | Internal — only used if `spending_type` is `transfer` |
| Credit Card Payment | Only used if `spending_type` is `credit_card_payment` |
| Incoming | Only used if `spending_type` is `incoming` |
| Other | Anything that does not fit above |

---

## Sri Lankan Bank SMS Examples (for LLM context / test cases)

These examples help validate the LLM prompt and can be used as unit test fixtures.

```
# Commercial Bank — debit at merchant
Sender: COMBANK
Body: Your A/C **1234 debited Rs.4,500.00 on 29-Apr-26 at KEELLS SUPER. Avl Bal: Rs.45,231.50
→ spending_type: spending, amount: 4500, merchant: Keells Super, category: Groceries

# Sampath Bank — credit card payment
Sender: SAMPATH
Body: Rs.15,000.00 has been debited from A/C 5678 as credit card payment on 29/04/2026. Balance: Rs.28,400.00
→ spending_type: credit_card_payment, amount: 15000

# HNB — own account transfer
Sender: HNB
Body: Rs.50,000.00 transferred from A/C **9012 to A/C **3456 on 29-Apr-26. Avail Bal: Rs.12,543.00
→ spending_type: transfer, amount: 50000

# Seylan — salary credit
Sender: SEYLAN
Body: Your A/C **7890 credited with Rs.125,000.00 on 29Apr26. Description: SALARY-APR2026. Bal: Rs.138,240.00
→ spending_type: incoming, amount: 125000, category: Incoming

# NTB — fuel debit
Sender: NTB
Body: LKR 6,840.00 debited from Card **2233 at CEYPETCO FUEL STATION on 29-04-2026 10:42. Avail: LKR 34,210.00
→ spending_type: spending, amount: 6840, merchant: Ceypetco Fuel Station, category: Transport

# BOC — OTP (should be blocked at Stage 1, never reaches server)
Sender: BOC
Body: Your BOC OTP is 482913. Valid for 5 minutes. Do not share with anyone.
→ BLOCKED at Stage 1, never forwarded

# Dialog Axiata — marketing (not a bank, blocked by sender whitelist)
Sender: DIALOG
Body: Get 10GB data for Rs.299! Dial *678#
→ BLOCKED at Stage 1 (not in bank sender whitelist)
```

---

## Edge Cases

| Scenario | Handling |
|---|---|
| SMS mentions two transactions (rare) | LLM should call `store_transaction` twice |
| Amount in USD/EUR (foreign transaction on card) | Store with the foreign currency; amount in that currency |
| Reversal / refund SMS | Store as `credit` with `spending_type: incoming`; note "refund" in merchant field |
| Failed transaction SMS ("transaction declined") | LLM should not call tool — no money moved |
| Partial SMS (cut off mid-message) | LLM should attempt extraction; if amount is missing, do not call tool |


---

## Changes since this spec (course experiments)

- **Stage 1 filter:** the `do not share` / `don't share` rows no longer block a message on their own. Advisory sentences ("Do not share OTP/PIN with anyone") are stripped first, then the OTP patterns run on the rest; a message left with only the advisory is blocked unless it contains debited, credited, withdrawn, transferred or payment received. PIN or password followed by digits is blocked outright. SANASA and AMANA were added to the whitelist. Measured on the synthetic set: transaction loss 12 of 127 to 0, OTP leaks 0 of 10 and 0 of 12 adversarial texts in both versions (`experiments/results/e5/README.md`; the rule was tuned on the synthetic data and needs a re-check on real SMS).
- **Stage 2 output:** the server no longer trusts the model's fields. Category must be one of the allowed values (else "Other"), `received_at`, sender and raw SMS come from the request, and the amount must appear in the SMS text.
