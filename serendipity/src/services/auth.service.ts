// ============================================================
// Auth Service — Google OAuth + Session Management
// ============================================================

import { getSupabase } from '../config/supabase';
import { exchangeCodeForTokens, getUserProfile } from '../config/google';
import { createSessionToken, verifySessionToken } from '../utils/crypto';
import { User, GoogleProfile, SessionPayload } from '../types';

export class AuthService {
  private supabase = getSupabase();

  /**
   * Exchange the Google OAuth authorization code for tokens,
   * fetch the user profile, upsert into the database,
   * and return a session JWT.
   */
  async handleCallback(code: string): Promise<{ user: User; token: string }> {
    // 1. Exchange code for tokens
    const tokens = await exchangeCodeForTokens(code);
    if (!tokens.access_token) {
      throw new Error('Failed to get access token from Google');
    }

    // 2. Fetch user profile from Google
    const profile = await getUserProfile(tokens.access_token);

    // 3. Upsert user in database
    const user = await this.upsertUser(profile);

    // 4. Create session JWT
    const token = createSessionToken(user.id, user.email);

    return { user, token };
  }

  /**
   * Insert or update a user based on their Google ID.
   */
  async upsertUser(profile: GoogleProfile): Promise<User> {
    const { data, error } = await this.supabase
      .from('users')
      .upsert(
        {
          google_id: profile.googleId,
          email: profile.email,
          display_name: profile.displayName,
          avatar_url: profile.avatarUrl,
        },
        { onConflict: 'google_id' }
      )
      .select()
      .single();

    if (error) {
      throw new Error(`Failed to upsert user: ${error.message}`);
    }

    return this.mapUser(data);
  }

  /**
   * Find a user by their internal UUID.
   */
  async getUserById(id: string): Promise<User | null> {
    const { data, error } = await this.supabase
      .from('users')
      .select()
      .eq('id', id)
      .single();

    if (error || !data) return null;
    return this.mapUser(data);
  }

  /**
   * Verify a session token and return the user.
   */
  async verifySession(token: string): Promise<User | null> {
    const payload = verifySessionToken(token);
    if (!payload) return null;
    return this.getUserById(payload.userId);
  }

  /**
   * Map a database row to the User type.
   */
  private mapUser(row: Record<string, unknown>): User {
    return {
      id: row.id as string,
      googleId: row.google_id as string,
      email: (row.email as string) || undefined,
      displayName: (row.display_name as string) || undefined,
      avatarUrl: (row.avatar_url as string) || undefined,
      createdAt: (row.created_at as string) || undefined,
    };
  }
}
