// E6/E9: the indexed page and the aggregate summary must give the same answers as the original full-range code.
process.env.STORE_BACKEND = 'memory'; process.env.STORE_SEED = '3000';
const test = require('node:test');
const assert = require('node:assert');
const { config } = require('../dist/config');
const store = require('../dist/services/store');

const ALL = { from: new Date('2000-01-01'), to: new Date('2100-01-01') };
const setMode = (on) => { config.paginationIndexed = on; config.summaryAggregate = on; };
async function walk(on, extra = {}) {
  setMode(on); const ids = []; let cursor;
  for (;;) { const r = await store.listTransactions({ ...ALL, limit: 137, cursor, ...extra }); ids.push(...r.data.map((d) => d.id)); if (!r.next_cursor) return ids; cursor = r.next_cursor; }
}
const norm = (s) => ({ total: Math.round(s.total_spending * 100) / 100,
  cat: Object.fromEntries(s.by_category.map((x) => [x.category, Math.round(x.amount * 100) / 100])), bank: Object.fromEntries(s.by_bank.map((x) => [x.bank, Math.round(x.amount * 100) / 100])) });

test('walking every page gives the same ids in the same order', async () => {
  const a = await walk(false), b = await walk(true);
  assert.strictEqual(a.length, 3000); assert.deepStrictEqual(b, a);
});
test('filtered walks match (category, bank, spending type)', async () => {
  for (const f of [{ category: 'groceries' }, { bank: 'HNB' }, { spending_type: 'incoming' }]) assert.deepStrictEqual(await walk(true, f), await walk(false, f));
});
test('a page reads limit+1 documents instead of the whole range', async () => {
  setMode(true); const s1 = { docs_read: 0 }; await store.listTransactions({ ...ALL, limit: 50 }, s1); assert.strictEqual(s1.docs_read, 51);
  setMode(false); const s0 = { docs_read: 0 }; await store.listTransactions({ ...ALL, limit: 50 }, s0); assert.strictEqual(s0.docs_read, 3000);
});
test('summaries match for day-aligned and arbitrary ranges', async () => {
  const ranges = [ALL, { from: new Date('2026-03-05T13:17:00Z'), to: new Date('2026-08-19T06:41:30.250Z') },
    { from: new Date('2026-06-01T00:00:00Z'), to: new Date('2026-06-30T23:59:59.999Z') }, { from: new Date('2026-06-10T08:00:00Z'), to: new Date('2026-06-10T20:00:00Z') }];
  for (const r of ranges) { setMode(false); const a = await store.getSummary(r.from, r.to); setMode(true); const b = await store.getSummary(r.from, r.to); assert.deepStrictEqual(norm(b), norm(a)); }
});
test('the summary stays correct after a category change and a delete', async () => {
  setMode(true); const first = (await store.listTransactions({ ...ALL, limit: 5 })).data;
  const spend = first.find((d) => d.spending_type === 'spending');
  await store.updateCategory(spend.id, 'Travel'); await store.deleteTransaction(first[0].id);
  setMode(false); const a = await store.getSummary(ALL.from, ALL.to); setMode(true); const b = await store.getSummary(ALL.from, ALL.to);
  assert.deepStrictEqual(norm(b), norm(a));
});
