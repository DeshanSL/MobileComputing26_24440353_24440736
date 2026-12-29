process.env.STORE_BACKEND = 'memory';
const test = require('node:test');
const assert = require('node:assert');
const { rateLimit, safeEqual } = require('../dist/security');

function run(mw, ip = '1.1.1.1', body) {
  const res = { code: 200, headers: {}, setHeader(k, v) { this.headers[k] = v; }, status(c) { this.code = c; return this; }, json() { return this; } };
  let passed = false;
  mw({ ip, body }, res, () => { passed = true; });
  return { passed, res };
}

test('rate limiter allows up to the limit, then answers 429 with Retry-After', () => {
  const mw = rateLimit(() => 3);
  for (let i = 0; i < 3; i++) assert.ok(run(mw).passed);
  const r = run(mw);
  assert.strictEqual(r.passed, false); assert.strictEqual(r.res.code, 429); assert.ok(Number(r.res.headers['Retry-After']) >= 1);
});
test('rate limiter counts clients separately', () => {
  const mw = rateLimit(() => 1);
  assert.ok(run(mw, 'a').passed); assert.ok(run(mw, 'b').passed); assert.strictEqual(run(mw, 'a').passed, false);
});
test('limit 0 switches the limiter off', () => {
  const mw = rateLimit(() => 0);
  for (let i = 0; i < 50; i++) assert.ok(run(mw).passed);
});
test('a batch costs one unit per message', () => {
  const mw = rateLimit(() => 10, (req) => req.body.messages.length);
  assert.ok(run(mw, 'x', { messages: new Array(8).fill(0) }).passed);
  assert.strictEqual(run(mw, 'x', { messages: new Array(5).fill(0) }).passed, false);
});
test('safeEqual compares strings of different length without throwing', () => {
  assert.ok(safeEqual('abc', 'abc')); assert.ok(!safeEqual('abc', 'abd')); assert.ok(!safeEqual('abc', 'abcd')); assert.ok(!safeEqual('', 'x'));
});
