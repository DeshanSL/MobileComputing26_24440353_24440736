process.env.STORE_BACKEND = 'memory';
process.env.LLM_RETRIES = '2'; process.env.LLM_RETRY_BASE_MS = '1'; process.env.LLM_RETRY_JITTER = '0';
process.env.CB_FAILURES = '3'; process.env.CB_OPEN_MS = '150'; process.env.SINGLE_FLIGHT = '1';
const test = require('node:test');
const assert = require('node:assert');
const { resilientCall, singleFlight, BreakerOpenError, breakerStats } = require('../dist/resilience');

const http = (status, headers = {}) => Object.assign(new Error('http ' + status), { response: { status, headers } });
const flaky = (fails, err) => { let n = 0; return async () => { if (n++ < fails) throw err(); return 'ok'; }; };

test('retries a 503 and succeeds on the third attempt', async () => {
  const tr = {}; assert.strictEqual(await resilientCall(flaky(2, () => http(503)), tr), 'ok'); assert.strictEqual(tr.llm_attempts, 3);
});
test('does not retry a 400 (client error)', async () => {
  const tr = {}; await assert.rejects(resilientCall(flaky(5, () => http(400)), tr)); assert.strictEqual(tr.llm_attempts, 1);
});
test('gives up after the configured retries', async () => {
  const tr = {}; await assert.rejects(resilientCall(flaky(9, () => http(500)), tr)); assert.strictEqual(tr.llm_attempts, 3);
});
test('Retry-After is a floor for the wait', async () => {
  const tr = {}; await resilientCall(flaky(1, () => http(429, { 'retry-after': '0.05' })), tr); assert.ok(tr.llm_wait_ms >= 50);
});
test('circuit breaker opens after 3 failed calls, fails fast, then recovers with a probe', async () => {
  const bad = async () => { throw http(400); }; // not retried, so one failure per call
  for (let i = 0; i < 3; i++) await assert.rejects(resilientCall(bad));
  const before = breakerStats.fastFailed;
  await assert.rejects(resilientCall(async () => 'x'), (e) => e instanceof BreakerOpenError);
  assert.strictEqual(breakerStats.fastFailed, before + 1);
  await new Promise((r) => setTimeout(r, 200));
  assert.strictEqual(await resilientCall(async () => 'probe'), 'probe'); // half-open probe succeeds, breaker closes
  assert.strictEqual(await resilientCall(async () => 'again'), 'again');
});
test('single flight: concurrent identical keys share one run', async () => {
  let runs = 0; const work = async () => { runs++; await new Promise((r) => setTimeout(r, 20)); return 1; };
  const [p1, l1] = singleFlight('k', work), [p2, l2] = singleFlight('k', work);
  await Promise.all([p1, p2]); assert.strictEqual(runs, 1); assert.ok(l1 && !l2);
  const [p3, l3] = singleFlight('k', work); await p3; assert.ok(l3); assert.strictEqual(runs, 2);
});

test('late failures of calls that started before the breaker changed state are ignored (stale guard)', async () => {
  await new Promise((r) => setTimeout(r, 200)); // let any open period from the previous test end
  const slowFail = () => new Promise((_, rej) => setTimeout(() => rej(http(400)), 250));
  const late = [1, 2, 3].map(() => resilientCall(slowFail).catch(() => 'failed')); // started now, fail at +250 ms
  const bad = async () => { throw http(400); };
  for (let i = 0; i < 3; i++) await assert.rejects(resilientCall(bad)); // breaker opens
  await new Promise((r) => setTimeout(r, 170));                         // open period (150 ms) over
  assert.strictEqual(await resilientCall(async () => 'probe'), 'probe'); // probe closes the breaker (new generation)
  await Promise.all(late);                                               // the three old calls now fail: they must not re-open it
  assert.strictEqual(await resilientCall(async () => 'still closed'), 'still closed');
});
