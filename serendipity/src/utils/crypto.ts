// ============================================================
// Crypto Utilities — Token encryption/JWT helpers
// ============================================================

import jwt from 'jsonwebtoken';
import crypto from 'crypto';
import { config } from '../config/env';
import { SessionPayload } from '../types';

/**
 * Create a signed JWT token for user sessions.
 */
export function createSessionToken(userId: string, email?: string): string {
  const payload: SessionPayload = { userId, email };
  return jwt.sign(payload, config.jwt.secret, {
    expiresIn: config.jwt.expiresIn,
  });
}

/**
 * Verify and decode a JWT session token.
 * Returns null if invalid or expired.
 */
export function verifySessionToken(token: string): SessionPayload | null {
  try {
    return jwt.verify(token, config.jwt.secret) as SessionPayload;
  } catch {
    return null;
  }
}

/**
 * Generate a cryptographically secure random room code.
 * 6 uppercase characters, avoiding ambiguous chars (0/O, 1/I/L).
 */
export function generateRoomCode(): string {
  const CHARSET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'; // No 0,O,1,I,L
  const bytes = crypto.randomBytes(6);
  let code = '';
  for (let i = 0; i < 6; i++) {
    code += CHARSET[bytes[i] % CHARSET.length];
  }
  return code;
}

/**
 * Generate a random ID string.
 */
export function generateId(): string {
  return crypto.randomUUID();
}
