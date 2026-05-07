// ============================================================
// Auth Routes — Google OAuth Flow
// ============================================================

import { Router } from 'express';
import { getAuthUrl } from '../config/google';
import { AuthService } from '../services/auth.service';
import { requireAuth } from '../middleware/auth.middleware';
import { asyncHandler } from '../middleware/error.middleware';

const router = Router();
const authService = new AuthService();

/**
 * GET /auth/google
 * Redirect user to Google OAuth consent screen.
 */
router.get('/google', (req, res) => {
  const url = getAuthUrl();
  res.redirect(url);
});

/**
 * GET /auth/google/callback
 * Handle the OAuth callback from Google.
 * Sets a session cookie and redirects to frontend.
 */
router.get(
  '/google/callback',
  asyncHandler(async (req, res) => {
    const { code } = req.query;

    if (!code || typeof code !== 'string') {
      res.status(400).json({ success: false, error: 'Missing authorization code' });
      return;
    }

    const { user, token } = await authService.handleCallback(code);

    // Set session cookie (httpOnly, secure in production)
    res.cookie('session', token, {
      httpOnly: true,
      secure: process.env.NODE_ENV === 'production',
      sameSite: 'lax',
      maxAge: 7 * 24 * 60 * 60 * 1000, // 7 days
    });

    // Redirect to frontend with token in query (for SPA pickup)
    res.redirect(`/?token=${token}`);
  }),
);

/**
 * GET /auth/me
 * Return the current authenticated user.
 */
router.get(
  '/me',
  requireAuth,
  asyncHandler(async (req, res) => {
    const user = await authService.getUserById(req.user!.id);
    if (!user) {
      res.status(404).json({ success: false, error: 'User not found' });
      return;
    }
    res.json({ success: true, data: user });
  }),
);

/**
 * POST /auth/logout
 * Clear the session cookie.
 */
router.post('/logout', (req, res) => {
  res.clearCookie('session');
  res.json({ success: true, message: 'Logged out' });
});

export default router;
