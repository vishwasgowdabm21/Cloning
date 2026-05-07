-- ============================================================
-- Serendipity — Supabase Database Schema
-- ============================================================
-- Run this in the Supabase SQL Editor to create all tables.
-- This is the ONLY place raw location data is persisted
-- (as crossing events, NOT raw GPS points).

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ==================== USERS ====================
CREATE TABLE IF NOT EXISTS users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  google_id TEXT UNIQUE NOT NULL,
  email TEXT,
  display_name TEXT,
  avatar_url TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- ==================== ROOMS ====================
CREATE TABLE IF NOT EXISTS rooms (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  code CHAR(6) UNIQUE NOT NULL,
  creator_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  partner_id UUID REFERENCES users(id) ON DELETE SET NULL,
  first_met_date DATE NOT NULL,
  status TEXT DEFAULT 'waiting' CHECK (status IN ('waiting','paired','uploading','processing','complete')),
  creator_upload_done BOOLEAN DEFAULT FALSE,
  partner_upload_done BOOLEAN DEFAULT FALSE,
  creator_point_count INTEGER DEFAULT 0,
  partner_point_count INTEGER DEFAULT 0,
  is_premium BOOLEAN DEFAULT FALSE,
  created_at TIMESTAMPTZ DEFAULT now(),
  expires_at TIMESTAMPTZ DEFAULT (now() + INTERVAL '30 days')
);

-- ==================== CROSSINGS ====================
-- The ONLY location data we persist. NOT raw GPS arrays.
CREATE TABLE IF NOT EXISTS crossings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  room_id UUID NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
  latitude DOUBLE PRECISION NOT NULL,
  longitude DOUBLE PRECISION NOT NULL,
  crossing_date DATE NOT NULL,
  place_name TEXT,
  distance_meters DOUBLE PRECISION,
  score INTEGER CHECK (score BETWEEN 0 AND 100),
  overlap_count INTEGER DEFAULT 1,
  source TEXT DEFAULT 'photos' CHECK (source IN ('photos','zomato','manual')),
  person_a_photo_ids TEXT[] DEFAULT '{}',
  person_b_photo_ids TEXT[] DEFAULT '{}',
  created_at TIMESTAMPTZ DEFAULT now()
);

-- ==================== GEOCODE CACHE ====================
CREATE TABLE IF NOT EXISTS geocode_cache (
  grid_key TEXT PRIMARY KEY,
  place_name TEXT NOT NULL,
  cached_at TIMESTAMPTZ DEFAULT now()
);

-- ==================== INDEXES ====================
CREATE INDEX IF NOT EXISTS idx_rooms_code ON rooms(code);
CREATE INDEX IF NOT EXISTS idx_rooms_creator ON rooms(creator_id);
CREATE INDEX IF NOT EXISTS idx_rooms_partner ON rooms(partner_id);
CREATE INDEX IF NOT EXISTS idx_crossings_room ON crossings(room_id);
CREATE INDEX IF NOT EXISTS idx_crossings_score ON crossings(room_id, score DESC);
CREATE INDEX IF NOT EXISTS idx_users_google_id ON users(google_id);

-- ==================== ROW LEVEL SECURITY ====================
-- Enable RLS on all tables
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE rooms ENABLE ROW LEVEL SECURITY;
ALTER TABLE crossings ENABLE ROW LEVEL SECURITY;
ALTER TABLE geocode_cache ENABLE ROW LEVEL SECURITY;

-- Service role can do everything (used by the backend)
-- These policies allow the service_role key to bypass RLS
CREATE POLICY "Service role full access on users"
  ON users FOR ALL
  USING (true)
  WITH CHECK (true);

CREATE POLICY "Service role full access on rooms"
  ON rooms FOR ALL
  USING (true)
  WITH CHECK (true);

CREATE POLICY "Service role full access on crossings"
  ON crossings FOR ALL
  USING (true)
  WITH CHECK (true);

CREATE POLICY "Service role full access on geocode_cache"
  ON geocode_cache FOR ALL
  USING (true)
  WITH CHECK (true);

-- ==================== REALTIME ====================
-- Enable realtime for rooms table (for status change broadcasts)
ALTER PUBLICATION supabase_realtime ADD TABLE rooms;
