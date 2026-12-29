# budgetlk — System Specification

## Problem

Sri Lankan banks provide no centralized API to aggregate transactions across multiple banks and credit cards. Users who hold accounts at ComBank, Sampath, HNB, BOC, Seylan, NTB, and others — or carry multiple credit cards — have no single place to track their full spending picture.

Every bank does send SMS alerts for transactions. This project intercepts those SMSes on the user's own Android device, extracts transaction data using an LLM, and builds a unified spending ledger.

---

## Solution Overview

```
Android device
  └─ Background SMS listener
       ├─ Filter: drop OTPs, marketing, unknowns
       └─ Forward bank SMS → HTTPS POST /sms

Server (Node.js / Python)
  └─ POST /sms
       └─ OpenRouter LLM call
            └─ Tool: store_transaction(...)
                 └─ Firestore (Firebase Admin SDK)

Android device (UI)
  └─ REST queries → spending dashboard, transaction list
```

---

## Repository Layout

```
MobileComputing26_ID1_ID2/      (rename once student IDs are known)
├── mobile_app/                 # Android app (Kotlin, Compose)
├── backend/                    # Node/TypeScript server
├── experiments/                # scripts, data, results per experiment
└── docs/
    ├── design/                 # this file, android-spec, server-spec, transaction-classification
    ├── experiment-plan.md      # experiments, statuses, decisions
    ├── mock-stack.md           # test stack and every experiment switch
    ├── setup-and-limitations.md
    └── report-draft.md
```

---

## Core Design Decisions

| Decision | Choice | Reason |
|---|---|---|
| Parsing engine | LLM via OpenRouter | Sri Lankan bank SMS formats vary wildly; regex/rule-based would need constant maintenance |
| Transport | Android → own server | Avoids third-party data sharing; user controls their data |
| OTP filtering | Done on device, before network | Sensitive data never leaves the device |
| Credit card payments | Stored, not counted as spending | The actual spend happened at the point of purchase; the payment is a liability settlement |
| Own-account transfers | Stored, not counted as spending | Money movement, not consumption |
| Categories | LLM-inferred | Eliminates a manual tagging burden |

---

## Functional Scope

### Android app
- Intercept incoming bank SMS in the background
- Apply safety filters before forwarding (OTP, sensitive keywords)
- Forward whitelisted SMS to user-configured server endpoint
- Show unified spending dashboard across all banks and cards
- Show filterable transaction history (by bank, card, category, date)

### Server
- Accept SMS payloads via REST
- Call OpenRouter LLM to extract structured transaction data
- Classify transaction type (spending, transfer, credit card payment, incoming credit)
- Persist transactions via LLM tool call
- Expose read API for the Android app

---

## Non-Goals (v1)

- Bank login / screen scraping
- iOS support
- Multi-user / cloud sync (single user, self-hosted)
- Budgeting rules or alerts
- Receipt scanning

---

## Course project layer (added)

The original spec above describes the app as first built. For the course it is evaluated as a distributed mobile system (resilience, batching and energy, security, pagination, offline sync). Each experiment adds switches that default to the original behaviour; see `../experiment-plan.md`, `../mock-stack.md` and the "Changes since this spec" notes at the end of `android-spec.md`, `server-spec.md` and `transaction-classification.md`. Non-goals above still hold; "Budgeting rules or alerts" is being reconsidered as the planned UI redesign with budgets (U1).

## Detailed Specs

- [Android App](android-spec.md)
- [Server](server-spec.md)
- [Transaction Classification](transaction-classification.md)
