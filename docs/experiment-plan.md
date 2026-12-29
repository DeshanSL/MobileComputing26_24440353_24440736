# Experiment plan

Method for every item: **baseline, change one thing, re-measure, compare and analyse, save evidence**
in `experiments/results/<id>/` (script, raw data, chart, short notes).

## Phase 0: Foundations
| ID | Task | Code change | Status |
|---|---|---|---|
| 0.1 | Repository structure | restructure only | done (first commit pushed; later work not committed yet) |
| 0.2 | Test setup and limitations | no | mostly filled (`setup-and-limitations.md`); carrier, router and real-LLM details open |
| 0.3 | Labelled SMS dataset | no (data and scripts) | in progress (`experiments/data/`) |
| 0.4 | Mock LLM / fault-injection server | yes | done (`experiments/scripts/mock_llm_server.py`, `with_stack.py`, smoke test passes) |
| 0.5 | Instrumentation and debug entry point for SMS injection | yes | done (`backend/src/metrics.ts`, `replay_dataset.py`; app `PipelineLog.kt` incl. on-device log file, `DebugSmsInjector.kt`, `inject_dataset_via_adb.py`, `parse_pipeline_log.py`); run on the phone |
| 0.6 | Baseline run of the current system | no | done (`experiments/results/baseline/`, `run_baseline.py`) |

## Phase 1: Experiments
| ID | Lecture | Change | Main measures and status |
|---|---|---|---|
| E1 | 4 | LLM timeout, retry jitter and Retry-After, duplicate-check race, circuit breaker | success rate, mean/p95 latency, attempts, duplicate LLM calls. **Status: done. Part 1 (timeout, strict parse): `results/e1/`. Part 2 (retries with jitter, single-flight, circuit breaker): `results/e1b/`.**|
| E2 | 5, 3, 1, 11 | Batching, outbox-first, Wi-Fi-preferred, battery-aware | bursts, bytes, modelled and measured energy, staleness, Doze delay. **Status: DONE 2026-12-30. Three unplugged sessions (A0, A1 120 s, A1 300 s, one build, 3 repeats each) in `results/e2/`: requests about 41 to 4 per repeat, modelled energy -91%, charge counter 28.1 / 16.1 / 8.0 mAh, but staleness median about 200 s for a 120 s window (Doze defers the flush job).** Wi-Fi-only and battery-not-low flags exist but are not measured. |
| E3 | 10 | Parsing tiers: regex, on-device model with cloud fallback, cloud LLM | accuracy, p50/p95, size/memory, share leaving phone, cost, energy, break-even. **Status: not started; needs the real labelled SMS set and the Week 12 design.** |
| E4 | 9, 8 | Redaction before sending | accuracy vs exposure. **Status: not started (same dependency as E3).** |
| E5 | 9 | Security hardening and tests | before/after checklist, filter leak and loss rates, spoof and injection tests (no ZAP, by decision). **Status: done, `results/e5/`.** |
| E6 | 7, 4 | Real indexed pagination and summary | latency and memory vs record count. **Status: done in memory, `results/e6/`.** |
| E7 | 7 | Offline-first cache, delta sync, tombstones | offline availability, load time, bytes, conflicts. **Status: E7a (server change feed, tombstones, reference-client tests) done and measured, `results/e7/`; E7b (Room cache and pending queue in the app) installed and measured on the phone 2026-12-30: list 7 ms cached vs 44 ms network, works offline, offline edit/delete reach the server after reconnect.** |
| E8 | 2, 3 | Degraded and switching networks (conditions only) | RTT, throughput, loss, handover effects. **Status: not started; needs the phone and a loss/bandwidth tool (not chosen).** |
| E9 | 6 | Unit and UI tests, dashboard frame timing | coverage, frame times. **Backend unit tests done: 36 pass, mutation-checked (`backend/test/`). Android unit/UI tests need a JUnit dependency (approval needed); frame timing pending, best before and after U1.** |

Must do: 0.x, E1, E2, E5, E3+E4. Stretch: E6, E9, E7. Dropped: MQTT vs HTTP, location context.

## Reports and submission
R1 report (draft: `docs/report-draft.md`), R2 demo video (unlisted), R3 slides, R4 `project_info.txt` and tag `v1.0-final`.

## Decisions taken
- **Mock LLM and in-memory store only.** The real LLM, OpenRouter key and Firestore are not used without approval; server results are relative comparisons (assumed latency profile).
- **`.exp` app id suffix** (`com.budgetlk.app.exp`) so experiment builds install beside the real app; measurements use `profile` builds, never debug.
- **Phone network:** the laptop's own Windows hotspot (`192.168.137.1`); the router Wi-Fi lost 15 to 45% of packets. USB debugging (wireless debugging kept disconnecting); battery sessions are unplugged and driven by the on-device trace player.
- **E2 uses one app build for all three sessions**; no new build is installed until they are finished.
- **E5 without OWASP ZAP** and without new packages (own rate limiter).
- **Week 12 slides** are in the collection; on-device ML (E3) waits for real labelled data.
- Nothing after the first push is committed; committing needs a feature branch and confirmation of branch, files and message.

## Open decisions
- Student IDs for the repository name.
- Work split between the two members (by area, both must understand everything).
- Deadline and report format (not given in the spec); partner is writing the report from `docs/report-draft.md`.
- Whether to add `docs/security.md` (threat model from the E5 probes).
- Whether to add JUnit for Android unit tests.

## UI work (decided, scheduled after E2)
| ID | Task | Notes |
|---|---|---|
| U1  (CANCELLED 2026-12-29) | Light redesign of the dashboard and transaction list, with budgets | Inspired by the layout ideas of kiwi-money.com (budget card with "left to spend", per-category bars, day-grouped transactions, sync status line, status labels On track / Going low / Fully spent / Over budget). Own colours, wording and assets; no copying of branding or text. |
| U1a  (CANCELLED 2026-12-29) | Backend: budget limit per category plus a summary endpoint | Ties to E6 (indexed pagination and summary); measure it if done. |
| Out of scope | Subscriptions, investments, bill scanning, promos, leaderboards | No course link. |

Start only after E2 is measured and the app is confirmed to run on the phone. Touches many Android files: plan first, then confirm.
