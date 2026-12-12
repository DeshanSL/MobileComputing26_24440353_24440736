import { Request, Response, NextFunction } from 'express';
import { OAuth2Client } from 'google-auth-library';
import { config } from '../config';

const oauthClient = new OAuth2Client(config.google.clientId);

export async function requireAuth(req: Request, res: Response, next: NextFunction): Promise<void> {
  const header = req.headers.authorization ?? '';
  const token = header.startsWith('Bearer ') ? header.slice(7) : '';

  if (!token) {
    res.status(401).json({ error: 'Unauthorized' });
    return;
  }

  // Accept static dev token if configured (useful for curl testing)
  if (config.apiToken && token === config.apiToken) {
    console.log('[auth] static API token accepted');
    next();
    return;
  }

  // Verify Google ID token from the Android app
  try {
    const ticket = await oauthClient.verifyIdToken({
      idToken: token,
      audience: config.google.clientId,
    });
    const payload = ticket.getPayload();
    if (!payload) throw new Error('Empty payload');
    const email = payload.email ?? '';
    console.log(`[auth] verified Google token for ${email}`);
    (req as Request & { user: { email: string } }).user = { email };
    next();
  } catch (err) {
    console.error('[auth] token verification failed:', err);
    res.status(401).json({ error: 'Unauthorized' });
  }
}
