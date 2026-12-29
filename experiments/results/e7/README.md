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

## E7b: the app (installed and measured on the phone, 2026-12-30)
Room cache (`txn_cache`, `pending_ops`, `sync_state`, database 3 to 4 with a migration whose SQL was compared with the schema Room generated); `TransactionRepository` serves list and summary from the cache, applies edits and deletes locally and queues them, and `sync()` pushes the queue then pulls the feed. List and dashboard show the cache at once, then sync and reload only if something changed. If the server has no change feed (404/501, e.g. the Firestore deployment) or the experiment switch `cache=false` is set, everything falls back to the old network-only path.
Phone results (`phone/e7_phone.json`, `phone/e7_phone.md`, `phone/_run.log`), 10 repeats per cell:

| network | read path | screen call | ok / runs | p50 ms | p95 ms | served from |
|---|---|---|---|---|---|---|
| online | network only | list | 10 / 10 | 44 | 183 | network |
| online | network only | summary | 10 / 10 | 30 | 43 | network |
| online | cache | list | 10 / 10 | 7 | 10 | cache |
| online | cache | summary | 10 / 10 | 8 | 63 | cache |
| offline | network only | list | **0 / 10** | - | - | - |
| offline | network only | summary | **0 / 10** | - | - | - |
| offline | cache | list | 10 / 10 | 8 | 14 | cache |
| offline | cache | summary | 10 / 10 | 8 | 11 | cache |

Each call is a fresh process (force-stop, then a probe broadcast times the repository call that the screen makes, without rendering). Server: 2,000 seeded records, mock LLM, hotspot link; phone Wi-Fi switched off for the offline rows.

- **Offline edit and delete:** with Wi-Fi off, the edit was applied locally in 5 ms (queue length 1) and the delete in 4 ms (queue length 2). After Wi-Fi came back, one sync emptied the queue (0 pending); the server then showed the new category on the edited record and no longer held the deleted one.
- **Database migration 3 to 4:** the new build was installed over the existing app data (`adb install -r`); the app started and answered all probes with no crash or Room error. The test does not prove that old rows survived (the old database held no cached transactions), only that the migration runs on a real device.

## Limits (state in the report)
- The change feed exists only for the in-memory store. Firestore design (not run): an `updated_at` field with an id tie-break as cursor, tombstone documents, TTL cleanup.
- Phone numbers are repository-call times (no rendering) on one phone and one hotspot link with a mock LLM and 2,000 records; relative, not absolute. Read time is small in both cases because the server is on the same LAN; on a slow or lossy network the network-only path would be slower while the cache path would not change. n = 10 per cell. The edit test did not record the original category of the edited record, so the proof for the edit rests on the queue length going 1 to 0 and the delete being absent from the server.
- Bytes are response bodies (raw and gzip-compressed sizes), without HTTP headers or TLS. Server data is synthetic; changes are made through the real endpoints.
- Single user: conflicts are resolved last-writer-wins on the server's order; a delete wins over a concurrent edit.
- Memory-mode revisions restart at 0 when the server restarts; the "server start id" in the cursor makes every old cursor fail safe (resync).
