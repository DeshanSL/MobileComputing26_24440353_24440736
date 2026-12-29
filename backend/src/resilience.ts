// Resilience helpers for the LLM call (experiment E1). Every feature is off unless enabled in config.
import { config } from './config';

/** Thrown while the circuit breaker is open. retryAfterS tells the client when to come back. */
export class BreakerOpenError extends Error {
  constructor(public retryAfterS: number) {
    super('circuit breaker open');
  }
}

// ---- circuit breaker (closed -> open -> half-open probe -> closed) ----
let consecutiveFailures = 0;
let openUntil = 0;
let probing = false;
let generation = 0; // bumped whenever the breaker opens or closes
export const breakerStats = { opened: 0, fastFailed: 0 };

function breakerBefore(): number {
  if (config.cbFailures <= 0) return 0;
  const now = Date.now();
  if (openUntil > now) {
    breakerStats.fastFailed++;
    throw new BreakerOpenError(Math.max(1, Math.ceil((openUntil - now) / 1000)));
  }
  if (openUntil !== 0) { // open period over: allow exactly one probe, others keep failing fast
    if (probing) {
      breakerStats.fastFailed++;
      throw new BreakerOpenError(1);
    }
    probing = true;
  }
  return generation;
}

function breakerAfter(ok: boolean, startedIn: number): void {
  if (config.cbFailures <= 0) return;
  // A call that started before the breaker last changed state says nothing about the provider's state now.
  if (config.cbStaleGuard && startedIn !== generation) return;
  probing = false;
  if (ok) {
    if (openUntil !== 0 || consecutiveFailures > 0) generation++;
    consecutiveFailures = 0;
    openUntil = 0;
    return;
  }
  consecutiveFailures++;
  if (consecutiveFailures >= config.cbFailures) {
    openUntil = Date.now() + config.cbOpenMs;
    generation++;
    breakerStats.opened++;
  }
}

// ---- retry with exponential backoff, optional full jitter, Retry-After honoured ----
type HttpErr = { code?: string; response?: { status?: number; headers?: Record<string, string> } };

function retryable(e: unknown): boolean {
  const x = e as HttpErr;
  const status = x.response?.status;
  if (status !== undefined) return status === 429 || status >= 500;
  return true; // timeout, connection reset/refused, strict-mode LlmUpstreamError
}

function retryAfterMs(e: unknown): number {
  const v = (e as HttpErr).response?.headers?.['retry-after'];
  const secs = v === undefined ? NaN : Number(v);
  return Number.isFinite(secs) ? secs * 1000 : 0;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Run one LLM call with the configured breaker and retries. `trace` receives attempts and waits. */
export async function resilientCall<T>(fn: () => Promise<T>, trace?: Record<string, unknown>): Promise<T> {
  const gen = breakerBefore();
  let attempt = 0;
  for (;;) {
    try {
      const out = await fn();
      breakerAfter(true, gen);
      if (trace) trace.llm_attempts = attempt + 1;
      return out;
    } catch (e) {
      if (attempt >= config.llmRetries || !retryable(e)) {
        breakerAfter(false, gen);
        if (trace) trace.llm_attempts = attempt + 1;
        throw e;
      }
      const cap = config.llmRetryBaseMs * 2 ** attempt;
      const ra = retryAfterMs(e);
      // Retry-After is a floor. Jitter is added on top of it (not inside it), otherwise every client
      // told "retry after 1 s" would come back at exactly the same instant.
      const wait = ra > 0
        ? ra + (config.llmRetryJitter ? Math.random() * cap : 0)
        : (config.llmRetryJitter ? Math.random() * cap : cap);
      if (trace) trace.llm_wait_ms = Math.round(((trace.llm_wait_ms as number) ?? 0) + wait);
      await sleep(wait);
      attempt++;
    }
  }
}

// ---- single flight: concurrent identical requests share one in-progress promise ----
const inflight = new Map<string, Promise<unknown>>();

/** Returns [promise, isLeader]. Followers await the leader's promise instead of doing the work again. */
export function singleFlight<T>(key: string, work: () => Promise<T>): [Promise<T>, boolean] {
  if (!config.singleFlight) return [work(), true];
  const existing = inflight.get(key) as Promise<T> | undefined;
  if (existing) return [existing, false];
  const p = work().finally(() => inflight.delete(key));
  inflight.set(key, p);
  return [p, true];
}
