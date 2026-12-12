// In-memory replacement for Firestore, used ONLY when STORE_BACKEND=memory (experiments and tests).
// It mimics the Firestore data model closely enough for the server code paths to behave the same,
// and can add a fixed delay (STORE_LATENCY_MS) to imitate a remote database.
import { config } from '../config';
import type { Transaction } from './store';
import type { TransactionInput } from './llm';

const docs = new Map<string, Transaction>();

async function delay(): Promise<void> {
  if (config.storeLatencyMs > 0) await new Promise((r) => setTimeout(r, config.storeLatencyMs));
}

export async function exists(id: string): Promise<boolean> {
  await delay();
  return docs.has(id);
}

export async function save(id: string, data: TransactionInput): Promise<void> {
  await delay();
  docs.set(id, {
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
export async function fetchRange(from: Date, to: Date): Promise<Transaction[]> {
  await delay();
  return [...docs.values()]
    .filter((d) => {
      const t = new Date(d.received_at).getTime();
      return t >= from.getTime() && t <= to.getTime();
    })
    .sort((a, b) => b.received_at.localeCompare(a.received_at));
}

export async function setCategory(id: string, category: string): Promise<boolean> {
  await delay();
  const d = docs.get(id);
  if (!d) return false;
  d.category = category;
  d.category_overridden = true;
  return true;
}

export async function remove(id: string): Promise<boolean> {
  await delay();
  return docs.delete(id);
}

export function count(): number {
  return docs.size;
}

export function clear(): void {
  docs.clear();
}
