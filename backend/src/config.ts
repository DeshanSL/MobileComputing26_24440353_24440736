import dotenv from 'dotenv';
dotenv.config();

function required(name: string): string {
  const val = process.env[name];
  if (!val || val.trim() === '') throw new Error(`Missing required env var: ${name}`);
  return val.trim();
}

// STORE_BACKEND=memory runs the server without Firebase or Google auth, for experiments only.
// Default (unset) is the real Firestore behaviour. Never use memory mode in production.
const storeBackend: 'firestore' | 'memory' = process.env.STORE_BACKEND === 'memory' ? 'memory' : 'firestore';
const testMode = storeBackend === 'memory';

function requiredUnlessTest(name: string, fallback: string): string {
  return testMode ? (process.env[name]?.trim() || fallback) : required(name);
}

export const config = {
  // E7 (off by default = original behaviour: hard delete, no change feed).
  // DELTA_SYNC=1: every write gets a revision number, a delete leaves a tombstone, GET /transactions/changes serves a change feed.
  deltaSync: process.env.DELTA_SYNC === '1',
  // Tombstones older than this are forgotten; a client whose cursor is older than that must resync from scratch (HTTP 410).
  tombstoneTtlDays: parseFloat(process.env.TOMBSTONE_TTL_DAYS ?? '30'),
  // E6 (all off by default = original behaviour).
  // PAGINATION_INDEXED=1: a page of /transactions reads only limit+1 documents (cursor and limit pushed into the store).
  paginationIndexed: process.env.PAGINATION_INDEXED === '1',
  // SUMMARY_AGGREGATE=1: /transactions/summary reads per-day totals instead of every transaction (in-memory store only for now).
  summaryAggregate: process.env.SUMMARY_AGGREGATE === '1',
  // STORE_SEED=N: fill the in-memory store with N synthetic transactions at start-up (experiments only).
  storeSeed: parseInt(process.env.STORE_SEED ?? '0', 10),
  // E5 hardening. Defaults are the secure ones.
  // RATE_LIMIT_PER_MIN: requests per client IP per minute for every route except /health (0 = off, experiments only).
  rateLimitPerMin: parseInt(process.env.RATE_LIMIT_PER_MIN ?? '240', 10),
  // RATE_LIMIT_SMS_PER_MIN: SMS per client IP per minute on /sms and /sms/batch (each SMS can cost one LLM call; 0 = off).
  rateLimitSmsPerMin: parseInt(process.env.RATE_LIMIT_SMS_PER_MIN ?? '120', 10),
  // The static API_TOKEN is ignored when NODE_ENV=production, unless ALLOW_STATIC_TOKEN=1.
  allowStaticToken: process.env.NODE_ENV !== 'production' || process.env.ALLOW_STATIC_TOKEN === '1',
  // Largest accepted SMS body and request body.
  maxSmsChars: parseInt(process.env.MAX_SMS_CHARS ?? '2000', 10),
  maxJsonBytes: process.env.MAX_JSON_BYTES ?? '64kb',
  storeBackend,
  // E1 resilience switches. All default to OFF, which is the original (baseline) behaviour.
  // LLM_TIMEOUT_MS: abort the LLM call after this many ms (0 = no timeout, the original behaviour).
  llmTimeoutMs: parseInt(process.env.LLM_TIMEOUT_MS ?? '0', 10),
  // STRICT_PARSE=1: an unusable LLM answer (non-JSON body, broken or invalid tool call) and any LLM
  // error become a retryable 503 + Retry-After, instead of 500 or the silent "not a transaction" 422.
  strictParse: process.env.STRICT_PARSE === '1',
  // E1 part 2 (all off by default).
  // LLM_RETRIES: server-side retries of a failed LLM call (timeout, network, 429, 5xx, unusable answer in strict mode).
  llmRetries: parseInt(process.env.LLM_RETRIES ?? '0', 10),
  llmRetryBaseMs: parseInt(process.env.LLM_RETRY_BASE_MS ?? '200', 10),
  // LLM_RETRY_JITTER=0 disables jitter (fixed exponential backoff). Default: full jitter.
  llmRetryJitter: process.env.LLM_RETRY_JITTER !== '0',
  // SINGLE_FLIGHT=1: concurrent requests for the same SMS share one LLM call (closes the check-then-write race in one process).
  singleFlight: process.env.SINGLE_FLIGHT === '1',
  // CB_FAILURES=N (>0): after N consecutive failed LLM calls, fail fast for CB_OPEN_MS, then let one probe through.
  cbFailures: parseInt(process.env.CB_FAILURES ?? '0', 10),
  cbOpenMs: parseInt(process.env.CB_OPEN_MS ?? '5000', 10),
  // CB_STALE_GUARD=0 reproduces the first (flawed) breaker, where late failures of calls started before the
  // breaker opened kept re-opening it. Default: results of calls from an older breaker state are ignored.
  cbStaleGuard: process.env.CB_STALE_GUARD !== '0',
  // Fixed delay added to every in-memory store operation, to imitate a remote database (ms)
  storeLatencyMs: parseInt(process.env.STORE_LATENCY_MS ?? '0', 10),
  port: parseInt(process.env.PORT ?? '3000', 10),
  // Static token accepted alongside Google ID tokens — useful for dev/testing via curl
  apiToken: process.env.API_TOKEN ?? '',
  google: {
    // Web Client ID from Google Cloud Console — used to verify Android app ID tokens
    clientId: requiredUnlessTest('GOOGLE_CLIENT_ID', 'test-client-id'),
  },
  openrouter: {
    apiKey: requiredUnlessTest('OPENROUTER_API_KEY', 'mock-key'),
    // Override to point the server at the mock LLM (experiments/scripts/mock_llm_server.py)
    baseUrl: (process.env.OPENROUTER_BASE_URL ?? 'https://openrouter.ai/api/v1').replace(/\/+$/, ''),
    model: process.env.OPENROUTER_MODEL ?? 'google/gemini-flash-1.5',
    siteUrl: process.env.OPENROUTER_SITE_URL ?? 'https://budgetlk.local',
    siteName: process.env.OPENROUTER_SITE_NAME ?? 'budgetlk',
  },
  firebase: {
    projectId: requiredUnlessTest('FIREBASE_PROJECT_ID', 'test-project'),
  },
};
