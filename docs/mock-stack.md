# Mock stack and experiment switches

How to run the backend without Firebase or a real LLM, and which switches change its behaviour.
Everything here is for experiments. All switches default to OFF, which is the original behaviour.

## Quick start
```
cd experiments/scripts
python with_stack.py --mock-args "--latency-median-ms 20 --latency-sigma 0" -- python smoke_test_mock_stack.py
python with_stack.py --serve        # keep it running for the phone (backend :3000, mock LLM :8089)
```
`with_stack.py` rebuilds `backend/dist` (use `--skip-build` for batches), starts both servers, runs the
command, then always stops them. Logs go to `experiments/results/_logs/` (git-ignored). Needs `npm ci` in `backend/`.
For a phone on the same Wi-Fi, set the app's server URL to `http://<laptop-ip>:3000` and allow port 3000 in the firewall.

## Backend environment variables
| Variable | Default | Effect |
|---|---|---|
| `STORE_BACKEND=memory` | firestore | In-memory store, no Firebase and no Google auth config needed. Data is lost on restart. Never use in production. |
| `STORE_LATENCY_MS` | 0 | Fixed delay on each in-memory store call, to imitate a remote database (value is an assumption). |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | Point the LLM calls at the mock (`http://127.0.0.1:8089/api/v1`). |
| `METRICS_LOG=<file>` | off | One JSON line per HTTP request: status, total ms, bytes, and for `/sms` the dedupe, LLM and store times, token counts and outcome. |
| `LLM_TIMEOUT_MS` | 0 (none) | E1: abort the LLM call after this many ms. |
| `LLM_RETRIES`, `LLM_RETRY_BASE_MS` (200), `LLM_RETRY_JITTER=0` | 0 | E1: server-side LLM retries on timeout, network error, 429, 5xx or unusable answer. Exponential backoff with full jitter; `Retry-After` is a floor and jitter is added on top. |
| `SINGLE_FLIGHT=1` | off | E1: concurrent requests for the same SMS share one LLM call (one process only). |
| `CB_FAILURES=N`, `CB_OPEN_MS` (5000), `CB_STALE_GUARD=0` | 0 (off) | E1: circuit breaker, after N failed calls fail fast with 503 + `Retry-After`, then one probe call. `CB_STALE_GUARD=0` reproduces the first flawed version. |
| `STRICT_PARSE=1` | off | E1: a non-JSON LLM body, broken or invalid tool call, or LLM error returns 503 + `Retry-After: 2` (instead of a silent 422 or a 500). |

`API_TOKEN=test` is the static bearer token used by the test stack and by the app's `debug`/`profile` builds
(`EXP_STATIC_TOKEN`, which bypasses Google Sign-In; release builds use an empty value).

## Mock LLM server (`experiments/scripts/mock_llm_server.py`)
Answers `/api/v1/chat/completions` with the ground-truth parse from `experiments/data/*.jsonl`.
Settings (CLI flags at start, or `POST /__config` live): `latency_median_ms` (900), `latency_sigma` (0.35, lognormal),
`error_rate` and `error_status`, `retry_after_s`, `timeout_rate` and `hang_ms`, `drop_rate`, `bad_body_rate`,
`bad_args_rate`, `fail_first_n`, `rate_limit_per_s` (429 above N req/s) and `rate_limit_counts_rejected`. Other endpoints: `GET /__stats`, `POST /__reset[?seed=N]`, `GET /__health`.
`--seed` (default 26) fixes the random draws. Limits: the latency profile is assumed, not measured; it cannot be
fooled by prompt injection; fault order is not deterministic under concurrency.

## Running experiments
| Script | Purpose |
|---|---|
| `replay_dataset.py` | Send the labelled dataset to `/sms` (`--concurrency` or `--rate`, `--repeat`). `--retries N --backoff-ms B` adds a MODELLED phone retry on 5xx/timeouts. Writes records plus a summary with p50/p95/p99. |
| `run_baseline.py`, `aggregate_results.py` | Baseline: 5 conditions x 3 repeats, results in `experiments/results/baseline/`. |
| `run_e1.py`, `aggregate_e1.py` | E1: variants V0/V1/V2 x conditions x modes, results in `experiments/results/e1/`. |
| `run_e1b.py`, `aggregate_e1b.py` | E1 part 2: retries/jitter, single-flight race, circuit breaker; results in `experiments/results/e1b/`. `replay_dataset.py` gained `--dup N` and `--mock-schedule`. |
| `smoke_test_mock_stack.py` | 14 checks of the stack and each fault mode. |

Other scripts by experiment: E2 `e2_session.py`, `analyze_e2.py`, `make_trace.py`; E5 `security_probe.py`, `filter_eval.py`; E6 `bench_e6.py`, `aggregate_e6.py`; E7 `sync_sim.py`, `e7_phone.py`.

Rules: fresh stack per run, at least 3 repeats, one variable at a time, report p95/p99, mock results are relative.

## Phone side (experiment builds: `debug`, `profile`)
- **Pipeline log:** the app logs one line per step of every SMS under the tag `BLK_PIPE` (`received`, `filter`, `enqueued`, `attempt`, `http`, `queued_room`). The id is the first 12 hex of SHA-256(sender+body+received_at), the same value the backend logs as `sms`, so phone and server records join. Release builds log nothing.
- **SMS injection:** `DebugSmsInjector` (registered only in the `debug` and `profile` manifests) feeds an SMS into the real path (filter, WorkManager, `/sms`):
  `adb shell am broadcast -n com.budgetlk.app.exp/com.budgetlk.app.sms.DebugSmsInjector -a com.budgetlk.app.INJECT_SMS --es sender COMBANK --es body_b64 <base64 body> [--es received_at <ISO-8601 with offset>]`
- **Replay and analysis:** `experiments/scripts/inject_dataset_via_adb.py --rate 1 --logcat ../results/phone/run1.logcat` replays the dataset into the phone and saves the log; `parse_pipeline_log.py <logcat> [--server <metrics.jsonl>]` writes a per-SMS CSV and prints queue delay, attempts and end-to-end p50/p95/p99.
- **Server on the laptop:** `with_stack.py --serve`, then set the app's server URL to `http://<laptop Wi-Fi IP>:3000` (Settings).
- **Command-line build:** `gradle --offline :app:assembleDebug` from `mobile_app/` (Gradle 8.6, JDK 17).

## E2 (batching and battery) additions
- **Backend:** `POST /sms/batch` takes `{messages:[{sender,body,received_at}], device_id?}` (max 100) and returns `{results:[{index, code, status}]}` with HTTP 200. Each item uses the same logic as `POST /sms` (duplicate check, LLM call, store); a repeat inside one batch shares the first copy's result.
- **App variants** (experiment builds only, set over adb, release always uses A0): A0 = one WorkManager job and one `POST /sms` per SMS (original). A1 = the SMS goes to the `batch_outbox` table and one flush job per window (or when `max_batch` messages wait) sends one `POST /sms/batch`. Flags `require_unmetered` and `battery_not_low` add WorkManager constraints to A1 (not measured: on Wi-Fi they equal A1).
- **Broadcasts** to `com.budgetlk.app.exp/com.budgetlk.app.sms.DebugSmsInjector`: `com.budgetlk.app.SET_CONFIG` (`variant`, `window_s`, `max_batch`, `max_age_s`, `require_unmetered`, `battery_not_low`) and `com.budgetlk.app.START_TRACE` (`delay_s`, `repeats`, `gap_s`; `repeats 0` cancels).
- **Trace player:** `src/exp/assets/trace.jsonl` (40 messages, Poisson gaps with mean 20 s, 737 s long, seed 26, made by `make_trace.py`; compressed compared with a real day, 14 of 39 gaps are under the 10 s radio tail) is replayed by the phone itself from `setAlarmClock` alarms, so the cable can be unplugged during a run. Not throttled by Doze, like a real SMS arrival.
- **Scripts:** `e2_session.py start|collect` (link check, reset stats, arm trace, then pull logcat and `batterystats` into `experiments/results/e2/<label>/`); `analyze_e2.py <dir>` (requests, radio bursts, staleness, modelled energy with the Week 5 parameters, injection lateness).
- **Network for phone tests:** the laptop's own hotspot (`192.168.137.1`). The router's Wi-Fi lost 15 to 45% of packets in our tests. Run `adb shell ping -c 30 192.168.137.1` first; `e2_session.py start` refuses to run above 2% loss.
- **Same app build for every E2 session** (A0, A1 120 s, A1 300 s); do not install another build between them. The three sessions are finished, so a new build may now be installed.
- **Open the `.exp` app once before each session.** After about a day idle Android puts it in the "rare" standby bucket (`adb shell am get-standby-bucket com.budgetlk.app.exp` returns 40) and WorkManager jobs stay pending until the app is opened (bucket 10).
- Run `adb` by full path (`%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`); it is not on PATH. In Git Bash prefix `MSYS_NO_PATHCONV=1` when passing `/sdcard/...` paths.
- **Build:** the `profile` variant needs `-x lintVitalAnalyzeProfile -x lintVitalReportProfile -x lintVitalProfile` when building offline. Do not build during a measurement run: it slows the laptop that hosts the mock server.

## E5 (security) additions
- **Backend variables:** `RATE_LIMIT_PER_MIN` (default 240), `RATE_LIMIT_SMS_PER_MIN` (120), `MAX_SMS_CHARS` (2000), `MAX_JSON_BYTES` (64kb), `ALLOW_STATIC_TOKEN`. `with_stack.py` sets both rate limits to 0 so replays at 20 req/s are not throttled; to test the limits pass `--backend-env RATE_LIMIT_PER_MIN=240 RATE_LIMIT_SMS_PER_MIN=120`. `NODE_ENV=production` disables the static `API_TOKEN`.
- **Mock:** `override_args` (dict merged into every tool call) and `forge_call` (non-transaction SMS also get this tool call) simulate a manipulated model. Set live with `POST /__config`.
- **Scripts:** `security_probe.py --label X [--prod]` (22 probes, writes `results/e5/X.md`), `filter_eval.py [--rules old|new] [--phone-log <logcat>]` (SMS filter leak and loss on the dataset).

## E6 and tests
- **Backend variables (E6, all off by default):** `PAGINATION_INDEXED=1` (a page reads limit+1 documents), `SUMMARY_AGGREGATE=1` (summary from per-day totals, in-memory store only), `STORE_SEED=N` (fill the in-memory store with N synthetic transactions). In memory mode `/transactions*` responses carry `X-Docs-Read` and `X-Heap-MB`.
- **Scripts:** `bench_e6.py run|verify`, `aggregate_e6.py` (stop any running stack on port 3000 first: the benchmark starts its own).
- **Tests:** `cd backend && npm run build && npm test` (36 tests, see `backend/test/README.md`).

## E7 (offline cache and delta sync)
- **Backend variables:** `DELTA_SYNC=1` (revisions, tombstones, `GET /transactions/changes`; off = original hard delete and no feed), `TOMBSTONE_TTL_DAYS` (30). Feed is implemented for the in-memory store only (Firestore answers 501, and the app then keeps its network-only behaviour).
- **Feed:** `GET /transactions/changes?cursor=<opaque>&limit=<1..500>` returns `{changes:[{op:"upsert",rev,txn}|{op:"delete",rev,id}], next_cursor, has_more}`; 410 `resync_required` means "clear your cache and start again with no cursor"; 404 = feed off.
- **Scripts:** `sync_sim.py bytes|fuzz|conflicts` (reference client against the real server; stop any running stack first, it starts its own), `e7_phone.py run` (phone measurements, after E2).
- **App:** experiment switch `cache` (`SET_CONFIG --es cache false` = original network-only path; always on in release). `E7_PROBE` broadcast (`what=list|summary|sync|state|edit|delete`) times the repository calls. Database version is now 4.
