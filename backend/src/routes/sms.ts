import { Router } from 'express';
import crypto from 'crypto';
import { z } from 'zod';
import { requireAuth } from '../middleware/auth';
import { parseSms, LlmCallInfo } from '../services/llm';
import { round } from '../metrics';
import { smsExists, saveTransaction } from '../services/store';
import { wrap } from '../utils';

const router = Router();

const SmsBody = z.object({
  sender: z.string().min(1),
  body: z.string().min(1),
  received_at: z.string().min(1),
  device_id: z.string().optional(),
});

router.post(
  '/',
  requireAuth,
  wrap(async (req, res) => {
    const parse = SmsBody.safeParse(req.body);
    if (!parse.success) {
      console.error('[sms] invalid request body:', parse.error.flatten());
      res.status(400).json({ error: 'Invalid request', details: parse.error.flatten() });
      return;
    }

    const { sender, body, received_at } = parse.data;
    const tr = (res.locals.trace ?? {}) as Record<string, unknown>; // only recorded when METRICS_LOG is set
    const stamp = () => performance.now();
    console.log(`[sms] received from sender="${sender}" body="${body.slice(0, 80)}..."`);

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
      res.status(200).json({ status: 'duplicate' });
      return;
    }

    console.log('[sms] sending to LLM for parsing...');
    const info: LlmCallInfo = {};
    t = stamp();
    let transactions;
    try {
      transactions = await parseSms(sender, body, received_at, info);
    } catch (e) {
      tr.llm_ms = round(stamp() - t);
      tr.outcome = 'llm_error';
      tr.llm_error = (e as { code?: string; response?: { status?: number } }).response?.status ?? (e as { code?: string }).code ?? 'unknown';
      throw e;
    }
    tr.llm_ms = round(stamp() - t);
    tr.llm = info;
    console.log(`[sms] LLM returned ${transactions.length} transaction(s)`);

    if (transactions.length === 0) {
      tr.outcome = 'not_a_transaction';
      console.log('[sms] not recognised as a transaction, discarding');
      res.status(422).json({ status: 'not_a_transaction' });
      return;
    }

    const ids: string[] = [];
    t = stamp();
    for (let i = 0; i < transactions.length; i++) {
      const docId = i === 0 ? smsHash : `${smsHash}_${i}`;
      await saveTransaction(docId, transactions[i]);
      console.log(`[sms] saved transaction ${docId.slice(0, 12)} — ${transactions[i].spending_type} ${transactions[i].amount} ${transactions[i].currency}`);
      ids.push(docId);
    }

    tr.store_ms = round(stamp() - t);
    tr.outcome = 'stored';
    tr.n_txn = ids.length;
    if (ids.length === 1) {
      res.status(201).json({ status: 'stored', transaction_id: ids[0] });
    } else {
      res.status(201).json({ status: 'stored', transaction_ids: ids });
    }
  }),
);

export default router;
