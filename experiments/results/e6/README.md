# E6: pagination and summary cost vs number of stored transactions

**Question.** `GET /transactions` read every transaction in the date range, sorted and filtered them in memory, then returned one page of 50; `GET /transactions/summary` also read the whole range. Does the cost grow with history size, and can it be made to depend on page size instead?

**Setup.** In-memory store seeded with N synthetic transactions (`STORE_SEED`, 400 days, deterministic), N = 1,000 / 10,000 / 100,000. Four variants, one switch each: V0 baseline, V1 `PAGINATION_INDEXED=1` (a page reads limit+1 documents), V2 `SUMMARY_AGGREGATE=1` (per-day totals), V3 both. Six request types x 100 requests (10 warm-up discarded) x 3 repeats, one request at a time over a keep-alive connection (`bench_e6.py`, `aggregate_e6.py`). Cost proxies: wall time (real CPU time of this server on this laptop), **documents read** (what Firestore bills; header `X-Docs-Read`) and server heap (indicative only, GC makes it noisy).
**Correctness first:** `bench_e6.py verify` (10,000 records) compares all variants on 11 queries, including a walk of the whole history page by page and a summary over a range that does not fall on day boundaries: **identical**. Unit tests (`backend/test/store.test.js`) also check results after a category change and a delete.

## Result at N = 100,000 (median p50 ms / documents read)
| request | V0 baseline | V1 indexed pages | V2 daily totals | V1+V2 |
|---|---|---|---|---|
| first page, last 30 days | 100.6 ms / 7,604 | 1.6 ms / 51 | 115.4 ms / 7,602 | 1.7 ms / 51 |
| first page, all history | 361.8 ms / 100,000 | 1.5 ms / 51 | 373.2 ms / 100,000 | 1.6 ms / 51 |
| deep page (half way) | 381.1 ms / 100,000 | 1.6 ms / 51 | 387.6 ms / 100,000 | 1.6 ms / 51 |
| filtered page (category) | 357.3 ms / 100,000 | 1.8 ms / 51 | 399.9 ms / 100,000 | 1.8 ms / 51 |
| summary, last 30 days | 101.8 ms / 7,604 | 114.2 ms / 7,602 | 1.7 ms / 265 | 1.6 ms / 265 |
| summary, all history | 400.0 ms / 100,000 | 415.6 ms / 100,000 | 2.3 ms / 400 | 2.5 ms / 400 |
Full table (all sizes, p50, p95, docs, heap): `e6_table.md`; raw runs in `raw/`, `raw_fix/`, `raw_v1_daily_loop/`.

## Reading it
- **Baseline cost is linear in the history** (all-history page: 3 ms, 22 ms, 362 ms at 1k, 10k, 100k, and 1,000 / 10,000 / 100,000 documents read). The page size (50) does not matter.
- **Indexed pages are flat:** about 1.5 ms and 51 documents at every size (1,000x fewer reads at 100k). Each switch affects only its own request type (V1 does nothing for summaries, V2 does nothing for lists), as designed.
- **Daily totals make the summary almost flat:** 2 ms at every size; reads fall from 100,000 to 400 (one per day). The 30-day summary still reads about 265 documents at 100k because the first, partial day is read document by document to stay exact; hourly buckets would remove that.
- **For a realistic personal history (about 3,600 a year) the baseline is already tolerable on the server (2 to 22 ms).** The gain is in billed Firestore reads (a dashboard open read the whole month: 726 documents at 10k) and in scalability, not in a user-visible speed-up at today's size.

## Implementation notes and a bug found by measuring
- First version of the aggregate summary looped over every calendar day of the requested range. With the 100-year "all history" test range it took 80 ms although it read only 400 records. Fixed (walk existing days when the range is wider than the number of days stored); the original runs are kept in `raw_v1_daily_loop/`, the summary cases of V2 and V3 were re-run into `raw_fix/`. The list cases of V2/V3 use unchanged code, so their first runs are used.
- A first "verify" run said "identical" while all four variants were talking to one leftover server; a second run showed a seed that depended on the start time. Both were fixed before the numbers above were taken.

## Limits (state in the report)
- In-memory store only; no Firestore was used. Times are this server's CPU time, not Firestore latency; use the document counts for cost reasoning.
- Indexed pages on Firestore are written (`orderBy(received_at).startAfter(cursor).limit(n+1)`, unfiltered pages only) but **not run**. Filtered pages there would need composite indexes (`bank`, `spending_type`, `category` each with `received_at desc`) and keep the old path for now. In the in-memory store a filtered page is charged only for the documents returned, which is what a composite index would cost; the scan itself is real CPU time.
- The aggregate summary exists only for the in-memory store. A Firestore version would keep a `daily_summary/{date}` document updated with `FieldValue.increment` on every save, delete and recategorisation, plus a one-time backfill. Not implemented.
- Synthetic data (uniform over 400 days), one request at a time (no concurrency), laptop not otherwise idle-controlled beyond keeping it free of other work.
