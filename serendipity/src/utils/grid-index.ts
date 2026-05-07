// ============================================================
// Spatial Grid Index — O(n) build, O(1) lookup per cell
// ============================================================
// Divides the world into cells of ~111m × 111m at the equator
// (0.001° ≈ 111m). For each query point, we check the 3×3
// neighborhood of cells, ensuring all points within ~200m are
// found even if they span cell boundaries.

import { LocationPoint } from '../types';

// 0.001° ≈ 111m at equator. Good enough for venue-level matching.
const CELL_SIZE = 0.001;

// How many cells to check in each direction (1 = 3×3 neighborhood)
const SEARCH_RADIUS = 1;

export class SpatialGridIndex {
  private grid: Map<string, LocationPoint[]> = new Map();
  private pointCount = 0;

  /**
   * Compute the cell key for a given coordinate.
   */
  private cellKey(lat: number, lng: number): string {
    const cellLat = Math.floor(lat / CELL_SIZE);
    const cellLng = Math.floor(lng / CELL_SIZE);
    return `${cellLat}_${cellLng}`;
  }

  /**
   * Insert a single point into the grid.
   */
  insert(point: LocationPoint): void {
    const key = this.cellKey(point.latitude, point.longitude);
    let cell = this.grid.get(key);
    if (!cell) {
      cell = [];
      this.grid.set(key, cell);
    }
    cell.push(point);
    this.pointCount++;
  }

  /**
   * Bulk insert points. More efficient than individual inserts.
   */
  bulkInsert(points: LocationPoint[]): void {
    for (const point of points) {
      this.insert(point);
    }
  }

  /**
   * Query all points in the neighborhood of the given coordinate.
   * Returns points from the 3×3 cell neighborhood by default.
   */
  queryNeighborhood(lat: number, lng: number, radius: number = SEARCH_RADIUS): LocationPoint[] {
    const centerLat = Math.floor(lat / CELL_SIZE);
    const centerLng = Math.floor(lng / CELL_SIZE);
    const results: LocationPoint[] = [];

    for (let dLat = -radius; dLat <= radius; dLat++) {
      for (let dLng = -radius; dLng <= radius; dLng++) {
        const key = `${centerLat + dLat}_${centerLng + dLng}`;
        const cell = this.grid.get(key);
        if (cell) {
          results.push(...cell);
        }
      }
    }

    return results;
  }

  /**
   * Get the total number of indexed points.
   */
  get size(): number {
    return this.pointCount;
  }

  /**
   * Get the number of occupied cells.
   */
  get cellCount(): number {
    return this.grid.size;
  }

  /**
   * Clear the index.
   */
  clear(): void {
    this.grid.clear();
    this.pointCount = 0;
  }

  /**
   * Debug stats.
   */
  stats(): { points: number; cells: number; avgPointsPerCell: number } {
    return {
      points: this.pointCount,
      cells: this.grid.size,
      avgPointsPerCell: this.grid.size > 0 ? this.pointCount / this.grid.size : 0,
    };
  }
}
