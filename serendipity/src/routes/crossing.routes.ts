// ============================================================
// Crossing Routes — Retrieve Computed Crossings
// ============================================================

import { Router } from 'express';
import { getSupabase } from '../config/supabase';
import { RoomService } from '../services/room.service';
import { requireAuth } from '../middleware/auth.middleware';
import { asyncHandler } from '../middleware/error.middleware';
import { CrossingEvent } from '../types';

const router = Router();
const roomService = new RoomService();

/**
 * GET /crossings/:roomId
 * Get all crossings for a room.
 * Free tier: only returns the highest-scoring crossing.
 * Premium: returns all crossings.
 */
router.get(
  '/:roomId',
  requireAuth,
  asyncHandler(async (req, res) => {
    const { roomId } = req.params;

    // Verify room membership
    const room = await roomService.getRoomById(roomId);
    if (!room) {
      res.status(404).json({ success: false, error: 'Room not found' });
      return;
    }
    if (room.creatorId !== req.user!.id && room.partnerId !== req.user!.id) {
      res.status(403).json({ success: false, error: 'Not authorized' });
      return;
    }

    if (room.status !== 'complete') {
      res.json({
        success: true,
        data: {
          crossings: [],
          totalCount: 0,
          status: room.status,
          isPremium: room.isPremium,
          message: `Room is currently: ${room.status}`,
        },
      });
      return;
    }

    // Fetch all crossings from database
    const supabase = getSupabase();
    const { data: rows, error } = await supabase
      .from('crossings')
      .select()
      .eq('room_id', roomId)
      .order('score', { ascending: false });

    if (error) {
      res.status(500).json({ success: false, error: 'Failed to fetch crossings' });
      return;
    }

    const allCrossings = (rows || []).map(mapCrossing);
    const totalCount = allCrossings.length;

    if (room.isPremium) {
      // Premium: return all crossings with full detail
      res.json({
        success: true,
        data: {
          crossings: allCrossings,
          totalCount,
          isPremium: true,
        },
      });
    } else {
      // Free tier: return only the highest-scoring crossing
      // All others are shown as locked (count visible, content hidden)
      const revealed = allCrossings.length > 0 ? [allCrossings[0]] : [];
      const locked = allCrossings.slice(1).map((c) => ({
        id: c.id,
        score: c.score,
        crossingDate: c.crossingDate,
        // Hide the actual location and details
        locked: true,
      }));

      res.json({
        success: true,
        data: {
          crossings: revealed,
          lockedCrossings: locked,
          totalCount,
          isPremium: false,
        },
      });
    }
  }),
);

/**
 * GET /crossings/:roomId/stats
 * Get crossing statistics without full data.
 */
router.get(
  '/:roomId/stats',
  requireAuth,
  asyncHandler(async (req, res) => {
    const { roomId } = req.params;

    const room = await roomService.getRoomById(roomId);
    if (!room) {
      res.status(404).json({ success: false, error: 'Room not found' });
      return;
    }
    if (room.creatorId !== req.user!.id && room.partnerId !== req.user!.id) {
      res.status(403).json({ success: false, error: 'Not authorized' });
      return;
    }

    const supabase = getSupabase();
    const { count, error } = await supabase
      .from('crossings')
      .select('*', { count: 'exact', head: true })
      .eq('room_id', roomId);

    if (error) {
      res.status(500).json({ success: false, error: 'Failed to fetch stats' });
      return;
    }

    res.json({
      success: true,
      data: {
        totalCrossings: count || 0,
        roomStatus: room.status,
        isPremium: room.isPremium,
      },
    });
  }),
);

function mapCrossing(row: Record<string, unknown>): CrossingEvent {
  return {
    id: row.id as string,
    roomId: row.room_id as string,
    latitude: row.latitude as number,
    longitude: row.longitude as number,
    crossingDate: row.crossing_date as string,
    placeName: (row.place_name as string) || undefined,
    distanceMeters: row.distance_meters as number,
    score: row.score as number,
    overlapCount: (row.overlap_count as number) || 1,
    source: (row.source as 'photos' | 'zomato' | 'manual') || 'photos',
    personAPhotoIds: (row.person_a_photo_ids as string[]) || [],
    personBPhotoIds: (row.person_b_photo_ids as string[]) || [],
  };
}

export default router;
