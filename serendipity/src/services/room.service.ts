// ============================================================
// Room Service — Room Lifecycle Management
// ============================================================

import { getSupabase } from '../config/supabase';
import { generateRoomCode } from '../utils/crypto';
import { Room, RoomStatus } from '../types';
import { RealtimeService } from './realtime.service';

export class RoomService {
  private supabase = getSupabase();
  private realtime = new RealtimeService();

  /**
   * Create a new room with a unique 6-char invite code.
   */
  async createRoom(creatorId: string, firstMetDate: string): Promise<Room> {
    // Generate unique code with collision retry
    let code: string;
    let attempts = 0;
    do {
      code = generateRoomCode();
      const { data: existing } = await this.supabase
        .from('rooms')
        .select('id')
        .eq('code', code)
        .single();
      if (!existing) break;
      attempts++;
    } while (attempts < 10);

    if (attempts >= 10) {
      throw new Error('Failed to generate unique room code after 10 attempts');
    }

    const { data, error } = await this.supabase
      .from('rooms')
      .insert({
        code,
        creator_id: creatorId,
        first_met_date: firstMetDate,
        status: 'waiting' as RoomStatus,
      })
      .select()
      .single();

    if (error) {
      throw new Error(`Failed to create room: ${error.message}`);
    }

    return this.mapRoom(data);
  }

  /**
   * Join a room using the invite code.
   */
  async joinRoom(partnerId: string, code: string): Promise<Room> {
    // Find room by code
    const { data: room, error: findError } = await this.supabase
      .from('rooms')
      .select()
      .eq('code', code.toUpperCase())
      .single();

    if (findError || !room) {
      throw new Error('Room not found. Check the invite code.');
    }

    if (room.partner_id) {
      throw new Error('Room is already full.');
    }

    if (room.creator_id === partnerId) {
      throw new Error('You cannot join your own room.');
    }

    // Check if room has expired
    if (new Date(room.expires_at) < new Date()) {
      throw new Error('This room has expired.');
    }

    // Update room with partner
    const { data: updated, error: updateError } = await this.supabase
      .from('rooms')
      .update({
        partner_id: partnerId,
        status: 'paired' as RoomStatus,
      })
      .eq('id', room.id)
      .select()
      .single();

    if (updateError) {
      throw new Error(`Failed to join room: ${updateError.message}`);
    }

    // Broadcast partner joined event
    await this.realtime.broadcast(room.id, 'partner_joined', { partnerId });

    return this.mapRoom(updated);
  }

  /**
   * Get room by ID.
   */
  async getRoomById(roomId: string): Promise<Room | null> {
    const { data, error } = await this.supabase
      .from('rooms')
      .select()
      .eq('id', roomId)
      .single();

    if (error || !data) return null;
    return this.mapRoom(data);
  }

  /**
   * Get room by code.
   */
  async getRoomByCode(code: string): Promise<Room | null> {
    const { data, error } = await this.supabase
      .from('rooms')
      .select()
      .eq('code', code.toUpperCase())
      .single();

    if (error || !data) return null;
    return this.mapRoom(data);
  }

  /**
   * Get all rooms for a user (as creator or partner).
   */
  async getUserRooms(userId: string): Promise<Room[]> {
    const { data, error } = await this.supabase
      .from('rooms')
      .select()
      .or(`creator_id.eq.${userId},partner_id.eq.${userId}`)
      .order('created_at', { ascending: false });

    if (error || !data) return [];
    return data.map((row: Record<string, unknown>) => this.mapRoom(row));
  }

  /**
   * Update room status and upload progress.
   */
  async updateRoomStatus(
    roomId: string,
    updates: Partial<{
      status: RoomStatus;
      creator_upload_done: boolean;
      partner_upload_done: boolean;
      creator_point_count: number;
      partner_point_count: number;
    }>,
  ): Promise<Room> {
    const { data, error } = await this.supabase
      .from('rooms')
      .update(updates)
      .eq('id', roomId)
      .select()
      .single();

    if (error) {
      throw new Error(`Failed to update room: ${error.message}`);
    }

    return this.mapRoom(data);
  }

  /**
   * Mark a user's upload as complete and record point count.
   */
  async markUploadComplete(
    roomId: string,
    userId: string,
    pointCount: number,
  ): Promise<Room> {
    const room = await this.getRoomById(roomId);
    if (!room) throw new Error('Room not found');

    const isCreator = room.creatorId === userId;
    const updates: Record<string, unknown> = {};

    if (isCreator) {
      updates.creator_upload_done = true;
      updates.creator_point_count = pointCount;
    } else {
      updates.partner_upload_done = true;
      updates.partner_point_count = pointCount;
    }

    // If both uploads are done, transition to processing status
    const otherDone = isCreator ? room.partnerUploadDone : room.creatorUploadDone;
    if (otherDone) {
      updates.status = 'processing';
    } else {
      updates.status = 'uploading';
    }

    const updated = await this.updateRoomStatus(roomId, updates);

    // Broadcast upload complete
    await this.realtime.broadcast(roomId, 'upload_complete', {
      userId,
      pointCount,
      bothDone: otherDone,
    });

    return updated;
  }

  /**
   * Map a database row to the Room type.
   */
  private mapRoom(row: Record<string, unknown>): Room {
    return {
      id: row.id as string,
      code: row.code as string,
      creatorId: row.creator_id as string,
      partnerId: (row.partner_id as string) || undefined,
      firstMetDate: row.first_met_date as string,
      status: row.status as RoomStatus,
      creatorUploadDone: row.creator_upload_done as boolean,
      partnerUploadDone: row.partner_upload_done as boolean,
      creatorPointCount: (row.creator_point_count as number) || 0,
      partnerPointCount: (row.partner_point_count as number) || 0,
      isPremium: row.is_premium as boolean,
      createdAt: (row.created_at as string) || undefined,
      expiresAt: (row.expires_at as string) || undefined,
    };
  }
}
