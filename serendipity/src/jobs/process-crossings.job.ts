// ============================================================
// Process Crossings Job — BullMQ Background Worker
// ============================================================
// This module sets up a BullMQ queue and worker for processing
// crossing computations in the background. If Redis is not
// available, crossing processing falls back to synchronous
// (handled in upload.routes.ts).
//
// This file is loaded conditionally — only when REDIS_URL is set.

import { Queue, Worker, Job } from 'bullmq';
import { config } from '../config/env';
import { IntersectionService } from '../services/intersection.service';
import { GeocodingService } from '../services/geocoding.service';
import { RoomService } from '../services/room.service';
import { RealtimeService } from '../services/realtime.service';
import { getSupabase } from '../config/supabase';
import { ProcessingJobData } from '../types';

const QUEUE_NAME = 'crossings';

let queue: Queue | null = null;
let worker: Worker | null = null;

/**
 * Initialize the BullMQ queue and worker.
 * Only call this if Redis is available.
 */
export function initProcessingQueue(): Queue {
  if (queue) return queue;

  const connection = {
    url: config.redis.url,
  };

  queue = new Queue(QUEUE_NAME, { connection });

  worker = new Worker(
    QUEUE_NAME,
    async (job: Job<ProcessingJobData>) => {
      const { roomId, firstMetDate } = job.data;
      const intersectionService = new IntersectionService();
      const geocodingService = new GeocodingService();
      const roomService = new RoomService();
      const realtimeService = new RealtimeService();
      const supabase = getSupabase();

      console.log(`[BullMQ] Processing job for room ${roomId}`);

      await realtimeService.broadcast(roomId, 'processing_started', {});

      // Note: In the BullMQ path, points would need to be passed
      // through a Redis-backed store instead of in-memory Map.
      // For V1, we use synchronous processing in upload.routes.ts.
      // This worker is the scaffold for when we add Redis persistence.

      await realtimeService.broadcast(roomId, 'processing_complete', {
        message: 'BullMQ worker processed the job',
      });
    },
    { connection },
  );

  worker.on('failed', (job, err) => {
    console.error(`[BullMQ] Job ${job?.id} failed:`, err.message);
  });

  worker.on('completed', (job) => {
    console.log(`[BullMQ] Job ${job.id} completed`);
  });

  console.log('✅ BullMQ worker initialized');
  return queue;
}

/**
 * Add a crossing processing job to the queue.
 */
export async function addProcessingJob(data: ProcessingJobData): Promise<void> {
  if (!queue) {
    throw new Error('Processing queue not initialized');
  }
  await queue.add('process-crossings', data, {
    removeOnComplete: 100,
    removeOnFail: 50,
    attempts: 3,
    backoff: { type: 'exponential', delay: 5000 },
  });
}

export { queue, worker };
