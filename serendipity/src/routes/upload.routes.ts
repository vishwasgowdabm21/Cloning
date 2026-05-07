// ============================================================
// Upload Routes — Takeout ZIP + Direct Photo Upload
// ============================================================

import { Router } from 'express';
import multer from 'multer';
import { TakeoutParserService } from '../services/takeout-parser.service';
import { ExifExtractorService } from '../services/exif-extractor.service';
import { RoomService } from '../services/room.service';
import { RealtimeService } from '../services/realtime.service';
import { IntersectionService } from '../services/intersection.service';
import { GeocodingService } from '../services/geocoding.service';
import { requireAuth } from '../middleware/auth.middleware';
import { asyncHandler } from '../middleware/error.middleware';
import { getSupabase } from '../config/supabase';
import { LocationPoint } from '../types';

const router = Router();
const takeoutParser = new TakeoutParserService();
const exifExtractor = new ExifExtractorService();
const roomService = new RoomService();
const realtimeService = new RealtimeService();
const intersectionService = new IntersectionService();
const geocodingService = new GeocodingService();

// Multer config: store in memory (never write to disk)
const uploadTakeout = multer({
  storage: multer.memoryStorage(),
  limits: {
    fileSize: 5 * 1024 * 1024 * 1024, // 5GB max for Takeout ZIPs
  },
  fileFilter: (req, file, cb) => {
    if (file.mimetype === 'application/zip' || file.originalname.endsWith('.zip')) {
      cb(null, true);
    } else {
      cb(new Error('Only ZIP files are accepted for Takeout upload'));
    }
  },
});

const uploadPhotos = multer({
  storage: multer.memoryStorage(),
  limits: {
    fileSize: 50 * 1024 * 1024, // 50MB per photo
    files: 500, // Max 500 photos at once
  },
  fileFilter: (req, file, cb) => {
    const allowed = ['image/jpeg', 'image/png', 'image/heic', 'image/heif', 'image/tiff', 'image/webp'];
    if (allowed.includes(file.mimetype)) {
      cb(null, true);
    } else {
      cb(new Error(`Unsupported image type: ${file.mimetype}`));
    }
  },
});

// In-memory store for location points during processing
// Key: `${roomId}:${userId}` → LocationPoint[]
const pointStore = new Map<string, LocationPoint[]>();

/**
 * POST /upload/takeout
 * Upload a Google Takeout ZIP file.
 * Query params: ?roomId=<uuid>
 */
router.post(
  '/takeout',
  requireAuth,
  uploadTakeout.single('file'),
  asyncHandler(async (req, res) => {
    const { roomId } = req.query;
    if (!roomId || typeof roomId !== 'string') {
      res.status(400).json({ success: false, error: 'roomId query param is required' });
      return;
    }

    if (!req.file) {
      res.status(400).json({ success: false, error: 'No ZIP file uploaded' });
      return;
    }

    // Verify room membership
    const room = await roomService.getRoomById(roomId);
    if (!room) {
      res.status(404).json({ success: false, error: 'Room not found' });
      return;
    }
    if (room.creatorId !== req.user!.id && room.partnerId !== req.user!.id) {
      res.status(403).json({ success: false, error: 'Not a member of this room' });
      return;
    }

    // Broadcast upload started
    await realtimeService.broadcast(roomId, 'upload_started', { userId: req.user!.id });

    // Parse the ZIP — this processes in memory and extracts only GPS metadata
    const result = await takeoutParser.parseZipBuffer(
      req.file.buffer,
      async (pct, msg) => {
        await realtimeService.broadcast(roomId, 'upload_progress', {
          userId: req.user!.id,
          percentage: pct,
          message: msg,
        });
      },
    );

    // Store points in memory for later intersection processing
    const storeKey = `${roomId}:${req.user!.id}`;
    pointStore.set(storeKey, result.points);

    // Mark upload complete in room
    const updatedRoom = await roomService.markUploadComplete(
      roomId,
      req.user!.id,
      result.points.length,
    );

    // If both uploads are done, trigger processing automatically
    if (updatedRoom.status === 'processing') {
      // Fire and forget — don't block the response
      processRoomCrossings(roomId, updatedRoom).catch((err) => {
        console.error(`[Processing] Error for room ${roomId}:`, err);
      });
    }

    // Respond immediately with stats (ZIP buffer is GC'd after this)
    res.json({
      success: true,
      data: {
        totalPhotos: result.totalPhotos,
        photosWithGps: result.photosWithGps,
        dateRange: result.dateRange,
        pointsStored: result.points.length,
        roomStatus: updatedRoom.status,
      },
    });
  }),
);

/**
 * POST /upload/photos
 * Upload individual photos with EXIF data.
 * Query params: ?roomId=<uuid>
 */
router.post(
  '/photos',
  requireAuth,
  uploadPhotos.array('photos', 500),
  asyncHandler(async (req, res) => {
    const { roomId } = req.query;
    if (!roomId || typeof roomId !== 'string') {
      res.status(400).json({ success: false, error: 'roomId query param is required' });
      return;
    }

    const files = req.files as Express.Multer.File[];
    if (!files || files.length === 0) {
      res.status(400).json({ success: false, error: 'No photos uploaded' });
      return;
    }

    // Verify room membership
    const room = await roomService.getRoomById(roomId);
    if (!room) {
      res.status(404).json({ success: false, error: 'Room not found' });
      return;
    }
    if (room.creatorId !== req.user!.id && room.partnerId !== req.user!.id) {
      res.status(403).json({ success: false, error: 'Not a member of this room' });
      return;
    }

    // Broadcast upload started
    await realtimeService.broadcast(roomId, 'upload_started', { userId: req.user!.id });

    // Extract GPS from each photo
    const points = await exifExtractor.extractFromMultiple(
      files.map((f) => ({ buffer: f.buffer, fileName: f.originalname })),
      async (pct, msg) => {
        await realtimeService.broadcast(roomId, 'upload_progress', {
          userId: req.user!.id,
          percentage: pct,
          message: msg,
        });
      },
    );

    // Store points in memory
    const storeKey = `${roomId}:${req.user!.id}`;
    const existing = pointStore.get(storeKey) || [];
    pointStore.set(storeKey, [...existing, ...points]);

    // Mark upload complete
    const totalPoints = (existing.length || 0) + points.length;
    const updatedRoom = await roomService.markUploadComplete(
      roomId,
      req.user!.id,
      totalPoints,
    );

    // If both uploads are done, trigger processing
    if (updatedRoom.status === 'processing') {
      processRoomCrossings(roomId, updatedRoom).catch((err) => {
        console.error(`[Processing] Error for room ${roomId}:`, err);
      });
    }

    res.json({
      success: true,
      data: {
        totalPhotos: files.length,
        photosWithGps: points.length,
        pointsStored: totalPoints,
        roomStatus: updatedRoom.status,
      },
    });
  }),
);

/**
 * POST /upload/points
 * Accept pre-parsed location points (from client-side Uber/CSV/JSON parsing).
 * Body: { points: LocationPoint[], source: string }
 * Query params: ?roomId=<uuid>
 */
router.post(
  '/points',
  requireAuth,
  asyncHandler(async (req, res) => {
    const { roomId } = req.query;
    if (!roomId || typeof roomId !== 'string') {
      res.status(400).json({ success: false, error: 'roomId query param is required' });
      return;
    }

    const { points, source } = req.body;
    if (!points || !Array.isArray(points) || points.length === 0) {
      res.status(400).json({ success: false, error: 'No location points provided' });
      return;
    }

    // Verify room membership
    const room = await roomService.getRoomById(roomId);
    if (!room) {
      res.status(404).json({ success: false, error: 'Room not found' });
      return;
    }
    if (room.creatorId !== req.user!.id && room.partnerId !== req.user!.id) {
      res.status(403).json({ success: false, error: 'Not a member of this room' });
      return;
    }

    // Validate and sanitize points
    const validPoints: LocationPoint[] = points
      .filter((p: any) => {
        return (
          typeof p.latitude === 'number' &&
          typeof p.longitude === 'number' &&
          typeof p.timestamp === 'number' &&
          Math.abs(p.latitude) <= 90 &&
          Math.abs(p.longitude) <= 180 &&
          !(p.latitude === 0 && p.longitude === 0)
        );
      })
      .map((p: any) => ({
        latitude: p.latitude,
        longitude: p.longitude,
        timestamp: p.timestamp,
        date: p.date || new Date(p.timestamp * 1000).toISOString().split('T')[0],
        source: (source || p.source || 'manual') as 'photos' | 'zomato' | 'manual',
        photoId: p.photoId || `${source}_${p.timestamp}`,
        metadata: p.metadata,
      }));

    // Store points in memory
    const storeKey = `${roomId}:${req.user!.id}`;
    const existing = pointStore.get(storeKey) || [];
    pointStore.set(storeKey, [...existing, ...validPoints]);

    const totalPoints = existing.length + validPoints.length;

    // Mark upload complete
    const updatedRoom = await roomService.markUploadComplete(
      roomId,
      req.user!.id,
      totalPoints,
    );

    // If both uploads are done, trigger processing
    if (updatedRoom.status === 'processing') {
      processRoomCrossings(roomId, updatedRoom).catch((err) => {
        console.error(`[Processing] Error for room ${roomId}:`, err);
      });
    }

    res.json({
      success: true,
      data: {
        pointsReceived: validPoints.length,
        pointsRejected: points.length - validPoints.length,
        totalPointsStored: totalPoints,
        source: source || 'manual',
        roomStatus: updatedRoom.status,
      },
    });
  }),
);

/**
 * Process crossing computation for a room (runs in background).
 * Called automatically when both users have completed their upload.
 */
async function processRoomCrossings(roomId: string, room: any): Promise<void> {
  console.log(`[Processing] Starting crossing computation for room ${roomId}`);
  const supabase = getSupabase();

  try {
    await realtimeService.broadcast(roomId, 'processing_started', {});

    // Get points from memory store
    const creatorKey = `${roomId}:${room.creatorId}`;
    const partnerKey = `${roomId}:${room.partnerId}`;

    const pointsA = pointStore.get(creatorKey);
    const pointsB = pointStore.get(partnerKey);

    if (!pointsA || !pointsB) {
      throw new Error('Location points not found in memory. Please re-upload.');
    }

    // Run THE algorithm
    const result = intersectionService.findCrossings(
      pointsA,
      pointsB,
      room.firstMetDate,
      async (pct, msg) => {
        await realtimeService.broadcastProgress(roomId, pct, msg);
      },
    );

    // Enrich with place names (reverse geocoding)
    if (result.crossings.length > 0) {
      await realtimeService.broadcastProgress(roomId, 90, 'Looking up place names...');
      await geocodingService.enrichCrossings(result.crossings);
    }

    // Store crossings in database
    if (result.crossings.length > 0) {
      const rows = result.crossings.map((c) => ({
        room_id: roomId,
        latitude: c.latitude,
        longitude: c.longitude,
        crossing_date: c.crossingDate,
        place_name: c.placeName || null,
        distance_meters: c.distanceMeters,
        score: c.score,
        overlap_count: c.overlapCount,
        source: c.source,
        person_a_photo_ids: c.personAPhotoIds,
        person_b_photo_ids: c.personBPhotoIds,
      }));

      const { error } = await supabase.from('crossings').insert(rows);
      if (error) {
        console.error('[Processing] Failed to insert crossings:', error.message);
      }
    }

    // Update room status to complete
    await roomService.updateRoomStatus(roomId, { status: 'complete' });

    // Broadcast completion
    await realtimeService.broadcast(roomId, 'processing_complete', {
      crossingCount: result.crossings.length,
      stats: result.stats,
    });

    // Clean up memory
    pointStore.delete(creatorKey);
    pointStore.delete(partnerKey);

    console.log(`[Processing] Room ${roomId} complete: ${result.crossings.length} crossings found`);
  } catch (error) {
    console.error(`[Processing] Room ${roomId} failed:`, error);
    await realtimeService.broadcast(roomId, 'error', {
      message: error instanceof Error ? error.message : 'Processing failed',
    });
  }
}

export default router;
