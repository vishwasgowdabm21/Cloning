// ============================================================
// Realtime Service — Supabase Realtime Broadcasts
// ============================================================

import { getSupabase } from '../config/supabase';
import { RealtimeEvent } from '../types';

export class RealtimeService {
  private supabase = getSupabase();

  /**
   * Broadcast an event to all subscribers of a room channel.
   * Channel name pattern: "room:{roomId}"
   */
  async broadcast(
    roomId: string,
    event: RealtimeEvent,
    data: Record<string, unknown> = {},
  ): Promise<void> {
    const channelName = `room:${roomId}`;

    try {
      const channel = this.supabase.channel(channelName);

      await channel.send({
        type: 'broadcast',
        event,
        payload: {
          roomId,
          event,
          data,
          timestamp: new Date().toISOString(),
        },
      });

      // Clean up the channel after sending
      await this.supabase.removeChannel(channel);
    } catch (error) {
      // Non-fatal — log but don't throw. Realtime is best-effort.
      console.warn(`[Realtime] Failed to broadcast ${event} to ${channelName}:`, error);
    }
  }

  /**
   * Broadcast processing progress update.
   */
  async broadcastProgress(
    roomId: string,
    percentage: number,
    message: string,
  ): Promise<void> {
    await this.broadcast(roomId, 'processing_progress', {
      percentage,
      message,
    });
  }
}
