// ============================================================
// Intersection Service — THE Algorithm
// ============================================================
// Takes two arrays of LocationPoints, finds temporal+spatial
// overlaps before the first meeting date, clusters them,
// scores them, and returns CrossingEvents.
//
// Performance: O(n × k) where k = avg points per grid cell
// neighborhood, NOT O(n × m) brute force.
//
// Expected: 500k points × 400k points → ~5-10s

import { LocationPoint, CrossingEvent, CrossingCandidate, IntersectionResult } from '../types';
import { SpatialGridIndex } from '../utils/grid-index';
import { haversineDistance, quickDistanceMeters } from '../utils/haversine';

// --- Configuration Constants ---

/** Maximum distance (meters) between two points to be a crossing candidate */
const PROXIMITY_THRESHOLD_METERS = 200;

/** Maximum time difference (seconds) for same-day crossing — 24 hours */
const TIME_THRESHOLD_SECONDS = 24 * 60 * 60;

/** Clustering: max distance (meters) to merge crossings */
const CLUSTER_DISTANCE_METERS = 500;

/** Clustering: max time difference (seconds) to merge crossings — 3 hours */
const CLUSTER_TIME_SECONDS = 3 * 60 * 60;

/** Pre-filter distance using quick Euclidean approximation (slightly larger than threshold) */
const PREFILTER_DISTANCE_METERS = 300;

// --- Scoring Weights ---
const WEIGHT_DATE = 0.4;      // How far before first meeting (earlier = more dramatic)
const WEIGHT_SPATIAL = 0.3;   // How close they were (closer = higher)
const WEIGHT_FREQUENCY = 0.3; // How many individual overlaps in this cluster

export class IntersectionService {
  /**
   * Find all crossing events between two people's location histories.
   *
   * @param pointsA - Person A's location points
   * @param pointsB - Person B's location points
   * @param firstMetDate - ISO date string YYYY-MM-DD
   * @param onProgress - Progress callback
   * @returns Crossing events sorted by score (highest first)
   */
  findCrossings(
    pointsA: LocationPoint[],
    pointsB: LocationPoint[],
    firstMetDate: string,
    onProgress?: (pct: number, msg: string) => void,
  ): IntersectionResult {
    const startTime = performance.now();

    // --- Step 1: Filter by date ---
    onProgress?.(10, 'Filtering points before first meeting date...');
    const cutoffTimestamp = new Date(firstMetDate).getTime() / 1000;
    const filteredA = pointsA.filter((p) => p.timestamp < cutoffTimestamp);
    const filteredB = pointsB.filter((p) => p.timestamp < cutoffTimestamp);

    console.log(`[Intersection] After date filter: A=${filteredA.length}, B=${filteredB.length}`);

    if (filteredA.length === 0 || filteredB.length === 0) {
      return {
        crossings: [],
        stats: {
          personAPoints: filteredA.length,
          personBPoints: filteredB.length,
          candidatePairs: 0,
          clustersFound: 0,
          processingTimeMs: performance.now() - startTime,
        },
      };
    }

    // --- Step 2: Build spatial grid index for Person B ---
    onProgress?.(25, 'Building spatial index...');
    const gridIndex = new SpatialGridIndex();
    gridIndex.bulkInsert(filteredB);
    console.log(`[Intersection] Grid index: ${gridIndex.stats().cells} cells, ${gridIndex.stats().avgPointsPerCell.toFixed(1)} avg pts/cell`);

    // --- Step 3: Find candidate pairs ---
    onProgress?.(40, 'Finding spatial-temporal overlaps...');
    const candidates: CrossingCandidate[] = [];

    for (let i = 0; i < filteredA.length; i++) {
      const pointA = filteredA[i];

      // Query the grid for nearby Person B points
      const nearbyB = gridIndex.queryNeighborhood(pointA.latitude, pointA.longitude);

      for (const pointB of nearbyB) {
        // --- Step 4: Apply distance and time thresholds ---

        // Quick pre-filter using Euclidean approximation (faster than Haversine)
        const quickDist = quickDistanceMeters(
          pointA.latitude, pointA.longitude,
          pointB.latitude, pointB.longitude,
        );
        if (quickDist > PREFILTER_DISTANCE_METERS) continue;

        // Time check: must be on the same calendar day (within 24h)
        const timeDiff = Math.abs(pointA.timestamp - pointB.timestamp);
        if (timeDiff > TIME_THRESHOLD_SECONDS) continue;

        // Precise distance check using Haversine
        const distance = haversineDistance(
          pointA.latitude, pointA.longitude,
          pointB.latitude, pointB.longitude,
        );
        if (distance > PROXIMITY_THRESHOLD_METERS) continue;

        candidates.push({ pointA, pointB, distanceMeters: distance });
      }

      // Progress update every 10%
      if (i % Math.max(1, Math.floor(filteredA.length / 10)) === 0) {
        const pct = 40 + Math.round((i / filteredA.length) * 30);
        onProgress?.(pct, `Scanning: ${i}/${filteredA.length} points, ${candidates.length} matches found`);
      }
    }

    console.log(`[Intersection] Candidate pairs: ${candidates.length}`);

    if (candidates.length === 0) {
      return {
        crossings: [],
        stats: {
          personAPoints: filteredA.length,
          personBPoints: filteredB.length,
          candidatePairs: 0,
          clustersFound: 0,
          processingTimeMs: performance.now() - startTime,
        },
      };
    }

    // --- Step 5: Cluster nearby crossings ---
    onProgress?.(75, 'Clustering crossing events...');
    const clusters = this.clusterCandidates(candidates);
    console.log(`[Intersection] Clusters: ${clusters.length}`);

    // --- Step 6: Score each crossing ---
    onProgress?.(85, 'Scoring crossings...');
    const crossings = clusters.map((cluster) =>
      this.scoreCluster(cluster, firstMetDate, filteredA[0]?.timestamp || 0),
    );

    // Sort by score descending
    crossings.sort((a, b) => b.score - a.score);

    const processingTimeMs = performance.now() - startTime;
    console.log(`[Intersection] Complete: ${crossings.length} crossings in ${processingTimeMs.toFixed(0)}ms`);
    onProgress?.(100, `Found ${crossings.length} crossing events`);

    return {
      crossings,
      stats: {
        personAPoints: filteredA.length,
        personBPoints: filteredB.length,
        candidatePairs: candidates.length,
        clustersFound: clusters.length,
        processingTimeMs,
      },
    };
  }

  /**
   * Cluster nearby candidate pairs into crossing events.
   * Uses a simple single-linkage approach: merge pairs that are
   * within CLUSTER_DISTANCE_METERS and CLUSTER_TIME_SECONDS.
   */
  private clusterCandidates(candidates: CrossingCandidate[]): CrossingCandidate[][] {
    // Sort by timestamp for efficient clustering
    const sorted = [...candidates].sort(
      (a, b) => a.pointA.timestamp - b.pointA.timestamp,
    );

    const clusters: CrossingCandidate[][] = [];
    const assigned = new Set<number>();

    for (let i = 0; i < sorted.length; i++) {
      if (assigned.has(i)) continue;

      const cluster = [sorted[i]];
      assigned.add(i);

      // Find all candidates that belong to this cluster
      for (let j = i + 1; j < sorted.length; j++) {
        if (assigned.has(j)) continue;

        // Check if this candidate is close enough to any point in the cluster
        const candidate = sorted[j];
        const timeDiff = Math.abs(candidate.pointA.timestamp - sorted[i].pointA.timestamp);

        // Early exit: if too far in time, no more candidates can match
        if (timeDiff > CLUSTER_TIME_SECONDS * 2) break;

        const shouldMerge = cluster.some((existing) => {
          const dist = quickDistanceMeters(
            existing.pointA.latitude, existing.pointA.longitude,
            candidate.pointA.latitude, candidate.pointA.longitude,
          );
          const tDiff = Math.abs(existing.pointA.timestamp - candidate.pointA.timestamp);
          return dist <= CLUSTER_DISTANCE_METERS && tDiff <= CLUSTER_TIME_SECONDS;
        });

        if (shouldMerge) {
          cluster.push(candidate);
          assigned.add(j);
        }
      }

      clusters.push(cluster);
    }

    return clusters;
  }

  /**
   * Score a cluster of candidates and produce a single CrossingEvent.
   */
  private scoreCluster(
    cluster: CrossingCandidate[],
    firstMetDate: string,
    earliestPointTimestamp: number,
  ): CrossingEvent {
    // Centroid of the cluster
    const avgLat = cluster.reduce((sum, c) => sum + c.pointA.latitude, 0) / cluster.length;
    const avgLng = cluster.reduce((sum, c) => sum + c.pointA.longitude, 0) / cluster.length;

    // Closest approach distance
    const minDistance = Math.min(...cluster.map((c) => c.distanceMeters));

    // Average distance
    const avgDistance = cluster.reduce((sum, c) => sum + c.distanceMeters, 0) / cluster.length;

    // Earliest timestamp in the cluster (for the crossing date)
    const earliestCandidate = cluster.reduce(
      (min, c) => (c.pointA.timestamp < min.pointA.timestamp ? c : min),
      cluster[0],
    );
    const crossingTimestamp = earliestCandidate.pointA.timestamp;
    const crossingDate = new Date(crossingTimestamp * 1000).toISOString().split('T')[0];

    // Collect unique photo IDs
    const personAPhotoIds = [...new Set(cluster.map((c) => c.pointA.photoId).filter(Boolean))] as string[];
    const personBPhotoIds = [...new Set(cluster.map((c) => c.pointB.photoId).filter(Boolean))] as string[];

    // --- Scoring ---
    const firstMetTimestamp = new Date(firstMetDate).getTime() / 1000;

    // Date score: How far before the first meeting? (earlier = more dramatic)
    // Normalized: 0 = day before meeting, 1 = years before
    const daysBefore = (firstMetTimestamp - crossingTimestamp) / (24 * 60 * 60);
    const totalSpan = (firstMetTimestamp - earliestPointTimestamp) / (24 * 60 * 60);
    const dateScore = totalSpan > 0 ? Math.min(1, daysBefore / Math.max(totalSpan, 1)) : 0.5;

    // Spatial score: How close were they? (closer = higher)
    // 0m = 1.0, 200m = 0.0
    const spatialScore = Math.max(0, 1 - (minDistance / PROXIMITY_THRESHOLD_METERS));

    // Frequency score: How many overlaps? (more = higher, diminishing returns)
    // 1 overlap = 0.2, 5+ overlaps = 1.0
    const frequencyScore = Math.min(1, cluster.length / 5);

    // Weighted composite score (0-100)
    const rawScore =
      WEIGHT_DATE * dateScore +
      WEIGHT_SPATIAL * spatialScore +
      WEIGHT_FREQUENCY * frequencyScore;
    const score = Math.round(rawScore * 100);

    return {
      roomId: '', // Set by the caller
      latitude: avgLat,
      longitude: avgLng,
      crossingDate,
      distanceMeters: Math.round(avgDistance),
      score,
      overlapCount: cluster.length,
      source: cluster[0].pointA.source,
      personAPhotoIds,
      personBPhotoIds,
    };
  }
}
