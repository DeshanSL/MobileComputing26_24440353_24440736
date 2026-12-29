import express, { Request, Response, NextFunction } from 'express';
import { config } from './config';
// Firebase must be initialized before routes import store
import './firebase';
import smsRouter from './routes/sms';
import transactionsRouter from './routes/transactions';
import { requestMetrics } from './metrics';
import { securityHeaders, globalLimiter } from './security';

const app = express();
app.disable('x-powered-by');
app.use(requestMetrics); // no-op unless METRICS_LOG is set
app.use(securityHeaders);
app.get('/health', (_req, res) => res.json({ status: 'ok' }));
app.use(globalLimiter);
app.use(express.json({ limit: config.maxJsonBytes }));
app.use('/sms', smsRouter);
app.use('/transactions', transactionsRouter);

// Global error handler
app.use((err: Error & { status?: number; type?: string }, _req: Request, res: Response, _next: NextFunction) => {
  // Client mistakes from the body parser (malformed JSON, body too large) are 4xx, not server errors.
  if (err.status && err.status >= 400 && err.status < 500) {
    res.status(err.status).json({ error: err.type === 'entity.too.large' ? 'Request body too large' : 'Bad request' });
    return;
  }
  console.error(err.stack ?? err.message);
  res.status(500).json({ error: 'Internal server error' });
});

app.listen(config.port, () => {
  console.log(`budgetlk server listening on port ${config.port}`);
});
