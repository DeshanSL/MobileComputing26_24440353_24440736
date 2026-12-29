# MobileComputing26_ID1_ID2

MCS4302 Mobile Computing group project (rename this folder/repo to
`MobileComputing26_<StudentID1>_<StudentID2>` before registering it).

**Project:** budgetlk - an Android app that reads Sri Lankan bank SMS alerts on the
user's own phone, filters out OTPs on the device, and builds a unified spending ledger
using an LLM parser on a backend.

**Research focus (to be confirmed):** where should SMS parsing run (device, edge, cloud),
and what does each choice cost in accuracy, latency, battery and privacy?

## Layout
| Path | Contents |
|---|---|
| `mobile_app/` | Android app (Kotlin, Jetpack Compose, WorkManager, Room, Hilt) |
| `backend/` | Node/TypeScript server (Express, OpenRouter LLM, Firestore) |
| `experiments/scripts/` | Test harnesses, dataset tools, analysis scripts |
| `experiments/data/` | Labelled SMS dataset and other inputs |
| `experiments/results/` | Raw measurements, charts, notes per experiment |
| `docs/` | Design docs (`docs/design/`, original spec plus a "changes since" note in each), setup and limitations, experiment plan, mock stack and switches |
| `docs/report-draft.md` | Detailed report draft with all results so far and the list of pending measurements (hand this to the report writer) |

## Status
- [x] 0.1 Repository structure
- [~] 0.2 Test setup and limitations (`docs/setup-and-limitations.md`; device and laptop filled in, carrier/router/real-LLM items still open)
- [x] Mock stack, env switches and experiment scripts documented in `docs/mock-stack.md`
- [~] 0.3 Labelled SMS dataset (synthetic done; real set needs your phone, see `experiments/data/README.md`)
- [x] 0.4 Mock LLM and fault injection (`experiments/scripts/mock_llm_server.py`)
- [x] 0.5 Instrumentation: server metrics log, app `BLK_PIPE` log (also written to a file on the phone), adb SMS injection; run on the phone
- [x] 0.6 Baseline run (`experiments/results/baseline/`)
- [x] E1 resilience (`experiments/results/e1/`, `e1b/`)
- [x] E2 (batching, battery): three unplugged sessions done, results in `experiments/results/e2/README.md`
- [x] E5 security hardening: 4 of 22 probes secure before, 22 of 22 after (`experiments/results/e5/`); app-side filter and network config changes are in the source but not yet installed on the phone
- [x] E6 pagination and summary: reads per page 100,000 to 51 and summary 400 ms to 2 ms at 100k records (`experiments/results/e6/`); Firestore path written, not run
- [x] E9 (backend part) 36 unit tests, mutation-checked (`backend/test/`); UI tests and frame timing still to do
- [x] E7a delta sync: refresh bytes 5.2 MB to 6 KB at 10k records, 0 mismatches in 2,400 random operations, 6/6 conflict cases (`experiments/results/e7/`)
- [x] E7b app cache on the phone: list 7 ms cached vs 44 ms network, works offline, offline edits sync on reconnect (`experiments/results/e7/phone/`, `experiments/scripts/e7_phone.py`)
- [ ] E3, E4 (need real labelled SMS and Week 12 design), E8 (network conditions); the U1 UI redesign was cancelled: see `docs/experiment-plan.md`
- [ ] Report: `docs/report-draft.md` (draft, pending measurements listed in its section 11)

## Secrets
`mobile_app/app/google-services.json` and `backend/.env` are needed locally but are git-ignored.
Copy `backend/.env.example` to `backend/.env` and fill it in.
The Gradle wrapper jar is not committed; open `mobile_app/` in Android Studio to regenerate it.

## Origin
The code started from an earlier personal project (`budgetlk`). Development history for this
course project starts in this repository.
