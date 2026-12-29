# E7: offline-first cache, delta sync, tombstones (Week 7)

**Before:** the app had no transaction cache. Every screen called the server, offline showed an error, each open re-fetched the first page, and a delete was a hard delete (a cache would never learn about it).

## E7a: protocol and server (measured, `sync_sim.py`, in-memory store, `DELTA_SYNC=1`)
Design: every write gets a revision; a delete leaves a tombstone kept for `TOMBSTONE_TTL_DAYS` (30); `GET /transactions/changes?cursor=&limit=` returns upserts and delete markers after the cursor (cursor = `<server start id>.<revision>`, opaque to clients); no cursor = full snapshot of live records. `410 resync_required` when the cursor is from another server start, malformed, from the future, or older than the forgotten tombstones. A deleted SMS still counts as "known", so a re-sent copy is not stored again. Client rule: send queued edits first, stop at the first one that fails, then pull; 404 on an edit = the record is gone, drop it; delete wins over a concurrent edit.

**Bytes to bring a cache up to date after k server-side changes** (70% new, 20% recategorised, 10% deleted; `bytes.md`):
| N stored | k | delta (raw / gzip bytes) | full re-download (raw / gzip) | ratio | requests delta / full |
|---|---|---|---|---|---|
| 1,000 | 1 | 694 / 447 | 520,882 / 41,024 | 751x | 1 / 6 |
| 1,000 | 100 | 58,420 / 10,035 | 563,930 / 53,886 | 10x | 1 / 6 |
| 10,000 | 1 | 697 / 449 | 5,222,363 / 427,465 | 7,493x | 1 / 51 |
| 10,000 | 10 | 6,415 / 1,538 | 5,226,711 / 428,929 | 815x | 1 / 51 |
| 10,000 | 100 | 58,591 / 10,071 | 5,265,481 / 442,809 | 90x | 1 / 51 |
Delta cost grows with the number of changes, not with the history. One-time first sync: 0.55 MB (1,000 records) and 5.5 MB (10,000), about 0.4 MB gzip at 10,000. For reference, today's screen load fetches one page of 50 (26 KB) but caches nothing.
**Correctness:** after every run the cache equalled the server. Randomized test (`fuzz`): 60 sequences x 40 operations (create, remote edit, remote delete, offline edit, offline delete, sync at random times): **0 mismatches in 2,400 operations**. Conflict cases (`conflicts`): edit after remote delete, delete vs remote edit, duplicate SMS keeps the user's category, deleted transaction does not return when its SMS is re-sent, cursor older than the forgotten tombstones forces a resync (cache equals server afterwards), malformed and oversized cursors: **6 of 6 pass**. 11 unit tests (`backend/test/delta.test.js`); three deliberately broken versions of the server (edit without a revision, delete without tombstone, no resync for stale cursors) were each caught.

## E7b: the app (written and compiled, NOT yet installed or measured)
Room cache (`txn_cache`, `pending_ops`, `sync_state`, database 3 to 4 with a migration whose SQL was compared with the schema Room generated); `TransactionRepository` serves list and summary from the cache, applies edits and deletes locally and queues them, and `sync()` pushes the queue then pulls the feed. List and dashboard show the cache at once, then sync and reload only if something changed. If the server has no change feed (404/501, e.g. the Firestore deployment) or the experiment switch `cache=false` is set, everything falls back to the old network-only path.
Planned phone measurements (`e7_phone.py`, after E2, USB attached): repository read time for list and summary, cold process, 10 repeats each, network-only vs cache, Wi-Fi on vs off (offline: network-only must fail, cache must answer); then an offline edit and delete, reconnect, and check the server received them.

## Limits (state in the report)
- The change feed exists only for the in-memory store. Firestore design (not run): an `updated_at` field with an id tie-break as cursor, tombstone documents, TTL cleanup.
- The reference client tests the protocol; the Kotlin client's logic is only exercised on the phone (not yet run). In particular the 3-to-4 database migration has not run on a device.
- Bytes are response bodies (raw and gzip-compressed sizes), without HTTP headers or TLS. Server data is synthetic; changes are made through the real endpoints.
- Single user: conflicts are resolved last-writer-wins on the server's order; a delete wins over a concurrent edit.
- Memory-mode revisions restart at 0 when the server restarts; the "server start id" in the cursor makes every old cursor fail safe (resync).
