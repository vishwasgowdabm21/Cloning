// ============================================================
// Serendipity — Type Definitions
// ============================================================

// --- Core Domain Types ---

export interface LocationPoint {
  latitude: number;
  longitude: number;
  timestamp: number;       // Unix epoch seconds
  date: string;            // ISO date string YYYY-MM-DD
  source: 'photos' | 'zomato' | 'manual';
  photoId?: string;        // Google Photos media item ID or filename
  metadata?: {
    title?: string;
    description?: string;
    restaurantName?: string; // Zomato-specific
  };
}

export interface CrossingEvent {
  id?: string;
  roomId: string;
  latitude: number;
  longitude: number;
  crossingDate: string;    // ISO date YYYY-MM-DD
  placeName?: string;
  distanceMeters: number;  // Closest approach distance
  score: number;           // 0-100 serendipity score
  overlapCount: number;    // Number of individual point overlaps in this cluster
  source: 'photos' | 'zomato' | 'manual';
  personAPhotoIds: string[];
  personBPhotoIds: string[];
}

export interface CrossingCandidate {
  pointA: LocationPoint;
  pointB: LocationPoint;
  distanceMeters: number;
}

// --- User & Auth Types ---

export interface User {
  id: string;
  googleId: string;
  email?: string;
  displayName?: string;
  avatarUrl?: string;
  createdAt?: string;
}

export interface GoogleProfile {
  googleId: string;
  email: string;
  displayName: string;
  avatarUrl: string;
}

export interface SessionPayload {
  userId: string;
  email?: string;
  iat?: number;
  exp?: number;
}

// --- Room Types ---

export type RoomStatus = 'waiting' | 'paired' | 'uploading' | 'processing' | 'complete';

export interface Room {
  id: string;
  code: string;
  creatorId: string;
  partnerId?: string;
  firstMetDate: string;    // ISO date YYYY-MM-DD
  status: RoomStatus;
  creatorUploadDone: boolean;
  partnerUploadDone: boolean;
  creatorPointCount: number;
  partnerPointCount: number;
  isPremium: boolean;
  createdAt?: string;
  expiresAt?: string;
}

export interface CreateRoomRequest {
  firstMetDate: string;    // ISO date YYYY-MM-DD
}

export interface JoinRoomRequest {
  code: string;
}

// --- Upload Types ---

export interface UploadProgress {
  phase: 'parsing' | 'extracting' | 'processing' | 'geocoding' | 'complete';
  percentage: number;
  message: string;
  pointsExtracted?: number;
}

export interface TakeoutParseResult {
  points: LocationPoint[];
  totalPhotos: number;
  photosWithGps: number;
  dateRange: {
    earliest: string;
    latest: string;
  };
}

// --- Processing Types ---

export interface ProcessingJobData {
  roomId: string;
  creatorId: string;
  partnerId: string;
  firstMetDate: string;
}

export interface IntersectionResult {
  crossings: CrossingEvent[];
  stats: {
    personAPoints: number;
    personBPoints: number;
    candidatePairs: number;
    clustersFound: number;
    processingTimeMs: number;
  };
}

// --- Realtime Event Types ---

export type RealtimeEvent =
  | 'partner_joined'
  | 'upload_started'
  | 'upload_progress'
  | 'upload_complete'
  | 'processing_started'
  | 'processing_progress'
  | 'processing_complete'
  | 'error';

export interface RealtimePayload {
  event: RealtimeEvent;
  roomId: string;
  userId?: string;
  data?: Record<string, unknown>;
}

// --- API Response Types ---

export interface ApiResponse<T = unknown> {
  success: boolean;
  data?: T;
  error?: string;
  message?: string;
}

// --- Spatial Index Types ---

export interface GridCell {
  key: string;
  points: LocationPoint[];
}
