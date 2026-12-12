import express, { Request, Response, NextFunction } from 'express';
import { config } from './config';
// Firebase must be initialized before routes import store
import './firebase';
import smsRouter from './routes/sms';
import transactionsRouter from './routes/transactions';
import { requestMetrics } from './metrics';

const app = express();
app.use(requestMetrics); // no-op unless METRICS_LOG is set
app.use(express.json());

app.get('/health', (_req, res) => res.json({ status: 'ok' }));
app.use('/sms', smsRouter);
app.use('/transactions', transactionsRouter);

// Global error handler
app.use((err: Error, _req: Request, res: Response, _next: NextFunction) => {
  console.error(err.stack ?? err.message);
  res.status(500).json({ error: 'Internal server error' });
});

app.listen(config.port, () => {
  console.log(`budgetlk server listening on port ${config.port}`);
});
