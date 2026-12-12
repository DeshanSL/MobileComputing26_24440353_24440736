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
  storeBackend,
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
