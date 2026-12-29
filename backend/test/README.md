# Backend unit tests (E9)
Run: `npm run build && npm test` (Node's built-in test runner, no extra packages). 36 tests, about 1 s.
- `sanitize.test.js`: the model's answer is untrusted (grounding check, caps, allowed categories, request-owned fields).
- `security.test.js`: rate limiter (limit, per client, off switch, batch cost) and constant-time comparison.
- `resilience.test.js`: retries, Retry-After floor, circuit breaker (open, fail fast, probe, stale-result guard), single flight.
- `delta.test.js`: E7 change feed (snapshot, deltas, tombstones, collapsing, resync cases, deleted SMS stays known).
- `store.test.js`: indexed pages and daily totals give the same answers as the original code, and stay correct after updates and deletes.
Mutation check (break the compiled code, tests must fail): grounding check removed, delete not updating daily totals, stale guard removed: all three caught.
Line coverage of the modules under test: resilience 97%, security 81%, llm 69% (the HTTP call to the model is not exercised), store 50% (the Firestore branches are not run).
Not covered: routes (see `experiments/scripts/security_probe.py`), the Android app (no JUnit in the offline cache; `filter_eval.py` covers the SMS filter).
