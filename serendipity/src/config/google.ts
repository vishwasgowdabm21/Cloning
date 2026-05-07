// ============================================================
// Google OAuth Configuration
// ============================================================

import { google } from 'googleapis';
import { config } from './env';

const oauth2Client = new google.auth.OAuth2(
  config.google.clientId,
  config.google.clientSecret,
  config.google.redirectUri,
);

// Scopes: identity only. We do NOT request photoslibrary.readonly
// because it was deprecated March 2025. We use Takeout upload instead.
const SCOPES = [
  'openid',
  'https://www.googleapis.com/auth/userinfo.email',
  'https://www.googleapis.com/auth/userinfo.profile',
];

export function getAuthUrl(): string {
  return oauth2Client.generateAuthUrl({
    access_type: 'offline',
    scope: SCOPES,
    prompt: 'consent', // Force consent to get refresh token
  });
}

export async function exchangeCodeForTokens(code: string) {
  const { tokens } = await oauth2Client.getToken(code);
  oauth2Client.setCredentials(tokens);
  return tokens;
}

export async function getUserProfile(accessToken: string) {
  const oauth2 = google.oauth2({ version: 'v2', auth: oauth2Client });
  oauth2Client.setCredentials({ access_token: accessToken });
  const { data } = await oauth2.userinfo.get();
  return {
    googleId: data.id!,
    email: data.email || '',
    displayName: data.name || '',
    avatarUrl: data.picture || '',
  };
}

export { oauth2Client };
