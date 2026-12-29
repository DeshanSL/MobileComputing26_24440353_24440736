# Android App Specification

## Purpose

The Android app has two responsibilities:

1. **Collection** — listen for incoming SMS, filter unsafe or irrelevant messages, forward bank SMSes to the server.
2. **Display** — present a unified spending view sourced from the server.

---

## Permissions Required

| Permission | Why |
|---|---|
| `RECEIVE_SMS` | Triggered immediately when an SMS arrives |
| `READ_SMS` | Read historical messages on first install (backfill) |
| `INTERNET` | Forward SMS to server; fetch transaction data |
| `FOREGROUND_SERVICE` | Keep SMS listener alive |
| `POST_NOTIFICATIONS` | Notify user of forwarding errors |
| `RECEIVE_BOOT_COMPLETED` | Re-start listener after device reboot |

The app must handle Android 13+ runtime permission prompts gracefully, guiding the user through each grant with a plain-language rationale screen before the system dialog appears.

---

## SMS Collection — Architecture

```
SMS arrives
    │
    ▼
BroadcastReceiver (android.provider.Telephony.SMS_RECEIVED)
    │
    ▼
SmsFilterService
    ├─ Is sender in bank sender ID whitelist?  → No  → Discard silently
    ├─ Does body contain OTP/sensitive keyword? → Yes → Discard silently
    └─ Pass
         │
         ▼
    SmsForwarderWorker (WorkManager, requires network)
         │
         ▼
    POST /sms  (HTTPS, server URL from settings)
         ├─ Success (2xx) → log locally, done
         └─ Failure       → retry with exponential backoff (max 3 attempts)
                            if all fail → store in local queue, retry when online
```

---

## SMS Safety Filter

All filtering happens **on-device, before any network call**.

### Rule 1 — Sender ID whitelist

Only process SMS from known Sri Lankan bank sender IDs. The list is bundled with the app and can be updated via server config.

Known sender IDs (partial list, case-insensitive):

```
COMBANK, COMB, SAMPATH, SAMPATHBK
HNB, HNBBANK
BOC, BOCSL
PEOPLES, PB
SEYLAN, SEYLANBK
NTB, NATIONS
NSB, NSBSL
AMEX, AMERICANEX
DFCC, DFCCBANK
UNION, UNIONBANK
PABC, PANASIA
MCB, MCBSL
HSBC, HSBCLK
SC, SCBANK, STANCHART
```

Any SMS from a sender not on this list is silently ignored.

### Rule 2 — OTP / sensitive keyword block

If the message body contains any of the following patterns (case-insensitive), the SMS is **discarded and never forwarded**:

```
OTP
one.?time.?password
one.?time.?pin
verification.?code
do not share
don.?t share
secret code
security code
login code
auth.?code
\b\d{4,8}\b.*valid for        # "123456 valid for 5 minutes"
expires in \d+ min
```

This block runs **before** the sender whitelist check — any message matching these patterns is dropped regardless of sender.

### Rule 3 — Minimum content check

If the message body is under 20 characters or contains no digits, discard. Real transaction SMSes always include an amount.

---

## SMS Payload Sent to Server

```json
{
  "sender": "COMBANK",
  "body": "Your A/C **1234 debited Rs.4,500.00 on 29-Apr-26 at KEELLS SUPER. Avl Bal: Rs.45,231.50",
  "received_at": "2026-04-29T10:15:00+05:30",
  "device_id": "sha256-of-android-id"
}
```

- `device_id` is a one-way hash of `Settings.Secure.ANDROID_ID` — never the raw ID.
- All payloads are sent over HTTPS only. If the server URL is HTTP, the app refuses to forward and shows a warning.

---

## Local Queue

When the server is unreachable, unforwarded SMS records are persisted in a local Room database table `sms_queue`. WorkManager retries when connectivity is restored. Records older than 7 days that still fail are dropped and logged.

---

## Settings Screen

| Setting | Type | Default |
|---|---|---|
| Server base URL | Text | `http://localhost:3000` |
| Forward on Wi-Fi only | Toggle | Off |
| Show forwarding notifications | Toggle | On |
| Clear local queue | Button | — |
| Test connection | Button | — |

---

## UI — Screens

### 1. Dashboard

- Total spending this month (LKR)
- Spending by category (donut chart)
- Spending by bank / card (bar chart)
- Quick filters: This Week / This Month / Last Month / Custom

### 2. Transaction List

Sortable, filterable list of all transactions.

Filter options:
- Date range
- Bank / card
- Transaction type: Spending | Transfer | Credit Card Payment | Incoming
- Category (multi-select)
- Search by merchant name

Each row shows: date, merchant/description, bank, amount, category badge.

Transfers and credit card payments appear in the list but are visually distinguished (muted style, labelled) and are **excluded from all spending totals and charts**.

### 3. Transaction Detail

- Full SMS body (read-only)
- Extracted fields: bank, account/card, amount, merchant, category, type
- Manual category override (picker)
- Delete button (removes from local DB; does not affect server)

### 4. Onboarding

Step-by-step flow on first launch:
1. Explain what the app does and what data it reads
2. Request SMS permissions with plain-language rationale
3. Configure server URL
4. Test connection
5. Optional: scan existing SMS inbox for historical transactions

---

## Error States

| Condition | User-facing message |
|---|---|
| SMS permission denied | Banner: "SMS access needed to track transactions. Tap to grant." |
| Server unreachable | Silent retry queue; notification after 3 consecutive failures |
| Server returned error | Log body; show generic "sync error" in settings screen |
| No transactions yet | Empty state illustration with instructions |

---

## Technology Stack

| Concern | Choice |
|---|---|
| Language | Kotlin |
| Min SDK | 26 (Android 8.0) |
| Background work | WorkManager |
| Local DB | Room (SQLite) |
| Networking | Retrofit + OkHttp |
| Charts | MPAndroidChart or Compose Canvas |
| UI | Jetpack Compose |
| DI | Hilt |


---

## Changes since this spec (course experiments)

- **SMS filter (E5):** advisory sentences such as "do not share your OTP/PIN with anyone" are removed before the OTP patterns are applied, so genuine alerts that end with such a warning are no longer blocked (loss 12 of 127 to 0); a message that only carries a warning is still blocked unless it describes a debit or credit. Strong secret patterns (PIN or password followed by digits) block regardless. SANASA and AMANA were added to the sender whitelist. The OTP block still runs before the whitelist. Details: `experiments/results/e5/README.md`. (Installed on the phone only after the E2 sessions.)
- **Transport (E5):** the main build denies cleartext HTTP (`network_security_config.xml`); `debug` and `profile` builds allow it for the laptop test server and use a static test token (`EXP_STATIC_TOKEN`).
- **Batching (E2):** variant A1 stores each SMS in Room table `batch_outbox` and sends one `POST /sms/batch` per window (or when `max_batch` messages wait). Release builds always use A0 (one job and one POST per SMS, as described above). Variants and the trace player are experiment-only.
- **Offline cache (E7, in the code, not yet run on a phone):** Room tables `txn_cache`, `pending_ops` and `sync_state` (database version 4); list, dashboard and widget read from the cache and sync with `GET /transactions/changes`; category edits and deletes apply locally and are queued. **Delete removes the transaction on the server as well** (the Transaction Detail text above, "does not affect server", is outdated; with the cache it is applied locally first and queued). If the server has no change feed the app uses the network-only path.
- **Instrumentation (experiment builds only):** `BLK_PIPE` log lines (also written to `blk_pipe.log` on the phone), `DebugSmsInjector` (SMS injection, config, trace start, E7 probes). The app id of experiment builds is `com.budgetlk.app.exp`.
- **Cancelled:** the planned UI redesign with budgets (U1) will not be built; the Settings screen defaults are unchanged.
