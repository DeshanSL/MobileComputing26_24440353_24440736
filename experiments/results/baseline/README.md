# Baseline (task 0.6): unchanged server, mock LLM, in-memory store

Run: `python experiments/scripts/run_baseline.py --repeats 3`, then `aggregate_results.py`.
169 requests per run (the labelled synthetic set minus 6 ambiguous rows; 121 labelled transactions),
3 repeats per condition, fresh stack per run, mock seed 26/27/28, no client retries.
Cells are mean (min-max) over the 3 runs. Mock latency profile is ASSUMED (lognormal, median 900 ms, sigma 0.35).

| condition (n runs) | ok_pct | txn_stored_pct | txn_silently_lost | txn_failed | p50_ms | p95_ms | p99_ms | llm_calls | duplicate_llm_calls | server_aborted |
|---|---|---|---|---|---|---|---|---|---|---|
| badjson (3) | 100.0 (100-100) | 89.0 (87-91) | 13.3 (11-16) | 0.0 (0-0) | 941.6 (914-956) | 1607.0 (1569-1646) | 1991.9 (1956-2061) | 169.0 (169-169) | 0.0 (0-0) | 0.0 (0-0) |
| burst (3) | 100.0 (100-100) | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 949.5 (923-966) | 1638.4 (1590-1670) | 2001.7 (1970-2064) | 169.0 (169-169) | 0.0 (0-0) | 0.0 (0-0) |
| clean (3) | 100.0 (100-100) | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 944.3 (907-963) | 1608.7 (1576-1645) | 1991.2 (1958-2053) | 169.0 (169-169) | 0.0 (0-0) | 0.0 (0-0) |
| error10 (3) | 90.1 (89-91) | 89.5 (88-91) | 0.0 (0-0) | 12.7 (11-14) | 948.4 (916-967) | 1609.4 (1574-1652) | 1989.9 (1951-2056) | 169.0 (169-169) | 0.0 (0-0) | 0.0 (0-0) |
| hang (3) | 94.9 (93-96) | 95.6 (93-97) | 0.0 (0-0) | 5.3 (4-8) | 964.8 (918-1002) | 11349.4 (1996-30008) | 30019.2 (30014-30029) | 169.0 (169-169) | 0.0 (0-0) | 8.7 (6-12) |

Conditions: see `conditions.json`. Columns: `ok_pct` = share of requests answered 200/201/422 (a 422 counts as
"handled" even if a real transaction was wrongly dropped, so use `txn_stored_pct` for success); `txn_stored_pct` =
labelled transactions actually stored; `txn_silently_lost` = real transactions answered 422; `txn_failed` = real
transactions answered 5xx or timed out; `llm_calls` = requests reaching the mock; `server_aborted` = requests the
client abandoned before the server answered.

## What the baseline shows
- badjson: ~11% of real transactions (11-16 of 121) are lost silently with a 422; the phone treats 422 as success, so no retry.
- error10: ~10% of real transactions fail with 500 (12.7 of 121) with no server-side retry (the phone's WorkManager retry is not part of this server-only baseline).
- hang: with no server timeout, 4-8 real transactions per run hang until the client's 30 s limit; p99 = 30 s; the server keeps working on abandoned requests (server_aborted 6-12).
- burst (20 req/s): same latency as clean. The mock has no capacity limit or rate limiting, so this condition does NOT show server or provider saturation.
- No duplicate LLM calls in any run: this baseline has no retries, so the duplicate-check race is not exercised yet (E1 needs concurrent retries to expose it).

## Caveats
- p95 of `hang` is unstable (2.0-30 s across runs): only ~5% of requests hang, so p95 sits on the boundary. Report p99 and the count of timeouts.
- n = 3 runs per condition: the min-max is indicative, not a confidence interval.
- Server-side only. Nothing here measures the phone, radio, battery or the real LLM/Firestore.
