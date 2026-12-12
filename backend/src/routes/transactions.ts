import { Router } from 'express';
import { z } from 'zod';
import { requireAuth } from '../middleware/auth';
import {
  listTransactions,
  getSummary,
  updateCategory,
  deleteTransaction,
} from '../services/store';
import { wrap } from '../utils';

const router = Router();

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

    const summary = await getSummary(from, to);
    res.json(summary);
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

    const result = await listTransactions({
      from,
      to,
      bank: req.query.bank as string | undefined,
      spending_type: req.query.type as string | undefined,
      category: req.query.category as string | undefined,
      limit,
      cursor: req.query.cursor as string | undefined,
    });

    res.json(result);
  }),
);

router.patch(
  '/:id',
  requireAuth,
  wrap(async (req, res) => {
    const parse = z.object({ category: z.string().min(1) }).safeParse(req.body);
    if (!parse.success) {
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
    const found = await deleteTransaction(req.params.id);
    if (!found) {
      res.status(404).json({ error: 'Transaction not found' });
      return;
    }
    res.status(204).send();
  }),
);

export default router;
