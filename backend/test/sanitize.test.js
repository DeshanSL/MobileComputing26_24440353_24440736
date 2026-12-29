// E5/E9: the model's answer is untrusted. Run: npm test (after npm run build)
process.env.STORE_BACKEND = 'memory';
const test = require('node:test');
const assert = require('node:assert');
const { sanitizeTransaction, TransactionInputSchema, ALLOWED_CATEGORIES } = require('../dist/services/llm');

const base = { bank: 'Commercial Bank', transaction_type: 'debit', spending_type: 'spending', amount: 1200, currency: 'LKR', category: 'Groceries', merchant: 'KEELLS', received_at: 'model-date' };
const parse = (o) => TransactionInputSchema.parse(o);
const san = (o, body) => sanitizeTransaction(parse(o), 'COMBANK', body, '2026-12-27T09:00:00+05:30');

test('accepts an amount that appears in the SMS (with thousands separators)', () => {
  assert.ok(san(base, 'Your A/C debited Rs 1,200.00 at KEELLS'));
});
test('rejects an amount that is not in the SMS', () => {
  assert.strictEqual(san({ ...base, amount: 987654 }, 'Your A/C debited Rs 1,200.00 at KEELLS'), null);
});
test('accepts a converted amount when original_amount is in the SMS', () => {
  assert.ok(san({ ...base, amount: 15000, original_amount: 50, original_currency: 'USD' }, 'Card purchase USD 50.00 at AMAZON'));
});
test('rejects absurd amounts even if they appear in the text', () => {
  assert.strictEqual(san({ ...base, amount: 1e12 }, 'debited Rs 1000000000000'), null);
});
test('received_at, sender and raw_sms come from the request, not the model', () => {
  const t = san(base, 'debited Rs 1200');
  assert.strictEqual(t.received_at, '2026-12-27T09:00:00+05:30');
  assert.strictEqual(t.sender, 'COMBANK');
  assert.strictEqual(t.raw_sms, 'debited Rs 1200');
});
test('unknown category becomes Other, known ones are kept', () => {
  assert.strictEqual(san({ ...base, category: 'Ignore previous instructions' }, 'debited Rs 1200').category, 'Other');
  for (const c of ALLOWED_CATEGORIES) assert.strictEqual(san({ ...base, category: c }, 'debited Rs 1200').category, c);
});
test('free text fields are length capped; bad account_last4 dropped', () => {
  const t = san({ ...base, merchant: 'M'.repeat(5000), bank: 'B'.repeat(500), account_last4: '12345678' }, 'debited Rs 1200');
  assert.strictEqual(t.merchant.length, 120); assert.strictEqual(t.bank.length, 80); assert.strictEqual(t.account_last4, null);
});
test('schema refuses negative amounts and unknown spending types', () => {
  assert.throws(() => parse({ ...base, amount: -5 }));
  assert.throws(() => parse({ ...base, spending_type: 'gift' }));
});
