# Experiment plan

Method for every item: **baseline, change one thing, re-measure, compare and analyse, save evidence**
in `experiments/results/<id>/` (script, raw data, chart, short notes).

## Phase 0: Foundations
| ID | Task | Code change | Status |
|---|---|---|---|
| 0.1 | Repository structure | restructure only | done (local, not committed) |
| 0.2 | Test setup and limitations | no | draft (`setup-and-limitations.md`) |
| 0.3 | Labelled SMS dataset | no (data and scripts) | in progress (`experiments/data/`) |
| 0.4 | Mock LLM / fault-injection server | yes | done (`experiments/scripts/mock_llm_server.py`, `with_stack.py`, smoke test passes) |
| 0.5 | Instrumentation and debug entry point for SMS injection | yes | server side done (`backend/src/metrics.ts`, `experiments/scripts/replay_dataset.py`); Android side (app logs, debug SMS injection) todo |
| 0.6 | Baseline run of the current system | no | todo |

## Phase 1: Experiments
| ID | Lecture | Change | Main measures |
|---|---|---|---|
| E1 | 4 | LLM timeout, retry jitter and Retry-After, duplicate-check race, circuit breaker | success rate, mean/p95 latency, attempts, duplicate LLM calls |
| E2 | 5, 3, 1, 11 | Batching, outbox-first, Wi-Fi-preferred, battery-aware | bursts/day, bytes, modelled and measured energy, staleness, Doze delay |
| E3 | 10 | Parsing tiers: regex, on-device model with cloud fallback, cloud LLM | accuracy, p50/p95, size/memory, share leaving phone, cost, energy, break-even |
| E4 | 9, 8 | Redaction before sending | accuracy vs exposure |
| E5 | 9 | Security hardening and tests | before/after checklist, filter leak and loss rates, ZAP, spoof and injection tests |
| E6 | 7, 4 | Real indexed pagination and summary | latency and memory vs record count |
| E7 | 7 | Offline-first cache, delta sync, tombstones | offline availability, load time, bytes, conflicts |
| E8 | 2, 3 | Degraded and switching networks (conditions only) | RTT, throughput, loss, handover effects |
| E9 | 6 | Unit and UI tests, dashboard frame timing | coverage, frame times |

Must do: 0.x, E1, E2, E5, E3+E4. Stretch: E6, E9, E7. Dropped: MQTT vs HTTP, location context.

## Reports and submission
R1 report, R2 demo video (unlisted), R3 slides, R4 `project_info.txt` and tag `v1.0-final`.

## Open decisions
- Student IDs for the repository name.
- Work split between the two members (by area, both must understand everything).
- Deadline and report format (not given in the spec).
- Week 12 slides (on-device ML) needed before E3.
