import { Router } from 'express';
import crypto from 'crypto';
import { z } from 'zod';
import { requireAuth } from '../middleware/auth';
import { parseSms, LlmCallInfo } from '../services/llm';
import { round } from '../metrics';
import { config } from '../config';
import { smsExists, saveTransaction } from '../services/store';
import { wrap } from '../utils';
import { smsLimiter } from '../security';
import { resilientCall, singleFlight, BreakerOpenError } from '../resilience';

const router = Router();

// E5: every field has a size limit, and received_at must be a real date (an unparsable one used to crash the store with a 500).
const SmsBody = z.object({
  sender: z.string().min(1).max(64),
  body: z.string().min(1).max(config.maxSmsChars),
  received_at: z.string().min(1).max(40).refine((v) => !isNaN(new Date(v).getTime()), 'received_at must be a valid date'),
  device_id: z.string().max(128).optional(),
});

// E2: several SMS in one request. Each item is processed exactly like POST /sms and gets its own result.
const MAX_BATCH = 100;
const BATCH_CONCURRENCY = 4;
const BatchBody = z.object({
  messages: z.array(SmsBody.omit({ device_id: true })).min(1).max(MAX_BATCH),
  device_id: z.string().optional(),
});

export type Reply = { code: number; body: object; retryAfter?: string };

/** Duplicate check, LLM parse, store. Shared by POST /sms and POST /sms/batch. */
export async function processSms(
  sender: string,
  body: string,
  received_at: string,
  tr: Record<string, unknown>,
): Promise<Reply> {
  const stamp = () => performance.now();
  // E5: never log the message text (it holds account numbers and balances); sender is length-limited and quoted.
  console.log(`[sms] received sender=${JSON.stringify(sender.slice(0, 32))} chars=${body.length}`);

  const smsHash = crypto
    .createHash('sha256')
    .update(sender + body + received_at)
    .digest('hex');

  let t = stamp();
  const existed = await smsExists(smsHash);
  tr.dedupe_ms = round(stamp() - t);
  tr.sms = smsHash.slice(0, 12);
  if (existed) {
    tr.outcome = 'duplicate';
    console.log(`[sms] duplicate, skipping (hash=${smsHash.slice(0, 12)})`);
    return { code: 200, body: { status: 'duplicate' } };
  }

  // Everything after the duplicate check. With SINGLE_FLIGHT=1, concurrent requests for the same SMS share one run.
  const work = async (): Promise<Reply> => {
    console.log('[sms] sending to LLM for parsing...');
    const info: LlmCallInfo = {};
    let t = stamp();
    let transactions;
    try {
      transactions = await resilientCall(() => parseSms(sender, body, received_at, info), tr);
    } catch (e) {
      tr.llm_ms = round(stamp() - t);
      tr.outcome = e instanceof BreakerOpenError ? 'breaker_open' : 'llm_error';
      tr.llm_error = e instanceof BreakerOpenError ? 'breaker' : ((e as { response?: { status?: number } }).response?.status ?? (e as { code?: string }).code ?? (e as Error).name ?? 'unknown');
      if (e instanceof BreakerOpenError) {
        return { code: 503, body: { status: 'circuit_open' }, retryAfter: String(e.retryAfterS) };
      }
      if (config.strictParse) {
        console.error(`[sms] upstream failure, asking client to retry: ${(e as Error).message}`);
        return { code: 503, body: { status: 'upstream_error' }, retryAfter: '2' };
      }
      throw e;
    }
    tr.llm_ms = round(stamp() - t);
    tr.llm = info;
    console.log(`[sms] LLM returned ${transactions.length} transaction(s)`);

    if (transactions.length === 0) {
      tr.outcome = 'not_a_transaction';
      console.log('[sms] not recognised as a transaction, discarding');
      return { code: 422, body: { status: 'not_a_transaction' } };
    }

    const ids: string[] = [];
    t = stamp();
    for (let i = 0; i < transactions.length; i++) {
      const docId = i === 0 ? smsHash : `${smsHash}_${i}`;
      await saveTransaction(docId, transactions[i]);
      console.log(`[sms] saved transaction ${docId.slice(0, 12)} (${transactions[i].spending_type})`);
      ids.push(docId);
    }

    tr.store_ms = round(stamp() - t);
    tr.outcome = 'stored';
    tr.n_txn = ids.length;
    return {
      code: 201,
      body: ids.length === 1 ? { status: 'stored', transaction_id: ids[0] } : { status: 'stored', transaction_ids: ids },
    };
  };

  const [pending, leader] = singleFlight(smsHash, work);
  if (!leader) tr.outcome = 'coalesced';
  const reply = await pending;
  if (!leader) tr.outcome = `coalesced_${reply.code}`;
  return reply;
}

router.post(
  '/',
  requireAuth,
  smsLimiter,
  wrap(async (req, res) => {
    const parse = SmsBody.safeParse(req.body);
    if (!parse.success) {
      console.error('[sms] invalid request body');
      res.status(400).json({ error: 'Invalid request', details: parse.error.flatten() });
      return;
    }
    const { sender, body, received_at } = parse.data;
    const tr = (res.locals.trace ?? {}) as Record<string, unknown>; // only recorded when METRICS_LOG is set
    const reply = await processSms(sender, body, received_at, tr);
    if (reply.retryAfter) res.setHeader('Retry-After', reply.retryAfter);
    res.status(reply.code).json(reply.body);
  }),
);

router.post(
  '/batch',
  requireAuth,
  smsLimiter,
  wrap(async (req, res) => {
    const parse = BatchBody.safeParse(req.body);
    if (!parse.success) {
      res.status(400).json({ error: 'Invalid request', details: parse.error.flatten() });
      return;
    }
    const items = parse.data.messages;
    const tr = (res.locals.trace ?? {}) as Record<string, unknown>;
    const results: { index: number; code: number; status: string; retry_after?: string }[] = new Array(items.length);
    let next = 0;
    const t0 = performance.now();
    // Bounded concurrency so one large batch cannot flood the LLM provider.
    const worker = async () => {
      for (;;) {
        const i = next++;
        if (i >= items.length) return;
        try {
          const r = await processSms(items[i].sender, items[i].body, items[i].received_at, {});
          results[i] = { index: i, code: r.code, status: (r.body as { status?: string }).status ?? 'unknown', retry_after: r.retryAfter };
        } catch {
          results[i] = { index: i, code: 500, status: 'error' };
        }
      }
    };
    await Promise.all(Array.from({ length: Math.min(BATCH_CONCURRENCY, items.length) }, worker));
    tr.batch_size = items.length;
    tr.batch_ms = round(performance.now() - t0);
    tr.batch_codes = results.reduce<Record<string, number>>((m, r) => ((m[r.code] = (m[r.code] ?? 0) + 1), m), {});
    res.status(200).json({ results });
  }),
);

export default router;
