# Report draft: budgetlk, a computer-science evaluation of an SMS-to-ledger mobile system

Status: **working draft for the report writer.** Every number below comes from a file in `experiments/results/` (the path is given next to it). Nothing here is estimated unless it says "modelled" or "assumed". Section titles are ours: map them onto the assignment's required report sections (the 13-section list in the project brief).
Last updated: after E7a. Section 11 lists every measurement that is **still pending**.

---

## 1. Summary (abstract)

budgetlk is an Android app that reads Sri Lankan bank SMS alerts on the user's own phone, drops OTP and secret messages on the device, sends the rest to a backend that uses an LLM tool call to turn each message into a structured transaction, and shows a unified spending ledger.

We treat the existing app as a baseline and evaluate it as a distributed mobile system, following the course pattern **Build, Measure, Compare, Analyse**. Each experiment changes one thing behind a switch, measures against a fixed baseline with at least 3 repeats, and keeps the raw data. Results so far (all on a mock LLM and an in-memory store, see section 4):

| Experiment | Main result |
|---|---|
| Baseline | Without protection, 11% of real transactions (11 to 16 of 121) are silently lost on unusable LLM output; a hung LLM call blocks a request for 30 s. |
| E1 resilience | Strict parsing turns silent loss into a retryable error and, with retries, stores 100% (from 89.0%). A 10 s timeout cuts p99 from 30 s to 10 s. Single-flight halves duplicate LLM calls (338 to 169). Server retries help in one provider model and cause a retry storm in another. A circuit breaker needed a fix found by measuring. |
| E2 batching and battery | Batching cut requests from about 41 to about 4 per 40-SMS repeat and modelled radio energy by about 91%; the measured charge counter fell 28.1 mAh (A0) to 16.1 mAh (120 s) and 8.0 mAh (300 s). Cost: transactions appear about 200 to 380 s late (p50) and up to 1,018 s, far above the configured window, because Android defers the flush job. |
| E5 security | 4 of 22 probes secure before, 22 of 22 after, with no loss of valid transactions. SMS filter loss on real-looking alerts 9.4% to 0%. |
| E6 pagination and summary | At 100,000 stored records, page cost 362 ms and 100,000 reads falls to 1.5 ms and 51 reads; summary 400 ms to 2.3 ms. |
| E7 offline cache and delta sync | Server protocol: refreshing a cache after 10 changes at 10,000 records costs 6 KB instead of 5.2 MB; 0 mismatches in 2,400 random operations. On the phone: list loads in 7 ms from the cache against 44 ms from the network, and 10 of 10 reads still work offline (network-only 0 of 10); offline edits and deletes were queued and reached the server after reconnecting. |
| E3, E4, E8, E9 (UI) | Not done yet (section 11). U1/U1a (UI redesign with budgets) was cancelled. |

---

## 2. Problem and goals

**System.** Phone app (Kotlin, Jetpack Compose, Room, Hilt, WorkManager, Retrofit) plus a Node/TypeScript Express backend (OpenRouter LLM with a tool call, Firestore in production). Flow: SMS arrives, on-device filter (blocks OTP/secret, passes bank alerts), WorkManager job, `POST /sms`, duplicate check, LLM parse, store, ledger screens (list, dashboard, widget).

**Why this is a computer-science project and not only an app.** The questions are about distributed-systems and mobile-systems trade-offs, each tied to a lecture:

| Question | Lecture topic |
|---|---|
| What happens when the LLM provider is slow, wrong, rate limiting or down, and do our retries help or hurt? | Week 4: backend-for-frontend, idempotency, backoff with jitter, circuit breaker, tail latency |
| Does batching uploads save radio energy, and what does it cost in freshness? | Week 5: Doze, WorkManager, radio tail energy |
| Can the system be attacked through SMS content, the model's output, or the API? | Week 9: security |
| Does the server's cost grow with history, and can it be made flat? | Weeks 7 and 4: pagination, cost of reads |
| Can the app work offline and sync only what changed, including deletions? | Week 7: offline-first, cache, delta sync, tombstones |
| Where should parsing run (device, edge, cloud) and at what accuracy, latency, privacy and energy? | Weeks 10 and 12: on-device ML (E3/E4, pending) |

**Method rules (course):** at least 100 requests per condition, at least 3 repeats, change one variable at a time, never measure in debug builds, report p95 (and p99) with the mean, emulator results are relative only.

---

## 3. System under test and what we changed

### 3.1 Original behaviour (baseline)
- `POST /sms`: duplicate check, one LLM call with no timeout and no retry, store. An unusable LLM answer returned 422 (the phone treats 422 as "done", so the message was lost without a trace).
- `GET /transactions` read every document in the date range, sorted and filtered in memory, returned one page of 50. `GET /transactions/summary` read the whole range.
- No transaction cache on the phone; every screen called the server; delete was a hard delete.
- Static test token and unlimited requests; the LLM's answer was trusted as written.

### 3.2 Changes, each behind a switch that defaults to OFF (original behaviour)
| Switch | Experiment | Effect |
|---|---|---|
| `LLM_TIMEOUT_MS` | E1 | abort the LLM call after N ms |
| `STRICT_PARSE=1` | E1 | unusable LLM output returns 503 with `Retry-After` so the phone retries |
| `LLM_RETRIES`, `LLM_RETRY_BASE_MS`, `LLM_RETRY_JITTER` | E1 | server-side retries with exponential backoff, optional full jitter, `Retry-After` honoured |
| `SINGLE_FLIGHT=1` | E1 | concurrent requests for the same SMS share one LLM call |
| `CB_FAILURES`, `CB_OPEN_MS`, `CB_STALE_GUARD` | E1 | circuit breaker (fail fast with 503, then a probe) |
| app variant A0/A1, `window_s`, `max_batch` | E2 | A0 one job and one POST per SMS; A1 outbox table plus one batched `POST /sms/batch` per window |
| `RATE_LIMIT_PER_MIN`, `RATE_LIMIT_SMS_PER_MIN`, size limits, `NODE_ENV=production` | E5 | own rate limiter, validation, no static token in production |
| `PAGINATION_INDEXED=1`, `SUMMARY_AGGREGATE=1`, `STORE_SEED=N` | E6 | indexed pages (limit+1 reads), per-day totals, synthetic seed |
| `DELTA_SYNC=1`, `TOMBSTONE_TTL_DAYS` | E7 | revisions, tombstones, `GET /transactions/changes` |
| app switch `cache` | E7 | Room cache and delta sync on; off = original network-only path |

Full list, defaults and commands: `docs/mock-stack.md`.

---

## 4. Experimental setup

### 4.1 Test stack
- **Mock LLM** (`experiments/scripts/mock_llm_server.py`): answers with the ground-truth parse from the labelled dataset. Lognormal latency, **assumed** median 900 ms, sigma 0.35. Fault injection: error rate and status, `Retry-After`, hangs, dropped connections, bad body, bad tool-call arguments, provider rate limit (429 above N req/s, with or without counting rejected calls), `override_args` and `forge_call` (a simulated manipulated model). Fixed seeds (26, 27, 28 for the three repeats). A smoke test (14 checks) covers each fault mode.
- **Backend** run with `STORE_BACKEND=memory`, a static token, and a per-request metrics log (`METRICS_LOG`): status, total ms, bytes, dedupe/LLM/store times and outcome.
- **Why mock and in-memory:** repeatable faults, no cost, no real data to a third party. **Consequence:** latency of a real provider and of Firestore is not measured; all server results are relative comparisons between variants on the same stack.
- **Runner:** `with_stack.py` starts mock plus backend fresh for every run, runs the experiment, and always stops them. A fresh stack per run avoids carry-over.

### 4.2 Dataset
`experiments/data/sms_synthetic.jsonl`: labelled synthetic Sri Lankan bank SMS. A run sends 169 messages (the labelled set minus 6 ambiguous rows); 121 are genuine transactions, the rest are OTP, promotions and other non-transactions. On the phone the filter blocks 33 of the 169 and forwards 136 (109 stored, 27 answered "not a transaction"). **Limit:** partly synthetic, so templates are easier than real bank messages. A real, anonymised, labelled set is still to be exported (pending, section 11).

### 4.3 Phone and network
- Samsung `SM_S931B` (adb serial recorded in the lab notes), experiment app `com.budgetlk.app.exp` built as a `profile` build (never debug for measurement). The `.exp` application-id suffix lets it install beside the real app without touching its data.
- **Network:** the home router's Wi-Fi lost 15 to 45% of packets, which invalidated the first phone run (kept in `experiments/results/phone_baseline/invalid_attempt1/`). All phone tests use the laptop's own Windows hotspot (`192.168.137.1`); a 30-packet ping showed 0% loss, average 9 ms. `e2_session.py start` refuses to run when loss is above 2%, and the link is checked before and after each session.
- **Instrumentation:** the app logs one `BLK_PIPE` line per pipeline step (`received`, `filter`, `enqueued`, `attempt`, `http`, `queued_room`); ids are the first 12 hex of SHA-256(sender+body+received_at), the same value the backend logs, so phone and server records join. The logcat buffer (5 MiB) wraps in about 35 min, so the app also writes the same lines to a file on the phone (`blk_pipe.log`), which is pulled after each session.
- **Build:** Gradle 8.6 offline, JDK 17, `profile` variant. No builds during a measurement.

### 4.4 Statistics
Mean (min-max) over 3 repeats per condition; p50/p95/p99 within runs; n = 3 means min-max is indicative, not a confidence interval. p95 is unstable when only about 5% of requests are affected (the `hang` condition), so p99 and the count of timeouts are also reported.

### 4.5 Device and environment table
| Item | Value |
|---|---|
| Phone | Samsung Galaxy `SM-S931B`, SoC `SM8750`, Android 17 (SDK 37), build `CP2A.260605.016.S931BXXSEDZL1` |
| Battery | 3900 mAh (Android's estimate), health "good", cycle count not reported |
| Network for phone tests | Laptop Windows hotspot, 0% loss, average 9 ms; Wi-Fi only so far |
| Laptop and backend host | Windows 11 Pro, AMD Ryzen 5 PRO 7530U, 31.3 GB RAM, Node.js backend and mock LLM on the same machine |
| LLM | Mock only (assumed latency, median 900 ms); real model and Firestore not used |
| App build | `profile` build of `com.budgetlk.app.exp`, Gradle 8.6, JDK 17 |
Still open (`docs/setup-and-limitations.md`): SIM/carrier for cellular tests, choice of a packet-loss tool for E8.

---

## 5. Baseline (task 0.6): unchanged server, mock LLM, in-memory store
`experiments/results/baseline/`. 169 requests per run, 3 repeats, no client retries. Cells are mean (min-max).

| condition | stored % | silently lost | failed | p50 ms | p95 ms | p99 ms | aborted by client |
|---|---|---|---|---|---|---|---|
| clean | 100.0 | 0 | 0 | 944 | 1609 | 1991 | 0 |
| badjson (LLM returns unusable output) | 89.0 (87-91) | 13.3 (11-16) | 0 | 942 | 1607 | 1992 | 0 |
| error10 (10% LLM 500) | 89.5 (88-91) | 0 | 12.7 (11-14) | 948 | 1609 | 1990 | 0 |
| hang (about 5% LLM calls hang) | 95.6 (93-97) | 0 | 5.3 (4-8) | 965 | 11349 (2.0-30.0 s) | 30019 | 8.7 (6-12) |
| burst (20 req/s) | 100.0 | 0 | 0 | 950 | 1638 | 2002 | 0 |

Reading: (1) about 11% of real transactions disappear silently on unusable output, because the server answers 422 and the phone treats it as success. (2) With no timeout, hung calls wait for the client's 30 s limit and the server keeps working on abandoned requests. (3) `burst` equals `clean` because the mock had no capacity limit, so it shows nothing about saturation. (4) No duplicate LLM calls appear, because the baseline has no retries.

---

## 6. E1: resilience of the LLM path (Week 4)

### 6.1 Part 1: timeout and strict parse (`results/e1/`)
Variants: V0 baseline; V1 `LLM_TIMEOUT_MS=10000`; V2 V1 plus `STRICT_PARSE=1`. Modes: `noretry` (client sends once) and `retry3` (modelled phone retry: up to 3 on 5xx/timeout, 1 s x 2^k; the real app uses a 30 s WorkManager backoff).

| condition / mode | V0 | V1 | V2 |
|---|---|---|---|
| badjson, noretry: stored % / lost 422 / failed | 89.0 / 13.3 / 0 | 89.8 / 12.3 / 0 | 89.0 / **0** / 13.3 (visible 503) |
| badjson, retry3: stored % | 89.0 | 89.0 | **100.0** |
| badjson, retry3: p95 / p99 | 1.61 / 2.00 s | 1.61 / 1.99 s | 2.89 / 4.46 s |
| badjson, retry3: LLM calls (of 169) | 169 | 169 | 185.7 (+10%) |
| hang, noretry: p99 | 30.0 s | 10.0 s | 10.0 s |
| hang, retry3: p95 / p99 | 12.0 / 32.2 s | 5.2 / 16.0 s | 3.9 / 16.1 s |
| clean, error10 | indistinguishable across variants | | |

Findings:
1. **Strict parse removes silent loss.** The 13.3 dropped transactions become visible 503s; with a phone retry, stored goes from 89.0% to 100%. Cost: about 10% more LLM calls and p95 1.6 s to 2.9 s.
2. **A timeout bounds latency, not success.** A hung call still fails, only sooner (p99 30 s to 10 s).
3. **No effect where nothing needs fixing** (clean, error10 are identical across variants), so the fixes are free when the system is healthy.
4. Modelled phone retries already recover plain LLM 500s (error10 stores 100% in every variant, +18 calls); the strict-parse benefit is specific to unusable output that V0 hid behind a 422.

### 6.2 Part 2: retries with jitter, single-flight, circuit breaker (`results/e1b/`)
Every variant starts from V2 and changes one thing. Clients send each message once, except `race` (each SMS sent twice at the same moment).

| experiment | variant | stored % | failed | provider calls | rate-limited | wasted calls | p95 ms | other |
|---|---|---|---|---|---|---|---|---|
| race | D0 baseline | 100 | 0 | 338 | - | 169 | 1573 | |
| race | D1 `SINGLE_FLIGHT` | 100 | 0 | **169** | - | **0** | 1616 | |
| storm (limit 10 req/s, rejected calls not counted) | S0 no retry | 94.2 | 7.0 | 169 | 10 | 0 | 1609 | |
| | S1 retries | **100** | 0 | 181 | 12 | 12 | 1906 | |
| | S2 retries + jitter | 100 | 0 | 181 | 12 | 12 | 1970 | |
| storm_hard (rejected calls also count) | S0 | 89.0 | 13.3 | 169 | 19 | 0 | 1593 | |
| | S1 retries | **75.5** | 29.7 | 320 | 186.7 | 151 | 3288 | retry storm |
| | S2 jitter | 81.5 | 22.3 | 303.7 | 163.0 | 134.7 | 4191 | |
| burst (20 clients at once, limit 10 req/s) | S0 | 5.5 | 114.3 | 169 | 159 | 0 | 894 | |
| | S1 | 89.0 | 13.3 | 345 | 194.7 | 176 | 3870 | |
| | S2 | 92.6 | 9.0 | 326 | 168.7 | 157 | 4343 | |
| outage (LLM hangs from 5 s to 20 s) | B0 no breaker | 57.0 | 52.0 | 169 | - | - | 10042 | recovery 0.8 s |
| | B1 first breaker | **15.2** | 102.7 | 80.3 | - | - | 10039 | recovery 11.8 s (flawed) |
| | B2 with stale-result guard | 49.6 | 61.0 | 133 | - | - | 10041 | recovery 2.1 s |

Findings:
1. **Race:** duplicate requests at the same instant doubled provider calls (338 vs 169); single-flight removes all 169 wasted calls with no latency cost. Limit: one server process only; several instances need an atomic create in the database.
2. **Retries help or hurt depending on how the provider counts calls.** If only accepted calls count (storm), stored goes 94.2% to 100% for +7% calls. If rejected calls also count (storm_hard), retries cut stored from 89.0% to 75.5% and nearly double provider calls (a retry storm). Jitter softens this (fewer 429s) but does not prevent it. This is the main reason a retry budget or breaker is needed.
3. **Synchronised burst:** jitter cut wasted calls 176 to 157 and raised stored 89.0% to 92.6%, but ranges overlap (87-91 vs 91-96) with n = 3, so the jitter gain is small.
4. **Circuit breaker: found a bug by measuring.** The first breaker (B1) re-opened itself when calls that had started before it opened later timed out, so stored fell to 15.2% (worse than no breaker, 57.0%) and recovery took 11.8 s. A stale-result guard (ignore results of calls started before the breaker opened) gave B2: provider calls 169 to 133 (-21%), stored 49.6%, recovery 2.1 s. The lost 7.4 points against B0 are requests that arrived while it was open and failed fast.

Caveats: the breaker needs 5 calls to each wait the full 10 s timeout before it opens, so it protects the provider more than the clients; a shorter timeout or latency trigger was not tested. Thresholds (5 failures, 5 s open) are single untuned values. With all switches off the server matches the baseline (regression check). The per-request mock logs of E1b were written to the wrong folder first (path bug, fixed, moved); no number uses those logs.

---

## 7. E2: batching and battery (Week 5 and 3) (`results/e2/`)

**Question.** Does sending SMS in batches cut radio bursts and energy compared with one request per SMS, and what does it cost in staleness (time until the transaction appears)?

**Design.** A0 (original): one WorkManager job and one `POST /sms` per SMS. A1: each SMS goes to the Room table `batch_outbox`; one flush job per window (120 s and 300 s are tested) or earlier when `max_batch` messages wait sends one `POST /sms/batch` (up to 100 items, concurrency 4 on the server, one result per item). Messages are persisted before sending, so nothing is lost if the process dies. Flags for Wi-Fi-only and battery-not-low constraints exist but are not measured (on Wi-Fi they equal A1).

**Workload.** A fixed trace of 40 SMS (`trace.jsonl`, Poisson gaps, mean 20 s, 737 s long, seed 26; 14 of 39 gaps are shorter than the 10 s radio tail). It is compressed compared with a real day, so the absolute energy per day is not claimed; the comparison between variants is. The phone replays the trace itself from `setAlarmClock` alarms (not delayed by Doze, like a real SMS arrival), so the USB cable can be unplugged during a session.

**Energy model (Week 5).** `E ≈ n * P_active * t_tx + P_tail * (sum of min(gap, T_tail) + T_tail)` with `P_active` = 1.2 W, `t_tx` = 0.2 s, `P_tail` = 1.0 W, `T_tail` = 10 s. Parameters are assumed from the lecture. Modelled energy comes from our own logs (burst count and timing); measured counters come from `dumpsys batterystats` after a `--reset`. Both are reported separately and never mixed in one column.

**Metrics.** requests, radio bursts (requests closer than 10 s share a burst), modelled energy, staleness p50/p95/max (SMS arrival to server answer), injection lateness, unanswered messages, battery counters.

**Done so far.**
- Backend `POST /sms/batch`, app outbox, scheduler, flush worker, trace player, session scripts (`e2_session.py`, `analyze_e2.py`).
- Dry runs: batches of 3 flushed about 60 s after the first message; the trace player injected within milliseconds.
- **Valid A0 plugged-in baseline over the hotspot** (`results/phone_baseline/`): 3 replays of the 169 messages; 136 forwarded and all answered in every run (109 stored, 27 "not a transaction"); median end-to-end about 1 s; p95 30.0 / 1.6 / 1.8 s. The p95 outliers came from a few timeouts and retries (9, 0 and 2 messages) on the wireless link, not from app logic.
- **Invalid attempts kept and labelled:** the first phone baseline overlapped a Gradle build on a lossy router Wi-Fi (`phone_baseline/invalid_attempt1/`); an unplugged A0 pilot lost most of its log when logcat wrapped (`results/e2/A0_partial_logcat_wrapped/`, only repeat 3 was complete: 27 messages, 28 requests in 19 bursts, staleness p50 1.0 s, p95 1.9 s, battery 70 to 68% in 64 min, which is too coarse to use). Both led to fixes (hotspot, link check, on-device log file) and are not used for comparison.

**Design bugs found while building:** the size trigger replaced a running flush and drained in small rounds (fixed: it keeps the running one, one batch per flush, leftovers re-enqueued); Doze would throttle normal exact alarms (fixed by `setAlarmClock`).

**Results (three unplugged sessions, one build, 40 SMS x 3 repeats each, 2026-12-30).**

| Session | Requests per repeat | Bursts per repeat | Modelled energy per repeat (J) | Staleness p50 / p95 / max (s) | Charge counter drop |
|---|---|---|---|---|---|
| A0 | 42, 40, 42 | 21, 23, 20 | 294, 324, 318 | 1.3 / 2 to 22 / 6 to 62 | 28.1 mAh |
| A1, 120 s | 4, 4, 5 | 2, 2, 4 | 21, 21, 41 | about 200 / 365 to 756 / 371 to 772 | 16.1 mAh |
| A1, 300 s | 3, 4, 5 | 2, 2, 4 | 21, 21, 41 | 200 to 378 / 349 to 655 / 621 to 1,018 | 8.0 mAh |

- No message was lost in any session (0 unanswered of 360). Injection lateness was the same in all three (p95 about 7 s), so the trace player does not bias the comparison.
- **Batching works as the model predicts:** about 10 times fewer requests and about 91% less modelled radio energy (311.8 J to 27.7 J per repeat).
- **The measured energy agrees in direction but not in size** (43% and 71% less, not 91%): the model counts only radio, while the phone's idle and wake-up floor is the same in every session. The charge counter has about 4 mAh steps and one reading per session, so the 120 s versus 300 s gap is within noise.
- **The window is not a delay guarantee.** The flush is a WorkManager job; in the battery history the app's jobs ran about every 9 to 10 minutes while the device was in light or deep idle, which matches Doze and standby-quota deferral. The user saw a transaction a median of 200 s late for a 120 s window and up to 1,018 s late at worst. For a budgeting app this is acceptable; for anything urgent it would need an expedited job or a foreground flush. This is the freshness-versus-energy trade-off of Week 5, measured.
- **Method control found on the way:** after about a day idle the app fell into the "rare" standby bucket and its jobs did not run at all; every session therefore started with the app opened once (active bucket).

---

## 8. E5: security hardening (Week 9) (`results/e5/`)

**Method.** 22 probes (`security_probe.py`) run against the backend before and after hardening on the same mock stack. Each probe states the secure behaviour; PASS means the server behaved securely.

| Area | Before | After |
|---|---|---|
| Input validation (IV1-IV9) | 2 / 9 | 9 / 9 |
| Information leaks (IL1-IL3, IL5) | 0 / 4 | 4 / 4 |
| Untrusted model output (LO1-LO5) | 0 / 5 | 5 / 5 |
| Abuse limits (RL1-RL2) | 0 / 2 | 2 / 2 |
| Authentication (AU1-AU2) | 2 / 2 | 2 / 2 |
| **All 22** | **4 / 22** | **22 / 22** |
| Static API token accepted when `NODE_ENV=production` (AU3) | accepted (HTTP 200) | rejected (401) |

**What changed.**
- Parser errors are 4xx (400 malformed, 413 oversized) instead of 500; JSON at most 64 kb; SMS body at most 2000 characters (dataset maximum 1551); `received_at` must be a real date (an unparsable one used to crash the store).
- **The model's answer is treated as untrusted** (`sanitizeTransaction`): `received_at`, sender and raw SMS always come from the request; the category must be one of 14 allowed values; text fields are length-capped; the amount must be below 1e9 and must appear as a number in the SMS text. A forged transaction for a non-transaction SMS, or an amount the SMS does not contain, is refused (422).
- Logs no longer contain SMS text, amounts or e-mail addresses.
- Own rate limiter (no new package): 240 requests/min and 120 SMS/min per client IP; a batch of N costs N.
- Security headers, constant-time token comparison, static token ignored in production, filter parameters validated.
- Android: cleartext HTTP denied in the main build (`network_security_config.xml`); debug and profile have their own permissive configs.

**Cost of hardening.** Clean replay, 3 repeats, limits off: 100% of the 121 genuine transactions stored in every run, p95 1.6 s, 169 LLM calls, identical to the original baseline (`regression_clean/`). The grounding check refused none of the genuine transactions.

**On-device SMS filter** (`filter_eval.py`, Python port checked against the phone's real decisions on 169 messages: 0 disagreements).
| | Old rules | New rules |
|---|---|---|
| Genuine transactions blocked (loss) | 12 / 127 (9.4%) | 0 / 127 |
| OTP/secret messages forwarded (leak), dataset | 0 / 10 | 0 / 10 |
| Hand-written adversarial OTP texts forwarded | 0 / 12 | 0 / 12 |
Cause of the old loss: 8 genuine alerts end with a warning ("Do not share OTP/PIN with anyone") and were treated as OTPs; 4 came from banks missing in the whitelist (SANASA, AMANA). New rule: warning sentences are removed before the OTP patterns run; a message that only carries a warning is still blocked unless it describes a debit or credit.

**Limits.** The dataset is synthetic and the new filter rule was tuned on it, so it must be re-checked on real SMS; only 12 adversarial texts. Prompt injection was tested by making the mock return crafted tool calls, which tests our validation of the model's output, not the real model. Sender IDs can be spoofed by anyone who can send an SMS (the whitelist reduces cost, it is not authentication). Not tested: Google token verification with a real token, TLS configuration, Firestore rules. An automated scanner (OWASP ZAP) was not run, by decision. The new filter and network config are in the source but not yet installed on the phone (they ship with the E7 build after E2).

---

## 9. E6: pagination and summary cost (Weeks 7 and 4) (`results/e6/`)

**Question.** The list endpoint read every document in the range and the summary read the whole range. Does cost grow with history size, and can it depend on the page size instead?

**Setup.** In-memory store seeded with N = 1,000 / 10,000 / 100,000 synthetic transactions (400 days). Variants: V0 baseline, V1 `PAGINATION_INDEXED` (a page reads limit+1 documents via a sorted index and a binary-searched cursor), V2 `SUMMARY_AGGREGATE` (per-day totals), V3 both. Six request types, 100 requests each (10 warm-up discarded), 3 repeats, one request at a time. Cost proxies: wall time, **documents read** (what Firestore bills; header `X-Docs-Read`) and heap (indicative).

**Correctness first.** `bench_e6.py verify` compares all four variants on 11 queries (including a walk of the whole history page by page and a range that does not fall on day boundaries) and finds them identical. Unit tests also check results after a category change and a delete.

**Result at N = 100,000 (median p50 ms / documents read).**
| request | V0 baseline | V1 indexed pages | V2 daily totals | V1+V2 |
|---|---|---|---|---|
| first page, last 30 days | 100.6 / 7,604 | 1.6 / 51 | 115.4 / 7,602 | 1.7 / 51 |
| first page, all history | 361.8 / 100,000 | 1.5 / 51 | 373.2 / 100,000 | 1.6 / 51 |
| deep page (half way) | 381.1 / 100,000 | 1.6 / 51 | 387.6 / 100,000 | 1.6 / 51 |
| filtered page (category) | 357.3 / 100,000 | 1.8 / 51 | 399.9 / 100,000 | 1.8 / 51 |
| summary, last 30 days | 101.8 / 7,604 | 114.2 / 7,602 | 1.7 / 265 | 1.6 / 265 |
| summary, all history | 400.0 / 100,000 | 415.6 / 100,000 | 2.3 / 400 | 2.5 / 400 |

Baseline cost is linear in history (all-history page: 3, 22 and 362 ms at 1k, 10k, 100k; 1,000 / 10,000 / 100,000 documents read) and ignores the page size. Indexed pages are flat at about 1.5 ms and 51 documents at every size (1,000x fewer reads at 100k). Each switch affects only its own request type. For a realistic personal history (about 3,600 transactions a year) the baseline is already tolerable on the server (2 to 22 ms); the gain is in billed Firestore reads (a dashboard open read the whole month, 726 documents at 10k) and in scalability, not in a visible speed-up at today's size.

**Bug found by measuring.** The first aggregate summary looped over every calendar day of the requested range; on the 100-year "all history" test range it took 80 ms while reading only 400 records. Fixed (walk existing days when the range is wider than the stored day count); the first runs are kept in `raw_v1_daily_loop/`. A first "identical" verification was false (all variants talked to one leftover server; the seed also depended on start time); both fixed before the numbers above.

**Limits.** In-memory store only; no Firestore was used. Times are this laptop's CPU time, not Firestore latency, so use document counts for cost reasoning. The indexed Firestore page query is written but not run; filtered pages there would need composite indexes. The aggregate summary does not exist for Firestore (it would need a `daily_summary/{date}` document updated with `FieldValue.increment`). Synthetic data, no concurrency.

---

## 10. E7: offline-first cache, delta sync, tombstones (Week 7) (`results/e7/`)

### 10.1 Design
- **Server (E7a, measured).** Every write gets a revision. A delete leaves a tombstone kept for `TOMBSTONE_TTL_DAYS` (30). `GET /transactions/changes?cursor=&limit=` returns upserts and delete markers after the cursor (cursor = `<server start id>.<revision>`, opaque to clients); no cursor returns a full snapshot of live records. Answer `410 resync_required` when the cursor is from another server start, malformed, from the future, or older than the forgotten tombstones; 400 for an oversized cursor. A deleted SMS still counts as known, so a re-sent copy is not stored again.
- **Client rule.** Send queued edits first and stop at the first failure, then pull; 404 on an edit means the record is gone and the edit is dropped; a delete wins over a concurrent edit; edits are applied locally at once and queued, so they work offline.
- **App (E7b, installed and measured on the phone, see 10.2b).** Room cache (`txn_cache`, `pending_ops`, `sync_state`; database version 3 to 4 with a migration whose SQL was compared with the schema Room generated). The list, dashboard summary and widget read from the cache and then sync, reloading only if something changed. If the server has no change feed (404/501, e.g. Firestore) or the experiment switch `cache=false` is set, everything falls back to the old network-only path.

### 10.2 Measurements (E7a, reference client against the real server, `sync_sim.py`)
**Bytes to bring a cache up to date after k server-side changes** (70% new, 20% recategorised, 10% deleted). Response bodies, raw and gzip.
| N stored | k | delta (raw / gzip) | full re-download (raw / gzip) | ratio (raw) | requests delta / full |
|---|---|---|---|---|---|
| 1,000 | 1 | 694 / 447 | 520,882 / 41,024 | 751x | 1 / 6 |
| 1,000 | 10 | 6,383 / 1,529 | 525,220 / 42,507 | 82x | 1 / 6 |
| 1,000 | 100 | 58,420 / 10,035 | 563,930 / 53,886 | 10x | 1 / 6 |
| 10,000 | 1 | 697 / 449 | 5,222,363 / 427,465 | 7,493x | 1 / 51 |
| 10,000 | 10 | 6,415 / 1,538 | 5,226,711 / 428,929 | 815x | 1 / 51 |
| 10,000 | 100 | 58,591 / 10,071 | 5,265,481 / 442,809 | 90x | 1 / 51 |

Delta cost grows with the number of changes, not with history. One-time first sync into an empty cache: 0.55 MB (1,000 records, 5 requests) and 5.5 MB (10,000, 50 requests). For reference, today's screen load fetches one page of 50 (26 KB) and caches nothing.

**Correctness.**
- After every run the client cache equalled the server.
- Randomized test: 60 sequences x 40 operations (create, remote edit, remote delete, offline edit, offline delete, sync at random times): **0 mismatches in 2,400 operations**.
- Six conflict cases pass: edit after remote delete; delete vs remote edit (delete wins); duplicate SMS keeps the user's category; a deleted transaction does not return when its SMS is re-sent; a cursor older than the forgotten tombstones forces a resync and the cache then equals the server; malformed cursor gives 410 and oversized gives 400.
- 11 unit tests (`backend/test/delta.test.js`). **Mutation check:** three deliberately broken server versions (edit without a revision, delete without a tombstone, no resync for stale cursors) were each caught (3, 4 and 2 failing tests).
- Test-harness bug fixed on the way: the Python client reused a keep-alive connection the Node server had closed after 5 s idle during the tombstone-expiry wait (`ConnectionAbortedError`); the client now reconnects. This was a client bug, not a protocol bug.

### 10.2b E7b: the app on the phone (`results/e7/phone/`)
| network | read path | screen call | ok / runs | p50 ms | p95 ms | served from |
|---|---|---|---|---|---|---|
| online | network only | list | 10 / 10 | 44 | 183 | network |
| online | network only | summary | 10 / 10 | 30 | 43 | network |
| online | cache | list | 10 / 10 | 7 | 10 | cache |
| online | cache | summary | 10 / 10 | 8 | 63 | cache |
| offline | network only | list | **0 / 10** | - | - | - |
| offline | network only | summary | **0 / 10** | - | - | - |
| offline | cache | list | 10 / 10 | 8 | 14 | cache |
| offline | cache | summary | 10 / 10 | 8 | 11 | cache |

Each call is a fresh process (force-stop, then a probe broadcast times the repository call that the screen makes, without rendering). Server: 2,000 seeded records, mock LLM, hotspot link; phone Wi-Fi switched off for the offline rows.

- **Offline edit and delete:** with Wi-Fi off, the edit was applied locally in 5 ms (queue length 1) and the delete in 4 ms (queue length 2). After Wi-Fi came back, one sync emptied the queue (0 pending); the server then showed the new category on the edited record and no longer held the deleted one.
- **Database migration 3 to 4:** the new build was installed over the existing app data (`adb install -r`); the app started and answered all probes with no crash or Room error. The test does not prove that old rows survived (the old database held no cached transactions), only that the migration runs on a real device.

**Reading.** The cache makes the first paint independent of the network: the list loads in about 7 ms instead of 44 ms (6x) online and still answers offline, where the network-only path fails every time. The absolute gain is small here because the laptop server sits on the same hotspot; the important result is availability offline and that edits made offline reach the server after reconnecting.

### 10.3 Limits
- The change feed exists only for the in-memory store. The Firestore design (an `updated_at` field with an id tie-break as cursor, tombstone documents, TTL cleanup) is not built.
- Phone numbers are repository-call times (no rendering) on one phone and one hotspot link with a mock LLM and 2,000 records: relative, not absolute. The gain is small because the server is on the same LAN; on a slow network the network-only path would be slower while the cache path would not change. n = 10 per cell. The edit test did not record the original category, so the proof for the edit rests on the queue going 1 to 0, and the delete being absent from the server. The migration test shows it runs on a real device, not that old cached rows survived.
- Bytes are response bodies without HTTP headers or TLS; data is synthetic.
- Single user: conflicts are last-writer-wins in the server's order; a delete beats a concurrent edit. Memory-mode revisions restart at 0 on a server restart; the server-start id in the cursor makes every old cursor fail safe (resync).

---

## 11. Pending measurements and open work (what is NOT done)

Everything in this section is missing from the results above. Items marked **needs the phone** cannot be done without it. Commands are in `docs/mock-stack.md`.

### 11.1 E2: unplugged battery sessions (DONE 2026-12-30; kept here as the procedure)
Three sessions, all with the **same app build** (do not install a new build before they finish):
1. **A0** (one POST per SMS): `e2_session.py start --label A0 --variant A0 --window 0 --repeats 3 --gap 150 --delay 90`
2. **A1, 120 s window**: `--variant A1 --window 120 --gap 150`
3. **A1, 300 s window**: `--variant A1 --window 300 --gap 330`
Each session: check the hotspot link (0% loss), run `start` (resets batterystats, arms the trace, screen off), unplug the phone, leave it untouched for about 47 to 52 minutes, plug back in at the printed time, run `e2_session.py collect --label X` and `analyze_e2.py`. The laptop stays plugged in and idle, hotspot on, nothing heavy running.
Outputs: requests, bursts, modelled energy, measured counters (wakeups, radio-active time, mobile/Wi-Fi bytes from batterystats), staleness p50/p95/max, battery drop as supporting evidence only.
Report modelled and measured energy as separate numbers. **Risk:** battery percentage is too coarse for a 50-minute session; the measured counters and the model carry the comparison.

### 11.2 E7b: app-side cache on the phone (DONE 2026-12-30; kept here as the procedure)
Install the new build (it also carries the new SMS filter and the network config from E5), start the server with `DELTA_SYNC=1 STORE_SEED=2000`, run `e7_phone.py run --repeats 10`. It measures:
- repository read time for the list and for the summary, cold process, 10 repeats, **network-only vs cache**, **Wi-Fi on vs off** (offline: network-only must fail, cache must answer);
- an offline edit and an offline delete, then reconnect and check the server received both;
- first run: the database 3 to 4 migration on a real device, and the first full sync.
Also report: the cold-start-to-content time seen by the user (screen recording or frame timing) if time allows.

### 11.3 E3 and E4: where parsing runs, and redaction (needs real data and Week 12 material)
- Needs an **exported, anonymised and hand-labelled set of real SMS** from a real phone. Without it the accuracy comparison (regex vs on-device model vs cloud LLM) would only measure our own templates.
- E3: parsing tiers (regex, on-device model with cloud fallback, cloud LLM): accuracy, p50/p95, model size and memory, share of messages that leave the phone, cost, energy, break-even.
- E4: redact personal details before sending: accuracy vs exposure.
- The Week 12 slides (on-device ML) are in the collection but the experiment is not designed or built yet.

### 11.4 E8: degraded and switching networks (needs the phone)
RTT, throughput, loss and handover effects (Wi-Fi to cellular during an upload, intermittent connectivity, airplane-mode toggles), conditions only. Tool for packet loss and bandwidth limits is not chosen. Fault injection in our own server is the primary method; the phone-side part is pending.

### 11.5 E9: tests
- Backend unit tests: **done**, 36 pass (coverage of tested modules: resilience 97%, security 81%, llm 69%, store 50%; the E7 delta store is covered by 11 tests and mutation-checked).
- **Pending:** UI tests, Android unit tests (needs JUnit and an approval to add a dependency), and **dashboard frame timing** on the phone. Best done once on the final UI (the U1 redesign was cancelled) so the redesign has a measured effect.

### 11.6 U1 / U1a: UI redesign with budgets (CANCELLED 2026-12-29, not part of the project)
Light redesign of the dashboard and transaction list with budget cards (per-category bars, "left to spend", day-grouped list, sync status line), plus a backend budget limit per category and summary endpoint. Own colours, wording and assets (layout ideas only). Needs a plan to be confirmed before many Android files change. Frame timing before and after is the measured part.

### 11.7 Gaps in what is already measured
- **Real LLM and Firestore:** none of the results use them. A short spot check (latency, a handful of messages) on the real provider and real database would support the claim that mock results transfer; it needs an approval and a key.
- **Mock latency profile is assumed**, not measured. Replace the assumption with a small sample of real provider latencies if possible.
- **Firestore paths** (indexed pages, aggregates, change feed) are designs only.
- **Retry parameters** in E1 are scaled down from the app's real 30 s WorkManager backoff.
- **Security:** re-run the filter evaluation on real SMS; test Google token verification and TLS on a release build.
- **Single device, single carrier or hotspot, single user.**

### 11.8 Administrative items
- Device and laptop table is filled in (section 4.5); still open: SIM/carrier details and the network-degradation tool for E8.
- Student IDs and repository rename (`MobileComputing26_<ID1>_<ID2>`).
- Report format and deadline, and whether the old project may be reused (ask the lecturer).
- Deliverables: demo video (unlisted YouTube), slides, `project_info.txt`, git tag `v1.0-final`.
- Work since the first push (E1 to E7) is not committed yet (needs a feature branch and confirmation).

---

## 12. Discussion points the report should draw out

1. **Measuring found bugs that reasoning did not:** the circuit breaker re-opening itself (E1b B1), the aggregate summary looping over empty days (E6), a false "identical" verification (E6), a client-side keep-alive bug (E7), probe read-back using the wrong key and giving false passes (E5), a Doze throttling problem and a cancellation flaw in batching (E2). These belong in the analysis, because they show why baselines and verification steps matter.
2. **Fixes are not free and not universal.** Strict parsing costs about 10% more LLM calls; retries help under one provider rule and hurt under another; jitter helped little at our load; breakers trade success for provider protection. State the regime each result holds in.
3. **Cost metric choice.** For storage the useful metric is documents read (billing), not milliseconds on a laptop; for sync it is bytes and requests; for energy it is radio bursts and tail time. Explain why each was chosen.
4. **Honest limits.** Mock LLM and in-memory store (relative results only), assumed latency profile, synthetic dataset, n = 3, one phone, one network. Emulator-style results are not absolute device numbers.
5. **A knob is not a guarantee (E2).** A 120 s batching window produced a median 200 s delay on the phone because the OS decides when background jobs run; the model predicted 91% energy savings, the counter showed 43% to 71%. Report both and explain the gap (radio-only model versus whole-device floor, 4 mAh counter steps, n = 1 per condition).
6. **What transfers to a real deployment** (Firestore reads, retry policy, idempotency, tombstones) versus what does not (absolute milliseconds).

## 13. Where the evidence is

| Topic | Folder or file |
|---|---|
| Baseline | `experiments/results/baseline/` |
| E1 part 1, part 2 | `experiments/results/e1/`, `experiments/results/e1b/` |
| Phone A0 baseline (valid / invalid) | `experiments/results/phone_baseline/` |
| E2 pilot (not used) | `experiments/results/e2/` |
| E5 | `experiments/results/e5/` (`before.md`, `after.md`, `before_prod`, `after_prod`, `regression_clean/`) |
| E6 | `experiments/results/e6/` (`e6_table.md`, `verify.txt`) |
| E7 | `experiments/results/e7/` (`bytes.md`, `fuzz.json`, `conflicts.json`) |
| Switches, commands | `docs/mock-stack.md` |
| Plan and statuses | `docs/experiment-plan.md` |
| Setup and limitations | `docs/setup-and-limitations.md` |
| Unit tests | `backend/test/README.md` |
| Scripts | `experiments/scripts/` |
