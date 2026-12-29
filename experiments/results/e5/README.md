# E5: security hardening (Week 9)

Method: 22 probes (`experiments/scripts/security_probe.py`) run against the backend before and after hardening, same mock stack, same list. Each probe states the secure behaviour; PASS = the server behaved securely.
Raw tables: `before.md`, `after.md` (+ `.json`), production-mode auth probe in `before_prod.*` / `after_prod.*`.

| Area | Before | After |
|---|---|---|
| Input validation (IV1-IV9) | 2 of 9 | 9 of 9 |
| Information leaks (IL1-IL3, IL5) | 0 of 4 | 4 of 4 |
| Untrusted model output (LO1-LO5) | 0 of 5 | 5 of 5 |
| Abuse limits (RL1-RL2) | 0 of 2 | 2 of 2 |
| Authentication (AU1-AU2) | 2 of 2 | 2 of 2 |
| **All 22** | **4 of 22** | **22 of 22** |
| Static API token accepted when `NODE_ENV=production` (AU3) | accepted (HTTP 200) | rejected (401) |

## What changed (backend)
- Body parser errors are 4xx (malformed JSON 400, oversized 413), not 500. JSON limit 64 kb; SMS body at most 2000 characters (dataset maximum is 1551); sender at most 64; `received_at` must be a real date (an unparsable one used to crash the store with a 500).
- The model's answer is treated as untrusted (`sanitizeTransaction` in `services/llm.ts`): `received_at`, sender and raw SMS always come from the request; category must be one of the 14 allowed values (else "Other"); text fields are length-capped; the amount must be below 1e9 and must appear as a number in the SMS text (or `original_amount` must). A forged transaction for a non-transaction SMS, or an amount the SMS does not contain, is refused (422).
- Logs no longer contain SMS text, amounts or e-mail addresses.
- Own rate limiter (`security.ts`, no new package): 240 requests/min and 120 SMS/min per client IP (`RATE_LIMIT_PER_MIN`, `RATE_LIMIT_SMS_PER_MIN`, 0 = off; experiment stacks start with 0). A batch of N SMS costs N.
- Security headers (`nosniff`, `no-store`, no `X-Powered-By`, ...), constant-time token comparison, static `API_TOKEN` ignored in production unless `ALLOW_STATIC_TOKEN=1`, filters in `/transactions` must be short strings, ids must look like ids, category at most 40 characters.

## Cost of the hardening (regression run, `regression_clean/`)
Clean replay, 3 repeats, 169 requests each, limits off: **100% of the 121 genuine transactions stored in every run, p95 1.6 s, 169 LLM calls**: identical to the original baseline. The grounding check refused none of the genuine transactions.

## SMS filter (on the phone), `filter_eval.py`
Rules ported to Python and checked against the real filter's decisions on the phone (169 messages, 0 disagreements).
| | Old rules | New rules |
|---|---|---|
| Real transactions blocked (loss) | 12 of 127 (9.4%) | 0 of 127 |
| OTP/secret messages forwarded (leak), dataset | 0 of 10 | 0 of 10 |
| Hand-written adversarial OTP texts forwarded | 0 of 12 | 0 of 12 |
Causes of the old loss: 8 genuine alerts end with a warning such as "Do not share OTP/PIN with anyone" and were treated as OTPs; 4 came from banks missing in the whitelist (SANASA, AMANA). New rule: warning sentences are removed before the OTP patterns are applied; a message that only carries a warning is still blocked unless it describes a debit or credit.

## Limits (state these in the report)
- The dataset is synthetic and the new filter rule was tuned on it: re-check on the real SMS set. The adversarial list has only 12 texts.
- Prompt injection was tested by making the mock return crafted tool calls, which tests our validation of the model's output, not the real model's behaviour.
- Sender IDs are spoofable by anyone who can send an SMS; the whitelist reduces cost, it is not authentication. The static test token and cleartext HTTP exist only in debug/profile builds; release builds allow HTTPS only (not exercised here).
- Single user, single process: no per-user separation of transactions and an in-memory limiter. Not tested: Google token verification with a real token, TLS configuration, Firestore rules.
- Not run: an automated scanner (OWASP ZAP), by decision.
- The new filter and network config are in the source but **not installed on the phone** until the E2 sessions are done (all E2 sessions must use one app build).
