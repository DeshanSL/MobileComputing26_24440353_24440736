# Server Specification

## Purpose

The server is the processing and storage backbone. It receives raw bank SMS from the Android app, feeds it to an LLM to extract structured transaction data, and persists the result via an LLM tool call. It also serves read APIs used by the Android UI.

---

## Technology Choices

| Concern | Choice |
|---|---|
| Runtime | Node.js (TypeScript) or Python — pick one at implementation time |
| LLM gateway | OpenRouter (model-agnostic; swap model without code changes) |
| Database | Firestore (Firebase Admin SDK, service account private key) |
| Auth | Single shared bearer token configured in `.env` (no user accounts in v1) |

---

## API Endpoints

### POST `/sms`

Receive a raw SMS from the Android app and trigger LLM parsing.

**Request headers:**
```
Authorization: Bearer <token>
Content-Type: application/json
```

**Request body:**
```json
{
  "sender": "COMBANK",
  "body": "Your A/C **1234 debited Rs.4,500.00 on 29-Apr-26 at KEELLS SUPER. Avl Bal: Rs.45,231.50",
  "received_at": "2026-04-29T10:15:00+05:30",
  "device_id": "abc123"
}
```

**Happy path:**
1. Validate shape (400 if malformed).
2. Idempotency check: SHA-256 of `(sender + body + received_at)` is used as the Firestore document ID. If the document already exists, return `200 {"status":"duplicate"}`.
3. Call LLM (see LLM Integration below).
4. LLM calls `store_transaction` tool — server writes the Firestore document.
5. Return `201 {"status":"stored","transaction_id":"..."}`.

**Error responses:**

| Status | Meaning |
|---|---|
| 400 | Missing required fields |
| 401 | Missing or invalid bearer token |
| 422 | LLM could not extract a transaction (SMS was not a transaction) |
| 500 | Unexpected server error |

---

### GET `/transactions`

Return paginated transaction list.

Firestore does not support offset pagination — this endpoint uses cursor-based pagination.

**Query params:**

| Param | Type | Default |
|---|---|---|
| `from` | ISO date | 30 days ago |
| `to` | ISO date | today |
| `bank` | string | all |
| `type` | enum | all |
| `category` | string | all |
| `limit` | int | 50 |
| `cursor` | string | (start from beginning) |

`cursor` is the opaque document ID of the last item from the previous page. Pass it to fetch the next page.

**Response:**
```json
{
  "data": [
    {
      "id": "sms-hash-used-as-doc-id",
      "bank": "Commercial Bank",
      "account_last4": "1234",
      "transaction_type": "debit",
      "spending_type": "spending",
      "amount": 4500.00,
      "currency": "LKR",
      "merchant": "Keells Super",
      "category": "Groceries",
      "received_at": "2026-04-29T10:15:00+05:30",
      "raw_sms": "Your A/C **1234 debited..."
    }
  ],
  "next_cursor": "abc123...",
  "has_more": true
}
```

---

### GET `/transactions/summary`

Aggregated totals for the dashboard.

**Query params:** `from`, `to`

**Response:**
```json
{
  "period": { "from": "2026-04-01", "to": "2026-04-29" },
  "total_spending": 128450.00,
  "by_category": [
    { "category": "Groceries", "amount": 34200.00 },
    { "category": "Transport", "amount": 12800.00 }
  ],
  "by_bank": [
    { "bank": "Commercial Bank", "amount": 76000.00 },
    { "bank": "HNB", "amount": 52450.00 }
  ]
}
```

Note: `total_spending` and all summary figures **exclude** transactions where `spending_type` is `transfer` or `credit_card_payment`.

Firestore has no server-side GROUP BY. The server fetches all transactions in the date range and aggregates in-memory. For typical single-user data volumes (thousands of records) this is acceptable.

---

### PATCH `/transactions/:id`

Update the category of a transaction (manual override from the app).

**Request body:**
```json
{ "category": "Dining" }
```

---

### DELETE `/transactions/:id`

Hard delete a transaction record.

---

## LLM Integration

### Flow

```
POST /sms received
    │
    ▼
Build LLM prompt (system + user)
    │
    ▼
Call OpenRouter  (model: configurable, default: google/gemini-flash-1.5)
    │
    ▼
LLM decides:
    ├─ Not a transaction → return null → respond 422
    └─ Transaction found → call tool store_transaction(...)
                                │
                                ▼
                    Server writes Firestore document
                    (collection: transactions, doc ID: sms_hash)
```

### System Prompt

```
You are a financial SMS parser for Sri Lankan bank messages.

Your job:
1. Read the SMS body.
2. Determine if it describes a financial transaction (debit, credit, transfer, or credit card payment).
3. If yes, extract the fields and call the store_transaction tool.
4. If no (marketing, service message, balance enquiry, etc.), do nothing.

Sri Lankan currency is LKR (Sri Lankan Rupee). Amounts may be formatted as:
  Rs.4,500.00  |  LKR 4500  |  4,500/=  |  Rs 4500.00

Banks use terms like:
  "debited" / "credited" / "withdrawn" / "payment received" / "transferred"

For own-account transfers: spending_type = "transfer"
For credit card bill payments (settling the card balance): spending_type = "credit_card_payment"
For a debit/purchase at a merchant: spending_type = "spending"
For money received into the account: spending_type = "incoming"

Always prefer the exact merchant name from the SMS over a generic description.
```

### User Message

```
Sender: {{sender}}
SMS: {{body}}
Received at: {{received_at}}
```

### Tool Definition — `store_transaction`

```json
{
  "name": "store_transaction",
  "description": "Persist a parsed bank transaction. Call this once per transaction found in the SMS.",
  "input_schema": {
    "type": "object",
    "required": ["bank", "transaction_type", "spending_type", "amount", "currency", "received_at"],
    "properties": {
      "bank": {
        "type": "string",
        "description": "Human-readable bank name, e.g. 'Commercial Bank', 'Sampath Bank'"
      },
      "account_last4": {
        "type": "string",
        "description": "Last 4 digits of account or card number if present in SMS, else null"
      },
      "transaction_type": {
        "type": "string",
        "enum": ["debit", "credit"],
        "description": "Whether money left (debit) or entered (credit) the account"
      },
      "spending_type": {
        "type": "string",
        "enum": ["spending", "transfer", "credit_card_payment", "incoming"],
        "description": "Semantic classification of the transaction"
      },
      "amount": {
        "type": "number",
        "description": "Transaction amount as a positive number"
      },
      "currency": {
        "type": "string",
        "description": "ISO currency code, almost always LKR"
      },
      "merchant": {
        "type": "string",
        "description": "Merchant or counterparty name extracted from SMS, or null if absent"
      },
      "category": {
        "type": "string",
        "description": "Spending category — see classification spec for allowed values"
      },
      "available_balance": {
        "type": "number",
        "description": "Available balance reported in the SMS, or null"
      },
      "received_at": {
        "type": "string",
        "description": "ISO 8601 timestamp of when the SMS was received"
      },
      "raw_sms": {
        "type": "string",
        "description": "The original SMS body, verbatim"
      },
      "sender": {
        "type": "string",
        "description": "SMS sender ID as received on the device"
      }
    }
  }
}
```

---

## Firestore Data Model

### Collection: `transactions`

**Document ID:** SHA-256 hex of `sender + body + received_at` — serves as the idempotency key. Writing the same SMS twice produces the same ID, and Firestore set-with-merge is naturally idempotent.

**Document fields:**

```
transactions/{sms_hash}
  bank                string    "Commercial Bank"
  account_last4       string?   "1234"
  transaction_type    string    "debit" | "credit"
  spending_type       string    "spending" | "transfer" | "credit_card_payment" | "incoming"
  amount              number    4500.00
  currency            string    "LKR"
  merchant            string?   "Keells Super"
  category            string?   "Groceries"
  category_overridden boolean   false  — true if user manually changed category
  available_balance   number?   45231.50
  received_at         timestamp Firestore Timestamp (converted from ISO 8601)
  raw_sms             string    original SMS body
  sender              string    "COMBANK"
  created_at          timestamp server write time
```

### Required Composite Indexes

Firestore requires explicit composite indexes for multi-field queries. Create these in `firestore.indexes.json`:

```json
{
  "indexes": [
    {
      "collectionGroup": "transactions",
      "queryScope": "COLLECTION",
      "fields": [
        { "fieldPath": "received_at", "order": "DESCENDING" },
        { "fieldPath": "spending_type", "order": "ASCENDING" }
      ]
    },
    {
      "collectionGroup": "transactions",
      "queryScope": "COLLECTION",
      "fields": [
        { "fieldPath": "received_at", "order": "DESCENDING" },
        { "fieldPath": "bank", "order": "ASCENDING" }
      ]
    },
    {
      "collectionGroup": "transactions",
      "queryScope": "COLLECTION",
      "fields": [
        { "fieldPath": "received_at", "order": "DESCENDING" },
        { "fieldPath": "category", "order": "ASCENDING" }
      ]
    }
  ]
}
```

---

## Configuration (`.env`)

```
PORT=3000
API_TOKEN=change-me-before-use

OPENROUTER_API_KEY=sk-or-...
OPENROUTER_MODEL=google/gemini-flash-1.5
OPENROUTER_SITE_URL=https://budgetlk.local
OPENROUTER_SITE_NAME=budgetlk

# Path to the Firebase service account private key JSON downloaded from
# Firebase Console → Project Settings → Service Accounts → Generate new private key
GOOGLE_APPLICATION_CREDENTIALS=./config/firebase-service-account.json

FIREBASE_PROJECT_ID=your-firebase-project-id
```

The Firebase Admin SDK automatically picks up `GOOGLE_APPLICATION_CREDENTIALS` as the standard credential path. Never commit the service account JSON file — add it to `.gitignore`.

```
# .gitignore additions
config/firebase-service-account.json
*.json.key
```

---

## Security Notes

- API token must be set before first run; server refuses to start with the default value.
- Server should be run behind a reverse proxy (nginx/Caddy) with TLS — never exposed plain HTTP to the internet.
- The Firebase service account key grants full Firestore access. Treat it like a password: never commit it, never log it, store it outside the repo root.
- `raw_sms` is stored in Firestore. Enable Firestore Security Rules to deny all client-side access — all reads and writes must go through the server using the Admin SDK, which bypasses rules entirely.
- No logging of SMS body to stdout/log files in production.
- Firestore data is encrypted at rest by Google by default — no additional encryption step needed for the database layer.
