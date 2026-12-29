# E1 (part 2): server retries with jitter, single-flight, circuit breaker

Every variant starts from V2 (`LLM_TIMEOUT_MS=10000 STRICT_PARSE=1`) and changes one thing. Clients send each message once
(no modelled phone retry), except `race`, where each SMS is sent twice at the same instant. 169 requests/run, 3 repeats,
mock seeds 26-28, in-memory store, assumed latency profile (median 900 ms). Cells: mean (min-max). Reproduce with
`python experiments/scripts/run_e1b.py` then `aggregate_e1b.py`.

| Experiment | Setup | Variants |
|---|---|---|
| storm | provider limit 10 req/s (rejected calls NOT counted), open-loop ~6 req/s | S0 no retries; S1 `LLM_RETRIES=3`, no jitter; S2 same with full jitter |
| storm_hard | as storm, but rejected (429) calls also count toward the limit | S0, S1, S2 |
| burst | 20 clients start at once against the 10 req/s limit | S0, S1, S2 |
| race | no faults, every SMS sent twice at once | D0 baseline; D1 `SINGLE_FLIGHT=1` |
| outage | LLM calls hang from t=5 s to t=20 s, 5 req/s | B0 no breaker; B1 first breaker (flawed, `CB_STALE_GUARD=0`); B2 breaker with stale-result guard |

| experiment | variant | n | stored_pct | failed | llm_calls | rate_limited | wasted_calls | p95_ms | p99_ms | fail_p50_ms | recovery_s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| burst | S0 | 3 | 5.5 (5-6) | 114.3 (114-115) | 169.0 (169-169) | 159.0 (159-159) | 0.0 (0-0) | 893.8 (777-963) | 1425.7 (1355-1473) | 48.2 (48-49) | - |
| burst | S1 | 3 | 89.0 (87-91) | 13.3 (11-16) | 345.0 (341-353) | 194.7 (190-204) | 176.0 (172-184) | 3869.8 (3701-3964) | 4270.2 (4187-4317) | 3052.8 (3052-3054) | - |
| burst | S2 | 3 | 92.6 (91-96) | 9.0 (5-11) | 326.0 (320-329) | 168.7 (165-175) | 157.0 (151-160) | 4343.0 (4172-4517) | 5205.9 (5067-5406) | 3683.9 (3608-3757) | - |
| outage | B0 | 3 | 57.0 (57-57) | 52.0 (52-52) | 169.0 (169-169) | 0.0 (0-0) | 0.0 (0-0) | 10042.0 (10040-10044) | 10047.3 (10044-10051) | 10032.8 (10032-10034) | 0.8 (1-1) |
| outage | B1 | 3 | 15.2 (14-16) | 102.7 (102-104) | 80.3 (79-81) | 0.0 (0-0) | 0.0 (0-0) | 10038.6 (10038-10039) | 10043.5 (10041-10047) | 27.5 (27-28) | 11.8 (12-12) |
| outage | B2 | 3 | 49.6 (49-51) | 61.0 (59-62) | 133.0 (132-135) | 0.0 (0-0) | 0.0 (0-0) | 10041.1 (10039-10044) | 10047.4 (10044-10051) | 10023.1 (10017-10026) | 2.1 (2-2) |
| race | D0 | 3 | 100.0 (100-100) | 0.0 (0-0) | 338.0 (338-338) | 0.0 (0-0) | 169.0 (169-169) | 1573.3 (1493-1682) | 2034.6 (1955-2092) | - | - |
| race | D1 | 3 | 100.0 (100-100) | 0.0 (0-0) | 169.0 (169-169) | 0.0 (0-0) | 0.0 (0-0) | 1616.1 (1582-1654) | 1997.0 (1961-2062) | - | - |
| storm | S0 | 3 | 94.2 (94-94) | 7.0 (7-7) | 169.0 (169-169) | 10.0 (10-10) | 0.0 (0-0) | 1609.2 (1578-1659) | 1992.6 (1954-2052) | 24.5 (21-28) | - |
| storm | S1 | 3 | 100.0 (100-100) | 0.0 (0-0) | 181.0 (181-181) | 12.0 (12-12) | 12.0 (12-12) | 1906.0 (1809-2042) | 2367.1 (2306-2459) | - | - |
| storm | S2 | 3 | 100.0 (100-100) | 0.0 (0-0) | 181.0 (181-181) | 12.0 (12-12) | 12.0 (12-12) | 1970.1 (1894-2066) | 2419.3 (2378-2497) | - | - |
| storm_hard | S0 | 3 | 89.0 (88-89) | 13.3 (13-14) | 169.0 (169-169) | 19.0 (18-20) | 0.0 (0-0) | 1593.1 (1542-1653) | 1981.7 (1929-2047) | 22.2 (20-25) | - |
| storm_hard | S1 | 3 | 75.5 (74-79) | 29.7 (26-32) | 320.0 (308-328) | 186.7 (170-198) | 151.0 (139-159) | 3287.8 (3071-3664) | 4211.1 (4102-4375) | 3060.5 (3058-3062) | - |
| storm_hard | S2 | 3 | 81.5 (79-85) | 22.3 (18-26) | 303.7 (290-318) | 163.0 (144-182) | 134.7 (121-149) | 4191.4 (4112-4348) | 4835.6 (4542-5138) | 3823.5 (3742-3879) | - |

Columns: `stored_pct` = labelled transactions stored; `failed` = real transactions answered 5xx/timeout; `llm_calls` = requests that
reached the mock provider; `rate_limited` = of those, answered 429; `wasted_calls` = provider calls beyond one per distinct SMS;
`fail_p50_ms` = median client wait of failed requests; `recovery_s` = seconds from the outage ending to the first stored transaction.

## Findings
1. **Race (D0 vs D1):** duplicates sent together cause two LLM calls per SMS (338 vs 169). Single-flight removes all 169 wasted calls; stored
   100% and latency unchanged. Limit: it only covers one server process. Several instances need an atomic create in the database.
2. **Retries help when the provider only counts accepted calls (storm):** stored 94.2% -> 100%, +12 provider calls (+7%), p95 1.6 -> 1.9 s.
   Jitter makes no measurable difference at this load.
3. **Retries hurt when rejected calls also count (storm_hard):** stored 89.0% -> 75.5% (no jitter) / 81.5% (jitter), provider calls 169 -> about 320 / 304:
   a retry storm. Jitter softens it (fewer 429s, 186.7 -> 163.0) but does not prevent it. Server retries need a budget or a breaker in that regime.
4. **Synchronised burst:** no retries store 5.5%; retries 89.0% (no jitter) / 92.6% (jitter); jitter cut wasted calls 176 -> 157. The ranges
   (87-91 vs 91-96) are close and n = 3, so treat the jitter gain as small; p95 rose 3.9 -> 4.3 s.
5. **Circuit breaker:** the first version (B1) was flawed: calls started before it opened kept timing out and re-opened it, so stored fell to 15.2%
   (vs 57.0% without a breaker) and recovery took 11.8 s. With the stale-result guard (B2): provider calls 169 -> 133 (-21%), stored 49.6% (-7.4 points
   vs B0, the requests that arrived while it was open and failed fast), recovery 2.1 s (B0: 0.8 s). The median failure still waited about 10 s because
   most outage requests had already hung before the breaker opened.

## Caveats
- Provider rate limiting and the outage are modelled by the mock; the accounting of rejected calls changes the sign of the retry effect (3 vs 4).
- The breaker only opens after 5 calls have each waited the full 10 s timeout, so it protects the provider more than the clients. A shorter timeout
  or a latency-based trigger would help; not tested. B2 clients are not retried here; the real app would queue failed requests, so the lost
  transactions in B2 are not lost in the app. That is not measured.
- Thresholds (5 failures, 5 s open) are single untuned values. n = 3 per cell.
- With all switches off the server matches the baseline (regression check: clean 100% stored, p95 1.59 s; badjson 15 silent losses).
- Logging note: the per-request mock logs (`*.mock.jsonl`) of all runs were first written to the wrong folder (a path bug in the runners, now fixed) and moved here afterwards. The `outage__B0/B1` mock logs contain two appended runs (the first batch and the rerun). No reported number uses these logs: all figures come from the replay summaries and the server logs.
