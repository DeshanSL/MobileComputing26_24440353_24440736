// Optional per-request metrics for experiments. Disabled unless METRICS_LOG is set to a file path,
// so default behaviour is unchanged. One JSON line is written per HTTP request when it ends.
//
// Handlers can add fields to the record through res.locals.trace (see routes/sms.ts).
// Lines are written synchronously so nothing is lost if the process is killed.
import fs from 'fs';
import path from 'path';
import { Request, Response, NextFunction } from 'express';

const file = process.env.METRICS_LOG ?? '';
export const metricsEnabled = file !== '';

let fd: number | null = null;
let seq = 0;

function write(rec: object): void {
  if (fd === null) {
    fs.mkdirSync(path.dirname(path.resolve(file)), { recursive: true });
    fd = fs.openSync(file, 'a');
  }
  fs.writeSync(fd, JSON.stringify(rec) + '\n');
}

export type Trace = Record<string, unknown>;

export function requestMetrics(req: Request, res: Response, next: NextFunction): void {
  if (!metricsEnabled) return next();
  const t0 = performance.now();
  const id = ++seq;
  const tr: Trace = {};
  res.locals.trace = tr;
  let done = false;
  res.on('close', () => {
    if (done) return;
    done = true;
    write({
      ts: new Date().toISOString(),
      id,
      method: req.method,
      path: req.originalUrl.split('?')[0],
      status: res.statusCode,
      aborted: !res.writableFinished, // client gave up before the response was sent
      total_ms: Math.round((performance.now() - t0) * 100) / 100,
      req_bytes: Number(req.headers['content-length'] ?? 0),
      res_bytes: Number(res.getHeader('content-length') ?? 0),
      ...tr,
    });
  });
  next();
}

export function round(ms: number): number {
  return Math.round(ms * 100) / 100;
}
