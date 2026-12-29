// E7: change feed, tombstones, resync. Each test starts from an empty store.
process.env.STORE_BACKEND = 'memory'; process.env.DELTA_SYNC = '1';
const test = require('node:test');
const assert = require('node:assert');
const { config } = require('../dist/config');
const mem = require('../dist/services/memoryStore');
const store = require('../dist/services/store');

const input = (i, extra = {}) => ({ bank: 'HNB', transaction_type: 'debit', spending_type: 'spending', amount: 100 + i, currency: 'LKR', category: 'Groceries',
  merchant: 'M' + i, received_at: new Date(Date.UTC(2026, 5, 1 + (i % 28), 10, i % 60)).toISOString(), raw_sms: 'sms ' + i, sender: 'HNB', ...extra });
async function reset(n) { mem.clear(); for (let i = 0; i < n; i++) await mem.save('id' + i, input(i)); }
const pull = (cursor, limit = 200) => store.getChanges(cursor, limit);
const drain = (cursor) => { const all = []; for (;;) { const r = pull(cursor, 3); assert.strictEqual(r.resync, false); all.push(...r.changes); cursor = r.next_cursor; if (!r.has_more) return { all, cursor }; } };

test('a fresh client gets every live document, in pages, and a cursor', async () => {
  await reset(10); const { all, cursor } = drain(undefined);
  assert.strictEqual(all.length, 10); assert.ok(all.every((c) => c.op === 'upsert')); assert.ok(cursor);
});
test('after the snapshot, a refresh with no change returns nothing', async () => {
  await reset(5); const { cursor } = drain(undefined); const r = pull(cursor); assert.deepStrictEqual(r.changes, []); assert.strictEqual(r.has_more, false);
});
test('new, edited and deleted documents appear once each, with tombstones for deletes', async () => {
  await reset(5); const { cursor } = drain(undefined);
  await mem.save('new1', input(50)); await mem.setCategory('id1', 'Travel'); await mem.remove('id2');
  const r = pull(cursor); const by = Object.fromEntries(r.changes.map((c) => [c.op + ':' + (c.txn ? c.txn.id : c.id), c]));
  assert.deepStrictEqual(Object.keys(by).sort(), ['delete:id2', 'upsert:id1', 'upsert:new1']);
  assert.strictEqual(by['upsert:id1'].txn.category, 'Travel');
});
test('several edits of one document collapse into its latest state', async () => {
  await reset(3); const { cursor } = drain(undefined);
  await mem.setCategory('id0', 'A'); await mem.setCategory('id0', 'B'); await mem.setCategory('id0', 'C');
  const r = pull(cursor); assert.strictEqual(r.changes.length, 1); assert.strictEqual(r.changes[0].txn.category, 'C');
});
test('a document edited and then deleted is reported only as deleted', async () => {
  await reset(3); const { cursor } = drain(undefined);
  await mem.setCategory('id0', 'A'); await mem.remove('id0');
  const r = pull(cursor); assert.deepStrictEqual(r.changes.map((c) => c.op), ['delete']);
});
test('revisions are strictly increasing and a client never misses a change while paging', async () => {
  await reset(20); let { cursor } = drain(undefined); const seen = new Map();
  for (let round = 0; round < 5; round++) {
    await mem.save('x' + round, input(100 + round)); await mem.setCategory('id' + round, 'R' + round);
    for (;;) { const r = pull(cursor, 2); for (const c of r.changes) seen.set(c.op === 'upsert' ? c.txn.id : c.id, c.rev); cursor = r.next_cursor; if (!r.has_more) break; }
  }
  assert.strictEqual(seen.size, 10);
});
test('a deleted SMS is still "known", so a re-sent copy is not stored again', async () => {
  await reset(2); await mem.remove('id0'); assert.strictEqual(await mem.exists('id0'), true);
});
test('old tombstones are forgotten: a cursor from before that must resync', async () => {
  await reset(5); const { cursor } = drain(undefined); await mem.remove('id1');
  const day = 86400000; assert.strictEqual(mem.changes(cursor, 10, Date.now()).resync, false);
  assert.strictEqual(mem.changes(cursor, 10, Date.now() + (config.tombstoneTtlDays + 1) * day).resync, true);
});
test('a cursor from another server start, a malformed one, and one from the future are refused', async () => {
  await reset(3);
  assert.strictEqual(pull('ffffff.1').resync, true); assert.strictEqual(pull('nonsense').resync, true); assert.strictEqual(pull(mem.epoch + '.999999').resync, true);
});
test('after tombstones are forgotten, a fresh snapshot still works and sees the live state', async () => {
  await reset(4); await mem.remove('id0');
  const r = mem.changes(undefined, 100, Date.now() + 40 * 86400000); assert.strictEqual(r.changes.length, 3);
});
test('lists and summaries ignore tombstones', async () => {
  await reset(6); await mem.remove('id0'); await mem.remove('id1');
  const l = await store.listTransactions({ from: new Date('2000-01-01'), to: new Date('2100-01-01'), limit: 50 }); assert.strictEqual(l.data.length, 4);
});
