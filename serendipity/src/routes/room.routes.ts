// ============================================================
// Room Routes — Create, Join, Status
// ============================================================

import { Router } from 'express';
import { RoomService } from '../services/room.service';
import { requireAuth } from '../middleware/auth.middleware';
import { asyncHandler } from '../middleware/error.middleware';

const router = Router();
const roomService = new RoomService();

/**
 * POST /rooms
 * Create a new room. Requires: { firstMetDate: "YYYY-MM-DD" }
 */
router.post(
  '/',
  requireAuth,
  asyncHandler(async (req, res) => {
    const { firstMetDate } = req.body;

    if (!firstMetDate) {
      res.status(400).json({ success: false, error: 'firstMetDate is required (YYYY-MM-DD)' });
      return;
    }

    // Validate date format
    const dateRegex = /^\d{4}-\d{2}-\d{2}$/;
    if (!dateRegex.test(firstMetDate)) {
      res.status(400).json({ success: false, error: 'firstMetDate must be YYYY-MM-DD format' });
      return;
    }

    const room = await roomService.createRoom(req.user!.id, firstMetDate);
    res.status(201).json({ success: true, data: room });
  }),
);

/**
 * POST /rooms/join
 * Join a room with an invite code. Requires: { code: "ABCDEF" }
 */
router.post(
  '/join',
  requireAuth,
  asyncHandler(async (req, res) => {
    const { code } = req.body;

    if (!code || typeof code !== 'string') {
      res.status(400).json({ success: false, error: 'Room code is required' });
      return;
    }

    if (code.length !== 6) {
      res.status(400).json({ success: false, error: 'Room code must be 6 characters' });
      return;
    }

    const room = await roomService.joinRoom(req.user!.id, code);
    res.json({ success: true, data: room });
  }),
);

/**
 * GET /rooms/:id
 * Get room details including partner info and upload status.
 */
router.get(
  '/:id',
  requireAuth,
  asyncHandler(async (req, res) => {
    const room = await roomService.getRoomById(req.params.id);
    if (!room) {
      res.status(404).json({ success: false, error: 'Room not found' });
      return;
    }

    // Verify the requesting user is in this room
    if (room.creatorId !== req.user!.id && room.partnerId !== req.user!.id) {
      res.status(403).json({ success: false, error: 'Not authorized to view this room' });
      return;
    }

    res.json({ success: true, data: room });
  }),
);

/**
 * GET /rooms/code/:code
 * Get room details by invite code (for joining flow).
 */
router.get(
  '/code/:code',
  requireAuth,
  asyncHandler(async (req, res) => {
    const room = await roomService.getRoomByCode(req.params.code);
    if (!room) {
      res.status(404).json({ success: false, error: 'Room not found' });
      return;
    }
    res.json({ success: true, data: room });
  }),
);

/**
 * GET /rooms
 * List all rooms for the current user.
 */
router.get(
  '/',
  requireAuth,
  asyncHandler(async (req, res) => {
    const rooms = await roomService.getUserRooms(req.user!.id);
    res.json({ success: true, data: rooms });
  }),
);

export default router;
