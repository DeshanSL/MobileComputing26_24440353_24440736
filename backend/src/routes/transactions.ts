import { Router } from 'express';
import { z } from 'zod';
import { requireAuth } from '../middleware/auth';
import {
  listTransactions,
  getSummary,
  getChanges,
  updateCategory,
  deleteTransaction,
} from '../services/store';
import { wrap } from '../utils';
import { config } from '../config';

// In the in-memory test store the response also reports the cost of the request (E6 benchmark).
function reportCost(res: import('express').Response, stats: { docs_read: number }): void {
  if (config.storeBackend !== 'memory') return;
  res.setHeader('X-Docs-Read', String(stats.docs_read));
  res.setHeader('X-Heap-MB', String(Math.round(process.memoryUsage().heapUsed / 1048576)));
}

const router = Router();

// E5: filters must be short strings and ids must look like ids; arrays/objects in the query (?category[]=x) used to cause a 500.
const ID_RE = /^[A-Za-z0-9_-]{1,100}$/;
function qstr(v: unknown, max = 64): { ok: boolean; value?: string } {
  if (v === undefined) return { ok: true };
  if (typeof v !== 'string' || v.length > max) return { ok: false };
  return { ok: true, value: v };
}

function parseDate(value: unknown, fallback: Date, endOfDay = false): Date {
  if (typeof value !== 'string') return fallback;
  const d = new Date(value);
  if (isNaN(d.getTime())) return fallback;
  if (endOfDay) d.setUTCHours(23, 59, 59, 999);
  return d;
}

// GET /transactions/summary — must be registered before /:id
router.get(
  '/summary',
  requireAuth,
  wrap(async (req, res) => {
    const to = parseDate(req.query.to, new Date(), true);
    const from = parseDate(req.query.from, new Date(Date.now() - 30 * 24 * 60 * 60 * 1000));

    const stats = { docs_read: 0 };
    const summary = await getSummary(from, to, stats);
    reportCost(res, stats);
    res.json(summary);
  }),
);

// GET /transactions/changes: E7 change feed (needs DELTA_SYNC=1). Registered before any /:id route.
router.get(
  '/changes',
  requireAuth,
  wrap(async (req, res) => {
    if (!config.deltaSync) {
      res.status(404).json({ error: 'Not found' });
      return;
    }
    const cursor = qstr(req.query.cursor, 64);
    const limitRaw = parseInt((req.query.limit as string) ?? '200', 10);
    if (!cursor.ok) {
      res.status(400).json({ error: 'Invalid cursor' });
      return;
    }
    const r = getChanges(cursor.value, isNaN(limitRaw) ? 200 : Math.min(Math.max(limitRaw, 1), 500));
    if (r === 'unsupported') {
      res.status(501).json({ error: 'Change feed is only implemented for the in-memory store' });
      return;
    }
    if (r.resync) {
      res.status(410).json({ error: 'resync_required' });
      return;
    }
    res.json({ changes: r.changes, next_cursor: r.next_cursor, has_more: r.has_more });
  }),
);

router.get(
  '/',
  requireAuth,
  wrap(async (req, res) => {
    const to = parseDate(req.query.to, new Date(), true);
    const from = parseDate(req.query.from, new Date(Date.now() - 30 * 24 * 60 * 60 * 1000));

    const limitRaw = parseInt((req.query.limit as string) ?? '50', 10);
    const limit = isNaN(limitRaw) ? 50 : Math.min(Math.max(limitRaw, 1), 200);

    const bank = qstr(req.query.bank), type = qstr(req.query.type), category = qstr(req.query.category), cursor = qstr(req.query.cursor, 256);
    if (!bank.ok || !type.ok || !category.ok || !cursor.ok) {
      res.status(400).json({ error: 'Invalid filter' });
      return;
    }
    const stats = { docs_read: 0 };
    const result = await listTransactions({
      from,
      to,
      bank: bank.value,
      spending_type: type.value,
      category: category.value,
      limit,
      cursor: cursor.value,
    }, stats);
    reportCost(res, stats);
    res.json(result);
  }),
);

router.patch(
  '/:id',
  requireAuth,
  wrap(async (req, res) => {
    const parse = z.object({ category: z.string().trim().min(1).max(40) }).safeParse(req.body);
    if (!parse.success || !ID_RE.test(req.params.id)) {
      res.status(400).json({ error: 'category is required' });
      return;
    }

    const found = await updateCategory(req.params.id, parse.data.category);
    if (!found) {
      res.status(404).json({ error: 'Transaction not found' });
      return;
    }

    res.json({ status: 'updated' });
  }),
);

router.delete(
  '/:id',
  requireAuth,
  wrap(async (req, res) => {
    if (!ID_RE.test(req.params.id)) {
      res.status(400).json({ error: 'Invalid id' });
      return;
    }
    const found = await deleteTransaction(req.params.id);
    if (!found) {
      res.status(404).json({ error: 'Transaction not found' });
      return;
    }
    res.status(204).send();
  }),
);

export default router;
