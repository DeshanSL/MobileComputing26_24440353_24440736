import axios from 'axios';
import { z } from 'zod';
import { config } from '../config';

const SYSTEM_PROMPT = `You are a financial SMS parser for Sri Lankan bank messages.

Your job:
1. Read the SMS body.
2. Determine if it describes a financial transaction (debit, credit, transfer, or credit card payment).
3. If yes, extract the fields and call the store_transaction tool.
4. If no (marketing, service message, balance enquiry, OTP, cheque book confirmation, interest accrual notification, statement ready notification, declined/failed transaction), do nothing — do not call any tool.

Sri Lankan currency is LKR (Sri Lankan Rupee). Amounts may be formatted as:
  Rs.4,500.00  |  LKR 4500  |  4,500/=  |  Rs 4500.00

Banks use terms like: "debited" / "credited" / "withdrawn" / "payment received" / "transferred"

Currency conversion rules:
- Always store "amount" in LKR and set "currency" to "LKR".
- If the SMS amount is already in LKR, store it directly.
- If the SMS amount is in a foreign currency (USD, EUR, GBP, AUD, etc.), convert it to LKR using a reasonable current exchange rate. Store the converted LKR value in "amount", the original numeric value in "original_amount", and the original ISO currency code in "original_currency".

Spending type rules:
- spending_type = "spending"            → debit/purchase at a merchant
- spending_type = "transfer"            → own-account transfer between the user's own accounts
- spending_type = "credit_card_payment" → settling a credit card bill from a bank account
- spending_type = "incoming"            → salary, remittance, or any inward credit

Classification signals:
- "credit card payment", "card payment", "card settlement" → credit_card_payment
- Payee is a credit card number or contains "Visa" / "Mastercard" → credit_card_payment
- "own transfer", "self transfer", "inter-account", "own account" → transfer
- Same bank with two account numbers (from A/C X to A/C Y) → transfer
- "salary", "payroll", "pay credited" → incoming
- "received from", "credited by", "inward remittance" → incoming
- Any merchant name + debit → spending
- When ambiguous between spending and transfer, prefer spending

Categories (pick the best fit; use "Other" if none match):
Groceries, Dining, Transport, Utilities, Healthcare, Shopping, Entertainment, Education, Travel, Financial Services, Transfers, Credit Card Payment, Incoming, Other

Additional rules:
- If the SMS describes two separate transactions, call store_transaction twice.
- If the transaction was declined or failed (no money moved), do not call the tool.
- If the SMS is cut off and the amount is missing, do not call the tool.
- Always use the exact merchant name from the SMS rather than a generic description.`;

const STORE_TRANSACTION_TOOL = {
  type: 'function',
  function: {
    name: 'store_transaction',
    description: 'Persist a parsed bank transaction. Call this once per transaction found in the SMS.',
    parameters: {
      type: 'object',
      required: ['bank', 'transaction_type', 'spending_type', 'amount', 'currency', 'received_at'],
      properties: {
        bank: {
          type: 'string',
          description: "Human-readable bank name, e.g. 'Commercial Bank', 'Sampath Bank'",
        },
        account_last4: {
          type: 'string',
          description: 'Last 4 digits of account or card number if present in SMS, else null',
        },
        transaction_type: {
          type: 'string',
          enum: ['debit', 'credit'],
          description: 'Whether money left (debit) or entered (credit) the account',
        },
        spending_type: {
          type: 'string',
          enum: ['spending', 'transfer', 'credit_card_payment', 'incoming'],
          description: 'Semantic classification of the transaction',
        },
        amount: {
          type: 'number',
          description: 'Transaction amount converted to LKR (always LKR)',
        },
        currency: {
          type: 'string',
          description: 'Always "LKR"',
        },
        original_amount: {
          type: 'number',
          description: 'Original transaction amount in the foreign currency, if conversion was performed. Omit if the transaction was already in LKR.',
        },
        original_currency: {
          type: 'string',
          description: 'ISO currency code of the original amount (e.g. "USD"), if conversion was performed. Omit if the transaction was already in LKR.',
        },
        merchant: {
          type: 'string',
          description: 'Merchant or counterparty name extracted from SMS, or null if absent',
        },
        category: {
          type: 'string',
          description: 'Spending category — see allowed values in the system prompt',
        },
        available_balance: {
          type: 'number',
          description: 'Available balance reported in the SMS, or null',
        },
        received_at: {
          type: 'string',
          description: 'ISO 8601 timestamp of when the SMS was received',
        },
      },
    },
  },
};

export const TransactionInputSchema = z.object({
  bank: z.string().min(1),
  account_last4: z.string().nullable().optional(),
  transaction_type: z.enum(['debit', 'credit']),
  spending_type: z.enum(['spending', 'transfer', 'credit_card_payment', 'incoming']),
  amount: z.number().positive(),
  currency: z.string().min(1).default('LKR'),
  original_amount: z.number().positive().nullable().optional(),
  original_currency: z.string().nullable().optional(),
  merchant: z.string().nullable().optional(),
  category: z.string().nullable().optional(),
  available_balance: z.number().nullable().optional(),
  received_at: z.string().min(1),
  raw_sms: z.string().optional(),
  sender: z.string().optional(),
});

export type TransactionInput = z.infer<typeof TransactionInputSchema>;

// E5: the model's answer is untrusted input (a crafted SMS can try to steer it). Before anything is stored:
//  - received_at, sender and raw_sms always come from the request, never from the model;
//  - category must be one of the categories in the prompt (else "Other"); free text fields are length-capped;
//  - amount must be sane (below 1e9) and "grounded": the amount (or original_amount) has to appear as a number in the SMS text,
//    so a manipulated model cannot invent a transaction or a different amount.
export const ALLOWED_CATEGORIES = ['Groceries', 'Dining', 'Transport', 'Utilities', 'Healthcare', 'Shopping', 'Entertainment', 'Education', 'Travel', 'Financial Services', 'Transfers', 'Credit Card Payment', 'Incoming', 'Other'];
const MAX_AMOUNT = 1e9;

function numbersIn(text: string): number[] {
  return (text.match(/\d[\d,]*(?:\.\d+)?/g) ?? []).map((m) => parseFloat(m.replace(/,/g, ''))).filter((n) => !isNaN(n));
}

export function sanitizeTransaction(t: TransactionInput, sender: string, body: string, receivedAt: string): TransactionInput | null {
  if (!(t.amount < MAX_AMOUNT)) return null;
  const nums = numbersIn(body);
  const grounded = (v: number | null | undefined) => v != null && nums.some((n) => Math.abs(n - v) < 0.01);
  if (!grounded(t.amount) && !grounded(t.original_amount)) return null;
  return {
    ...t,
    received_at: receivedAt,
    sender,
    raw_sms: body,
    bank: t.bank.slice(0, 80),
    currency: t.currency.slice(0, 8),
    account_last4: t.account_last4 && /^\d{4}$/.test(t.account_last4) ? t.account_last4 : null,
    merchant: t.merchant ? t.merchant.slice(0, 120) : t.merchant,
    original_currency: t.original_currency ? t.original_currency.slice(0, 8) : t.original_currency,
    category: t.category ? (ALLOWED_CATEGORIES.includes(t.category) ? t.category : 'Other') : t.category,
  };
}

/** The LLM answer could not be used (strict mode). Retrying the request may succeed. */
export class LlmUpstreamError extends Error {}

/** Optional details about one LLM call, filled in for metrics only. */
export interface LlmCallInfo {
  status?: number;
  finishReason?: string;
  promptTokens?: number;
  completionTokens?: number;
  toolCalls?: number;
  badArgs?: number;   // tool calls whose arguments were not valid JSON (silently skipped)
  invalid?: number;   // tool calls that failed schema validation (silently skipped)
  rejected?: number;  // tool calls refused by sanitizeTransaction (not grounded in the SMS, absurd amount)
  parsed?: number;    // transactions returned
  bodyIsJson?: boolean;
}

export async function parseSms(
  sender: string,
  body: string,
  receivedAt: string,
  info?: LlmCallInfo,
): Promise<TransactionInput[]> {
  console.log(`[llm] calling ${config.openrouter.model} for sender="${sender}"`);
  const response = await axios.post(
    `${config.openrouter.baseUrl}/chat/completions`,
    {
      model: config.openrouter.model,
      messages: [
        { role: 'system', content: SYSTEM_PROMPT },
        { role: 'user', content: `Sender: ${sender}\nSMS: ${body}\nReceived at: ${receivedAt}` },
      ],
      tools: [STORE_TRANSACTION_TOOL],
      tool_choice: 'auto',
    },
    {
      timeout: config.llmTimeoutMs, // 0 = none (axios default)
      headers: {
        Authorization: `Bearer ${config.openrouter.apiKey}`,
        'HTTP-Referer': config.openrouter.siteUrl,
        'X-Title': config.openrouter.siteName,
        'Content-Type': 'application/json',
      },
    },
  );

  const message = response.data?.choices?.[0]?.message;
  console.log(`[llm] finish_reason=${response.data?.choices?.[0]?.finish_reason} tool_calls=${message?.tool_calls?.length ?? 0}`);
  if (info) {
    info.status = response.status;
    info.bodyIsJson = typeof response.data === 'object' && response.data !== null;
    info.finishReason = response.data?.choices?.[0]?.finish_reason;
    info.promptTokens = response.data?.usage?.prompt_tokens;
    info.completionTokens = response.data?.usage?.completion_tokens;
    info.toolCalls = message?.tool_calls?.length ?? 0;
    info.parsed = 0;
  }
  if (config.strictParse && (typeof response.data !== 'object' || response.data === null || !Array.isArray(response.data.choices))) {
    throw new LlmUpstreamError('LLM returned a body that is not a chat completion');
  }
  if (!message?.tool_calls?.length) return [];

  const transactions: TransactionInput[] = [];
  let secRejected = 0;

  for (const toolCall of message.tool_calls) {
    if (toolCall.function?.name !== 'store_transaction') continue;

    let args: unknown;
    try {
      args = JSON.parse(toolCall.function.arguments as string);
    } catch {
      if (info) info.badArgs = (info.badArgs ?? 0) + 1;
      continue;
    }

    // Overwrite with authoritative values from the original SMS — never trust LLM to copy verbatim
    const withContext = { ...(args as object), sender, raw_sms: body };

    const parsed = TransactionInputSchema.safeParse(withContext);
    if (parsed.success) {
      const clean = sanitizeTransaction(parsed.data, sender, body, receivedAt);
      if (clean) {
        transactions.push(clean);
      } else {
        secRejected++;
        if (info) info.rejected = (info.rejected ?? 0) + 1;
      }
    } else if (info) {
      info.invalid = (info.invalid ?? 0) + 1;
    }
  }

  if (info) info.parsed = transactions.length;
  if (config.strictParse && ((info?.badArgs ?? 0) > 0 || (info?.invalid ?? 0) > 0 || transactions.length + secRejected < message.tool_calls.length)) {
    throw new LlmUpstreamError('LLM tool call was unusable (invalid JSON or failed validation)');
  }
  return transactions;
}
