// ============================================================
// Supabase Client — Service Role (bypasses RLS)
// ============================================================

import { createClient, SupabaseClient } from '@supabase/supabase-js';
import { config } from './env';

let supabaseInstance: SupabaseClient | null = null;

export function getSupabase(): SupabaseClient {
  if (!supabaseInstance) {
    supabaseInstance = createClient(config.supabase.url, config.supabase.serviceKey, {
      auth: {
        autoRefreshToken: false,
        persistSession: false,
      },
    });
    console.log('✅ Supabase client initialized');
  }
  return supabaseInstance;
}

// Anon client for frontend-facing operations (respects RLS)
let supabaseAnonInstance: SupabaseClient | null = null;

export function getSupabaseAnon(): SupabaseClient {
  if (!supabaseAnonInstance) {
    supabaseAnonInstance = createClient(config.supabase.url, config.supabase.anonKey);
  }
  return supabaseAnonInstance;
}
