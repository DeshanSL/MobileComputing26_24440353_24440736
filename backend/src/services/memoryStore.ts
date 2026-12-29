// In-memory replacement for Firestore, used ONLY when STORE_BACKEND=memory (experiments and tests).
// It mimics the Firestore data model closely enough for the server code paths to behave the same,
// and can add a fixed delay (STORE_LATENCY_MS) to imitate a remote database.
import { config } from '../config';
import type { Transaction } from './store';
import type { TransactionInput } from './llm';

const docs = new Map<string, Transaction>();

// ---- E7: revisions, tombstones and the change feed (used when DELTA_SYNC=1) ----
import crypto from 'crypto';
export const epoch = crypto.randomBytes(3).toString('hex'); // changes on every server start: old cursors are then invalid
let revCounter = 0;
const tombs = new Map<string, { id: string; rev: number; deleted_at: string }>();
const log: { rev: number; id: string }[] = []; // append-only, ascending rev; superseded entries are skipped when read
let gcWatermark = 0; // highest revision of any tombstone that was forgotten
const stamp = (d: Transaction) => { if (!config.deltaSync) return; d.rev = ++revCounter; d.updated_at = new Date().toISOString(); log.push({ rev: d.rev, id: d.id }); };

// ---- E6: secondary structures (built lazily, kept up to date by writes) ----
interface Entry { d: Transaction; ts: number; seq: number }
let seqCounter = 0;
const entries = new Map<string, Entry>();
let sorted: Entry[] | null = null; // newest first; ties in insertion order (same as the original full sort)

const NON_SPENDING = new Set(['transfer', 'credit_card_payment', 'incoming']);
interface DayAgg { total: number; cat: Map<string, number>; bank: Map<string, number>; docs: number }
const days = new Map<string, DayAgg>(); // 'YYYY-MM-DD' (UTC) -> totals of spending transactions
const dayOf = (iso: string) => iso.slice(0, 10);

function aggApply(d: Transaction, sign: 1 | -1): void {
  if (NON_SPENDING.has(d.spending_type)) return;
  const key = dayOf(d.received_at);
  let a = days.get(key);
  if (!a) { a = { total: 0, cat: new Map(), bank: new Map(), docs: 0 }; days.set(key, a); }
  const cat = d.category ?? 'Other';
  a.total += sign * d.amount; a.docs += sign;
  a.cat.set(cat, (a.cat.get(cat) ?? 0) + sign * d.amount);
  a.bank.set(d.bank, (a.bank.get(d.bank) ?? 0) + sign * d.amount);
  if (a.docs === 0) days.delete(key);
}

function ensureSorted(): Entry[] {
  if (!sorted) sorted = [...entries.values()].sort((x, y) => y.ts - x.ts || x.seq - y.seq);
  return sorted;
}

/** Index of the first entry (newest first) with ts <= t. */
function firstAtOrBefore(arr: Entry[], t: number): number {
  let lo = 0, hi = arr.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (arr[mid].ts <= t) hi = mid; else lo = mid + 1; }
  return lo;
}

function put(d: Transaction): void {
  stamp(d);
  tombs.delete(d.id);
  const old = docs.get(d.id);
  if (old) aggApply(old, -1);
  docs.set(d.id, d);
  const prev = entries.get(d.id);
  entries.set(d.id, { d, ts: new Date(d.received_at).getTime(), seq: prev ? prev.seq : seqCounter++ });
  aggApply(d, 1);
  sorted = null;
}

/** Deterministic synthetic data for the E6 benchmark: n transactions spread over the last 400 days. */
export function seedSynthetic(n: number): void {
  let s = 26 >>> 0;
  const rnd = () => { s = (s + 0x6d2b79f5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const banks = ['Commercial Bank', 'Sampath Bank', 'HNB', 'BOC', 'Seylan Bank', 'NTB'];
  const cats = ['Groceries', 'Dining', 'Transport', 'Utilities', 'Healthcare', 'Shopping', 'Entertainment', 'Education', 'Travel', 'Financial Services', 'Transfers', 'Credit Card Payment', 'Incoming', 'Other'];
  const kinds: Transaction['spending_type'][] = ['spending', 'spending', 'spending', 'spending', 'spending', 'spending', 'spending', 'incoming', 'transfer', 'credit_card_payment'];
  // anchored to the end of the current UTC day, so every server started on the same day gets identical data
  const now = Math.floor(Date.now() / 86400000) * 86400000 + 86399000;
  for (let i = 0; i < n; i++) {
    const kind = kinds[Math.floor(rnd() * kinds.length)];
    const when = new Date(now - Math.floor(rnd() * 400 * 86400000)).toISOString();
    put({
      id: i.toString(16).padStart(8, '0') + 'a'.repeat(56), bank: banks[Math.floor(rnd() * banks.length)], account_last4: null,
      transaction_type: kind === 'incoming' ? 'credit' : 'debit', spending_type: kind,
      amount: Math.round(Math.exp(6 + rnd() * 3) * 100) / 100, currency: 'LKR', original_amount: null, original_currency: null,
      merchant: 'MERCHANT ' + (i % 500), category: kind === 'spending' ? cats[Math.floor(rnd() * 10)] : kind === 'incoming' ? 'Incoming' : 'Transfers',
      available_balance: null, received_at: when, raw_sms: 'seed ' + i, sender: 'SEED', category_overridden: false, created_at: when,
    });
  }
}

export interface PageFilters { bank?: string; spending_type?: string; category?: string }

/**
 * E6a: one page without reading the whole range. Newest first. Reads limit+1 matching documents
 * (the cost a Firestore query with the right composite index would have); the scan itself is real CPU work.
 */
export async function pageIndexed(from: Date, to: Date, f: PageFilters, limit: number, cursor: string | undefined, stats?: { docs_read: number }) {
  await delay();
  const arr = ensureSorted();
  let i = firstAtOrBefore(arr, to.getTime());
  if (cursor) {
    const c = entries.get(cursor);
    if (c) { // position of the cursor document: binary search to its timestamp, then step over ties (insertion order)
      let j = firstAtOrBefore(arr, c.ts);
      while (j < arr.length && arr[j] !== c) j++;
      i = Math.max(i, j + 1);
    } // unknown cursor: start from the beginning of the range (same as the original code)
  }
  const bank = f.bank?.toLowerCase(), cat = f.category?.toLowerCase(), fromMs = from.getTime();
  const out: Transaction[] = [];
  for (; i < arr.length && arr[i].ts >= fromMs && out.length <= limit; i++) {
    const d = arr[i].d;
    if (bank && d.bank.toLowerCase() !== bank) continue;
    if (f.spending_type && d.spending_type !== f.spending_type) continue;
    if (cat && (d.category ?? '').toLowerCase() !== cat) continue;
    out.push(d);
  }
  if (stats) stats.docs_read = out.length;
  return { page: out.slice(0, limit), hasMore: out.length > limit };
}

/**
 * E6b: spending summary from per-day totals. Whole days come from the totals; the partial first and last day
 * are read from the documents, so the result is exact for any from/to (not only day boundaries).
 */
export async function summaryFromAggregates(from: Date, to: Date, stats?: { docs_read: number }) {
  await delay();
  const total = { amount: 0 };
  const cat = new Map<string, number>(), bank = new Map<string, number>();
  const add = (m: Map<string, number>, k: string, v: number) => m.set(k, (m.get(k) ?? 0) + v);
  const fromMs = from.getTime(), toMs = to.getTime();
  const dayStart = (ms: number) => Math.floor(ms / 86400000) * 86400000;
  const firstFull = Math.ceil(fromMs / 86400000) * 86400000;        // start of the first whole day inside the range
  const lastFullEnd = dayStart(toMs + 1);                           // end (exclusive) of the last whole day
  let reads = 0;
  const scanDocs = (a: number, b: number) => { // documents with a <= ts < b (partial days only)
    const arr = ensureSorted();
    for (let i = firstAtOrBefore(arr, b - 1); i < arr.length && arr[i].ts >= a; i++) {
      reads++;
      const d = arr[i].d;
      if (NON_SPENDING.has(d.spending_type)) continue;
      total.amount += d.amount; add(cat, d.category ?? 'Other', d.amount); add(bank, d.bank, d.amount);
    }
  };
  if (firstFull >= lastFullEnd) {
    scanDocs(fromMs, toMs + 1);
  } else {
    scanDocs(fromMs, firstFull); scanDocs(lastFullEnd, toMs + 1);
    const useDay = (a: DayAgg) => {
      reads++; total.amount += a.total;
      for (const [k, v] of a.cat) add(cat, k, v);
      for (const [k, v] of a.bank) add(bank, k, v);
    };
    if ((lastFullEnd - firstFull) / 86400000 > days.size) {
      // very wide range (e.g. "everything"): walk the days that exist instead of every calendar day in the range
      for (const [key, a] of days) { const t = Date.parse(key + 'T00:00:00Z'); if (t >= firstFull && t < lastFullEnd) useDay(a); }
    } else {
      for (let t = firstFull; t < lastFullEnd; t += 86400000) { const a = days.get(new Date(t).toISOString().slice(0, 10)); if (a) useDay(a); }
    }
  }
  if (stats) stats.docs_read = reads;
  return { total: total.amount, cat, bank };
}

async function delay(): Promise<void> {
  if (config.storeLatencyMs > 0) await new Promise((r) => setTimeout(r, config.storeLatencyMs));
}

export async function exists(id: string): Promise<boolean> {
  await delay();
  // A deleted SMS must not come back when the phone re-sends it, so tombstones count as "exists" (DELTA_SYNC=1).
  return docs.has(id) || (config.deltaSync && tombs.has(id));
}

export async function save(id: string, data: TransactionInput): Promise<void> {
  await delay();
  put({
    id,
    bank: data.bank,
    account_last4: data.account_last4 ?? null,
    transaction_type: data.transaction_type,
    spending_type: data.spending_type,
    amount: data.amount,
    currency: data.currency,
    original_amount: data.original_amount ?? null,
    original_currency: data.original_currency ?? null,
    merchant: data.merchant ?? null,
    category: data.category ?? null,
    available_balance: data.available_balance ?? null,
    received_at: new Date(data.received_at).toISOString(),
    raw_sms: data.raw_sms ?? '',
    sender: data.sender ?? '',
    category_overridden: false,
    created_at: new Date().toISOString(),
  });
}

/** All documents in [from, to], newest first (same shape as the Firestore range query). */
export async function fetchRange(from: Date, to: Date, stats?: { docs_read: number }): Promise<Transaction[]> {
  await delay();
  const all = [...docs.values()]
    .filter((d) => {
      const t = new Date(d.received_at).getTime();
      return t >= from.getTime() && t <= to.getTime();
    })
    .sort((a, b) => b.received_at.localeCompare(a.received_at));
  if (stats) stats.docs_read = all.length;
  return all;
}

export async function setCategory(id: string, category: string): Promise<boolean> {
  await delay();
  const d = docs.get(id);
  if (!d) return false;
  aggApply(d, -1);
  d.category = category;
  d.category_overridden = true;
  stamp(d);
  aggApply(d, 1);
  return true;
}

export async function remove(id: string): Promise<boolean> {
  await delay();
  const d = docs.get(id);
  if (!d) return false;
  aggApply(d, -1);
  entries.delete(id); sorted = null;
  if (config.deltaSync) {
    const rev = ++revCounter;
    tombs.set(id, { id, rev, deleted_at: new Date().toISOString() });
    log.push({ rev, id });
  }
  return docs.delete(id);
}

export function count(): number {
  return docs.size;
}

export function clear(): void {
  docs.clear(); entries.clear(); days.clear(); sorted = null; tombs.clear(); log.length = 0; gcWatermark = 0;
}

/** Forget tombstones older than the TTL and remember how far we forgot. Also drops superseded log entries when the log gets bloated. */
function gc(nowMs: number): void {
  const ttl = config.tombstoneTtlDays * 86400000;
  for (const [id, t] of tombs) {
    if (nowMs - Date.parse(t.deleted_at) > ttl) { tombs.delete(id); gcWatermark = Math.max(gcWatermark, t.rev); }
  }
  if (log.length > 2 * (docs.size + tombs.size) + 1000) {
    const live = [...docs.values()].map((d) => ({ rev: d.rev as number, id: d.id })).concat([...tombs.values()].map((t) => ({ rev: t.rev, id: t.id })));
    live.sort((a, b) => a.rev - b.rev);
    log.length = 0; log.push(...live);
  }
}

/**
 * Change feed. cursor = "<epoch>.<rev>" (opaque to clients). No cursor = full snapshot (live documents only).
 * Returns resync:true when the cursor belongs to another server start or is older than the forgotten tombstones.
 */
export function changes(cursor: string | undefined, limit: number, nowMs: number = Date.now()):
  { resync: true } | { resync: false; changes: ({ op: 'upsert'; rev: number; txn: Transaction } | { op: 'delete'; rev: number; id: string })[]; next_cursor: string; has_more: boolean } {
  gc(nowMs);
  let since = 0;
  if (cursor) {
    const m = /^([0-9a-f]+)\.(\d+)$/.exec(cursor);
    if (!m || m[1] !== epoch) return { resync: true };
    since = parseInt(m[2], 10);
    if (since < gcWatermark || since > revCounter) return { resync: true };
  }
  let lo = 0, hi = log.length; // first entry with rev > since
  while (lo < hi) { const mid = (lo + hi) >> 1; if (log[mid].rev <= since) lo = mid + 1; else hi = mid; }
  const out: ({ op: 'upsert'; rev: number; txn: Transaction } | { op: 'delete'; rev: number; id: string })[] = [];
  let last = since, i = lo;
  for (; i < log.length && out.length < limit; i++) {
    const e = log[i]; last = e.rev;
    const d = docs.get(e.id);
    if (d && d.rev === e.rev) { out.push({ op: 'upsert', rev: e.rev, txn: d }); continue; }
    const t = tombs.get(e.id);
    if (t && t.rev === e.rev && cursor) out.push({ op: 'delete', rev: e.rev, id: e.id }); // a client with an empty cache does not need deletions
  }
  return { resync: false, changes: out, next_cursor: `${epoch}.${last}`, has_more: i < log.length };
}

if (config.storeSeed > 0) seedSynthetic(config.storeSeed);
