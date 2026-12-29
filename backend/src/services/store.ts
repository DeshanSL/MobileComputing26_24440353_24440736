import admin from 'firebase-admin';
import { db } from '../firebase';
import { TransactionInput } from './llm';
import { config } from '../config';
import * as mem from './memoryStore';

const { Timestamp } = admin.firestore;

const COL = 'transactions';

export interface Transaction {
  id: string;
  bank: string;
  account_last4: string | null;
  transaction_type: 'debit' | 'credit';
  spending_type: 'spending' | 'transfer' | 'credit_card_payment' | 'incoming';
  amount: number;
  currency: string;
  original_amount: number | null;
  original_currency: string | null;
  merchant: string | null;
  category: string | null;
  available_balance: number | null;
  received_at: string;
  raw_sms: string;
  sender: string;
  category_overridden: boolean;
  created_at: string;
  // E7 (in-memory store with DELTA_SYNC=1): revision of the last write and its time
  rev?: number;
  updated_at?: string;
}

function docToTransaction(id: string, data: admin.firestore.DocumentData): Transaction {
  return {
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
    received_at:
      data.received_at instanceof admin.firestore.Timestamp
        ? data.received_at.toDate().toISOString()
        : String(data.received_at),
    raw_sms: data.raw_sms,
    sender: data.sender,
    category_overridden: data.category_overridden ?? false,
    created_at:
      data.created_at instanceof admin.firestore.Timestamp
        ? data.created_at.toDate().toISOString()
        : String(data.created_at),
  };
}

/** Documents read by one request (Firestore bills per document read). */
export interface ReadStats { docs_read: number }

/** Fetch every transaction in [from, to]. Firestore query in normal mode, in-memory map in test mode. */
async function fetchRange(from: Date, to: Date, ordered: boolean, stats?: ReadStats): Promise<Transaction[]> {
  if (config.storeBackend === 'memory') return mem.fetchRange(from, to, stats);
  let q = db
    .collection(COL)
    .where('received_at', '>=', Timestamp.fromDate(from))
    .where('received_at', '<=', Timestamp.fromDate(to));
  if (ordered) q = q.orderBy('received_at', 'desc');
  const snap = await q.get();
  if (stats) stats.docs_read = snap.size;
  return snap.docs.map((d) => docToTransaction(d.id, d.data()));
}

export type ChangeItem =
  | { op: 'upsert'; rev: number; txn: Transaction }
  | { op: 'delete'; rev: number; id: string };
export type ChangesResult =
  | { resync: true }
  | { resync: false; changes: ChangeItem[]; next_cursor: string; has_more: boolean };

/** E7: change feed since a cursor (in-memory store only; the Firestore design is an updated_at index with an id tie-break, not implemented). */
export function getChanges(cursor: string | undefined, limit: number): ChangesResult | 'unsupported' {
  if (config.storeBackend !== 'memory') return 'unsupported';
  return mem.changes(cursor, limit);
}

export async function smsExists(hash: string): Promise<boolean> {
  if (config.storeBackend === 'memory') return mem.exists(hash);
  const doc = await db.collection(COL).doc(hash).get();
  return doc.exists;
}

export async function saveTransaction(docId: string, data: TransactionInput): Promise<void> {
  if (config.storeBackend === 'memory') return mem.save(docId, data);
  await db.collection(COL).doc(docId).set({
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
    received_at: Timestamp.fromDate(new Date(data.received_at)),
    raw_sms: data.raw_sms ?? '',
    sender: data.sender ?? '',
    category_overridden: false,
    created_at: Timestamp.now(),
  });
}

export interface ListOptions {
  from: Date;
  to: Date;
  bank?: string;
  spending_type?: string;
  category?: string;
  limit: number;
  cursor?: string;
}

export interface ListResult {
  data: Transaction[];
  next_cursor: string | null;
  has_more: boolean;
}

export async function listTransactions(opts: ListOptions, stats?: ReadStats): Promise<ListResult> {
  // E6a: read only limit+1 documents instead of the whole range
  if (config.paginationIndexed) {
    if (config.storeBackend === 'memory') {
      const r = await mem.pageIndexed(opts.from, opts.to, { bank: opts.bank, spending_type: opts.spending_type, category: opts.category }, opts.limit, opts.cursor, stats);
      return { data: r.page, next_cursor: r.hasMore && r.page.length > 0 ? r.page[r.page.length - 1].id : null, has_more: r.hasMore };
    }
    // Firestore: only the unfiltered case is pushed down. Filtered pages (bank/type/category, case-insensitive in the original) keep the old path.
    if (!opts.bank && !opts.spending_type && !opts.category) {
      let q = db.collection(COL)
        .where('received_at', '>=', Timestamp.fromDate(opts.from))
        .where('received_at', '<=', Timestamp.fromDate(opts.to))
        .orderBy('received_at', 'desc');
      if (opts.cursor) {
        const c = await db.collection(COL).doc(opts.cursor).get();
        if (c.exists) q = q.startAfter(c);
      }
      const snap = await q.limit(opts.limit + 1).get();
      if (stats) stats.docs_read = snap.size + (opts.cursor ? 1 : 0);
      const all = snap.docs.map((d) => docToTransaction(d.id, d.data()));
      const hasMore = all.length > opts.limit;
      const page = all.slice(0, opts.limit);
      return { data: page, next_cursor: hasMore && page.length > 0 ? page[page.length - 1].id : null, has_more: hasMore };
    }
  }
  let docs = await fetchRange(opts.from, opts.to, true, stats);

  if (opts.bank) {
    const bank = opts.bank.toLowerCase();
    docs = docs.filter((d) => d.bank.toLowerCase() === bank);
  }
  if (opts.spending_type) {
    docs = docs.filter((d) => d.spending_type === opts.spending_type);
  }
  if (opts.category) {
    const cat = opts.category.toLowerCase();
    docs = docs.filter((d) => (d.category ?? '').toLowerCase() === cat);
  }

  let startIdx = 0;
  if (opts.cursor) {
    const idx = docs.findIndex((d) => d.id === opts.cursor);
    if (idx !== -1) startIdx = idx + 1;
  }

  const page = docs.slice(startIdx, startIdx + opts.limit);
  const hasMore = startIdx + opts.limit < docs.length;

  return {
    data: page,
    next_cursor: hasMore && page.length > 0 ? page[page.length - 1].id : null,
    has_more: hasMore,
  };
}

const NON_SPENDING = new Set(['transfer', 'credit_card_payment', 'incoming']);

export interface Summary {
  period: { from: string; to: string };
  total_spending: number;
  by_category: { category: string; amount: number }[];
  by_bank: { bank: string; amount: number }[];
}

export async function getSummary(from: Date, to: Date, stats?: ReadStats): Promise<Summary> {
  // E6b: per-day totals (in-memory store only; the Firestore design would be a daily_summary collection, not implemented)
  if (config.summaryAggregate && config.storeBackend === 'memory') {
    const r = await mem.summaryFromAggregates(from, to, stats);
    return {
      period: { from: from.toISOString().split('T')[0], to: to.toISOString().split('T')[0] },
      total_spending: r.total,
      by_category: [...r.cat.entries()].map(([category, amount]) => ({ category, amount })).sort((a, b) => b.amount - a.amount),
      by_bank: [...r.bank.entries()].map(([bank, amount]) => ({ bank, amount })).sort((a, b) => b.amount - a.amount),
    };
  }
  const spending = (await fetchRange(from, to, false, stats)).filter((d) => !NON_SPENDING.has(d.spending_type));

  const total_spending = spending.reduce((sum, d) => sum + d.amount, 0);

  const byCategory = new Map<string, number>();
  const byBank = new Map<string, number>();

  for (const doc of spending) {
    const cat = doc.category ?? 'Other';
    byCategory.set(cat, (byCategory.get(cat) ?? 0) + doc.amount);
    byBank.set(doc.bank, (byBank.get(doc.bank) ?? 0) + doc.amount);
  }

  return {
    period: {
      from: from.toISOString().split('T')[0],
      to: to.toISOString().split('T')[0],
    },
    total_spending,
    by_category: [...byCategory.entries()]
      .map(([category, amount]) => ({ category, amount }))
      .sort((a, b) => b.amount - a.amount),
    by_bank: [...byBank.entries()]
      .map(([bank, amount]) => ({ bank, amount }))
      .sort((a, b) => b.amount - a.amount),
  };
}

export async function updateCategory(id: string, category: string): Promise<boolean> {
  if (config.storeBackend === 'memory') return mem.setCategory(id, category);
  const ref = db.collection(COL).doc(id);
  const doc = await ref.get();
  if (!doc.exists) return false;
  await ref.update({ category, category_overridden: true });
  return true;
}

export async function deleteTransaction(id: string): Promise<boolean> {
  if (config.storeBackend === 'memory') return mem.remove(id);
  const ref = db.collection(COL).doc(id);
  const doc = await ref.get();
  if (!doc.exists) return false;
  await ref.delete();
  return true;
}
