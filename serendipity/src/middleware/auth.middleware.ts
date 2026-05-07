// ============================================================
// Auth Middleware — JWT Session Verification
// ============================================================

import { Request, Response, NextFunction } from 'express';
import { verifySessionToken } from '../utils/crypto';
import { AuthService } from '../services/auth.service';

// Extend Express Request type to include the authenticated user
declare global {
  namespace Express {
    interface Request {
      user?: {
        id: string;
        email?: string;
      };
    }
  }
}

const authService = new AuthService();

/**
 * Middleware that verifies the JWT session token.
 * Token can be in:
 *   1. Authorization: Bearer <token>
 *   2. Cookie: session=<token>
 *   3. Query: ?token=<token> (for testing only)
 */
export async function requireAuth(
  req: Request,
  res: Response,
  next: NextFunction,
): Promise<void> {
  let token: string | undefined;

  // Check Authorization header
  const authHeader = req.headers.authorization;
  if (authHeader?.startsWith('Bearer ')) {
    token = authHeader.slice(7);
  }

  // Check cookie
  if (!token && req.cookies?.session) {
    token = req.cookies.session;
  }

  // Check query param (dev/testing only)
  if (!token && typeof req.query.token === 'string') {
    token = req.query.token;
  }

  if (!token) {
    res.status(401).json({ success: false, error: 'Authentication required' });
    return;
  }

  const payload = verifySessionToken(token);
  if (!payload) {
    res.status(401).json({ success: false, error: 'Invalid or expired session' });
    return;
  }

  // Attach user to request
  req.user = {
    id: payload.userId,
    email: payload.email,
  };

  next();
}

/**
 * Optional auth — attaches user if token is present, but doesn't reject.
 */
export async function optionalAuth(
  req: Request,
  res: Response,
  next: NextFunction,
): Promise<void> {
  let token: string | undefined;

  const authHeader = req.headers.authorization;
  if (authHeader?.startsWith('Bearer ')) {
    token = authHeader.slice(7);
  }
  if (!token && req.cookies?.session) {
    token = req.cookies.session;
  }

  if (token) {
    const payload = verifySessionToken(token);
    if (payload) {
      req.user = {
        id: payload.userId,
        email: payload.email,
      };
    }
  }

  next();
}
