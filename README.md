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
| `docs/` | Design docs (`docs/design/`), setup and limitations, experiment plans |

## Status
- [x] 0.1 Repository structure
- [~] 0.2 Test setup and limitations (`docs/setup-and-limitations.md`, fill the TODOs)
- [~] 0.3 Labelled SMS dataset (synthetic done; real set needs your phone, see `experiments/data/README.md`)
- [x] 0.4 Mock LLM and fault injection (`experiments/scripts/mock_llm_server.py`)
- [~] 0.5 Instrumentation: server side done, Android side todo
- [ ] 0.6+ see `docs/experiment-plan.md`

## Secrets
`mobile_app/app/google-services.json` and `backend/.env` are needed locally but are git-ignored.
Copy `backend/.env.example` to `backend/.env` and fill it in.
The Gradle wrapper jar is not committed; open `mobile_app/` in Android Studio to regenerate it.

## Origin
The code started from an earlier personal project (`budgetlk`). Development history for this
course project starts in this repository.
