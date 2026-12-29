import crypto from 'crypto';
import { Request, Response, NextFunction } from 'express';
import { config } from './config';

/** Constant-time string comparison (avoids leaking how much of a token matched). */
export function safeEqual(a: string, b: string): boolean {
  const ha = crypto.createHash('sha256').update(a).digest();
  const hb = crypto.createHash('sha256').update(b).digest();
  return crypto.timingSafeEqual(ha, hb);
}

/** Headers that are right for a JSON API: no sniffing, no caching of personal data, no framing. */
export function securityHeaders(_req: Request, res: Response, next: NextFunction): void {
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Cache-Control', 'no-store');
  res.setHeader('Referrer-Policy', 'no-referrer');
  res.setHeader('X-Frame-Options', 'DENY');
  res.setHeader('Content-Security-Policy', "default-src 'none'; frame-ancestors 'none'");
  next();
}

/**
 * Fixed-window rate limiter, in memory, one process (enough for this single-instance server).
 * Key = client IP. `cost` lets one request count as several (a batch of N SMS costs N LLM calls).
 * limitPerMin 0 turns it off (the experiments need that to replay at high rates).
 */
export function rateLimit(limitPerMin: () => number, cost: (req: Request) => number = () => 1, name = 'global') {
  const windows = new Map<string, { count: number; resetAt: number }>();
  setInterval(() => {
    const now = Date.now();
    for (const [k, w] of windows) if (w.resetAt <= now) windows.delete(k);
  }, 60_000).unref();
  return (req: Request, res: Response, next: NextFunction): void => {
    const limit = limitPerMin();
    if (limit <= 0) return next();
    const now = Date.now();
    const key = req.ip ?? 'unknown';
    let w = windows.get(key);
    if (!w || w.resetAt <= now) {
      w = { count: 0, resetAt: now + 60_000 };
      windows.set(key, w);
    }
    const c = Math.max(1, cost(req));
    if (w.count + c > limit) {
      res.setHeader('Retry-After', String(Math.max(1, Math.ceil((w.resetAt - now) / 1000))));
      res.status(429).json({ error: 'Too many requests', limiter: name });
      return;
    }
    w.count += c;
    next();
  };
}

export const globalLimiter = rateLimit(() => config.rateLimitPerMin, () => 1, 'global');
export const smsLimiter = rateLimit(
  () => config.rateLimitSmsPerMin,
  (req) => (Array.isArray((req.body as { messages?: unknown })?.messages) ? (req.body as { messages: unknown[] }).messages.length : 1),
  'sms',
);
