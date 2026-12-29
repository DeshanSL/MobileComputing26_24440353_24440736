# E1 (part 1): LLM timeout and strict parse

Variants (same code, env switches): V0 baseline; V1 = LLM_TIMEOUT_MS=10000; V2 = V1 + STRICT_PARSE=1.
Modes: noretry = client sends once; retry3 = MODELLED phone retry (up to 3 retries on 5xx/timeout, 1 s x 2^k backoff;
the real app uses a 30 s WorkManager backoff). 169 requests/run (121 labelled transactions), 3 repeats, mock seeds 26-28.
Cells: mean (min-max). `dup_llm` = LLM calls for an SMS already tried, i.e. the cost of retries (the duplicate-check
race itself is NOT exercised: retries here are sequential). Mock latency profile is assumed. Server-side only.

| condition | mode | variant | n | stored_pct | lost_422 | failed | p50_ms | p95_ms | p99_ms | attempts | llm_calls | dup_llm |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| badjson | noretry | V0 | 3 | 89.0 (87-91) | 13.3 (11-16) | 0.0 (0-0) | 948.9 (916-967) | 1607.5 (1571-1646) | 1993.4 (1962-2055) | 169.0 (169-169) | 169.0 (169-169) | 0.0 (0-0) |
| badjson | noretry | V1 | 3 | 89.8 (88-91) | 12.3 (11-15) | 0.0 (0-0) | 940.5 (901-961) | 1612.7 (1572-1655) | 1992.4 (1956-2052) | 169.0 (169-169) | 169.0 (169-169) | 0.0 (0-0) |
| badjson | noretry | V2 | 3 | 89.0 (88-90) | 0.0 (0-0) | 13.3 (12-15) | 944.6 (918-958) | 1605.7 (1567-1648) | 1990.7 (1956-2052) | 169.0 (169-169) | 169.0 (169-169) | 0.0 (0-0) |
| badjson | retry3 | V0 | 3 | 89.0 (88-90) | 13.3 (12-15) | 0.0 (0-0) | 948.3 (912-970) | 1607.5 (1570-1645) | 1999.6 (1962-2064) | 169.0 (169-169) | 169.0 (169-169) | 0.0 (0-0) |
| badjson | retry3 | V1 | 3 | 89.0 (87-91) | 13.3 (11-16) | 0.0 (0-0) | 950.2 (916-974) | 1610.6 (1575-1643) | 1989.7 (1956-2051) | 169.0 (169-169) | 169.0 (169-169) | 0.0 (0-0) |
| badjson | retry3 | V2 | 3 | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 974.9 (946-996) | 2892.6 (2710-3148) | 4457.8 (3383-6003) | 185.7 (182-190) | 185.7 (182-190) | 16.7 (13-21) |
| clean | retry3 | V0 | 3 | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 945.1 (920-962) | 1609.5 (1570-1652) | 1987.4 (1951-2054) | 169.0 (169-169) | 169.0 (169-169) | 0.0 (0-0) |
| clean | retry3 | V1 | 3 | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 949.3 (915-972) | 1615.8 (1578-1665) | 1993.4 (1956-2056) | 169.0 (169-169) | 169.0 (169-169) | 0.0 (0-0) |
| clean | retry3 | V2 | 3 | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 949.4 (914-972) | 1614.2 (1580-1656) | 1994.1 (1962-2057) | 169.0 (169-169) | 169.0 (169-169) | 0.0 (0-0) |
| error10 | retry3 | V0 | 3 | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 978.5 (959-1000) | 2908.3 (2846-2944) | 4632.4 (3900-5987) | 187.0 (185-189) | 187.0 (185-189) | 18.0 (16-20) |
| error10 | retry3 | V1 | 3 | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 975.8 (953-1002) | 2878.8 (2808-2948) | 4547.0 (3875-5747) | 187.0 (185-189) | 187.0 (185-189) | 18.0 (16-20) |
| error10 | retry3 | V2 | 3 | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 976.1 (956-994) | 2872.6 (2805-2935) | 4623.6 (3892-5973) | 187.0 (185-189) | 187.0 (185-189) | 18.0 (16-20) |
| hang | noretry | V0 | 3 | 95.9 (93-98) | 0.0 (0-0) | 5.0 (3-9) | 963.8 (920-992) | 11349.4 (1996-30008) | 30028.9 (30022-30034) | 169.0 (169-169) | 169.0 (169-169) | 0.0 (0-0) |
| hang | noretry | V1 | 3 | 95.6 (93-97) | 0.0 (0-0) | 5.3 (4-8) | 965.7 (923-990) | 4680.6 (1983-10013) | 10025.9 (10019-10030) | 169.0 (169-169) | 169.0 (169-169) | 0.0 (0-0) |
| hang | noretry | V2 | 3 | 95.9 (93-98) | 0.0 (0-0) | 5.0 (3-8) | 967.2 (922-998) | 4682.5 (1981-10017) | 10025.8 (10022-10031) | 169.0 (169-169) | 169.0 (169-169) | 0.0 (0-0) |
| hang | retry3 | V0 | 3 | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 961.6 (926-994) | 11972.9 (1982-31894) | 32154.5 (32011-32405) | 178.0 (175-182) | 178.0 (175-182) | 9.0 (6-13) |
| hang | retry3 | V1 | 3 | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 959.8 (922-994) | 5189.8 (1960-11566) | 15968.9 (11994-23803) | 178.0 (175-182) | 178.0 (175-182) | 9.0 (6-13) |
| hang | retry3 | V2 | 3 | 100.0 (100-100) | 0.0 (0-0) | 0.0 (0-0) | 960.9 (927-994) | 3913.0 (1993-7704) | 16051.0 (12020-23905) | 178.0 (175-182) | 178.0 (175-182) | 9.0 (6-13) |

## Findings
1. **Strict parse (V2) removes the silent loss.** badjson/noretry: 13.3 real transactions silently dropped (422) in V0/V1 become 13.3 visible 503s in V2.
   badjson/retry3: stored 89.0% (V0, V1) -> 100% (V2). Cost: +16.7 LLM calls per 169 (about +10%) and p95 1.6 s -> 2.9 s, p99 2.0 s -> 4.5 s.
2. **Timeout (V1) bounds latency, not success.** hang/noretry: p99 30.0 s -> 10.0 s; hang/retry3 p99 32.2 s -> 16.0 s, p95 12.0 s -> 5.2 s.
   Stored % is unchanged without retries (95.6-95.9%): a hung call still fails, it just fails sooner.
3. **No effect where there is nothing to fix.** clean: V0, V1 and V2 are indistinguishable (p95 1.61 s); error10/retry3: identical across variants.
4. **Modelled phone retries already recover plain LLM errors.** error10/retry3 stores 100% in all variants (V0 returns 500, which the app retries), at +18 LLM calls.
   The retry benefit shown for V2 is specific to unusable LLM output, which V0 hid behind a 422.

## Caveats
- hang p95 varies widely between runs (about 2-30 s): only ~5% of calls hang. Use p99 and the timeout count.
- The 10 s timeout is a single value, not tuned. A shorter one risks cutting slow but valid calls (the mock tail goes to about 2 s, a real provider's tail is unknown).
- Retry parameters are scaled down from the app's, so latency under retries is indicative of shape, not absolute.
- Retry storms, jitter, Retry-After handling, the circuit breaker and the duplicate-check race are NOT tested yet (next E1 steps).
