// ============================================================
// EXIF Extractor Service — Direct Photo Upload → LocationPoints
// ============================================================
// Extracts GPS data from photo EXIF metadata using the exifr
// library. This is the fallback path for users who upload
// photos directly instead of a Google Takeout ZIP.

import exifr from 'exifr';
import { LocationPoint } from '../types';

// Only parse the GPS and date fields we need — much faster than full EXIF
const PARSE_OPTIONS = {
  // Specific tags we need
  pick: ['GPSLatitude', 'GPSLongitude', 'GPSLatitudeRef', 'GPSLongitudeRef', 'DateTimeOriginal', 'CreateDate', 'ModifyDate'],
  // Enable GPS parsing (returns decimal degrees directly)
  gps: true,
  // Skip thumbnail and other heavy data
  tiff: false,
  xmp: false,
  icc: false,
  iptc: false,
  jfif: false,
  ihdr: false,
};

export class ExifExtractorService {
  /**
   * Extract GPS location from a single photo buffer.
   * Returns null if no GPS data is found.
   */
  async extractFromBuffer(buffer: Buffer, fileName: string): Promise<LocationPoint | null> {
    try {
      const exif = await exifr.parse(buffer, PARSE_OPTIONS);
      if (!exif) return null;

      // exifr with gps:true returns latitude/longitude as decimal numbers
      const lat = exif.latitude;
      const lng = exif.longitude;

      if (lat == null || lng == null) return null;
      if (lat === 0 && lng === 0) return null;
      if (Math.abs(lat) > 90 || Math.abs(lng) > 180) return null;

      // Get timestamp from various EXIF date fields
      const dateObj = exif.DateTimeOriginal || exif.CreateDate || exif.ModifyDate;
      if (!dateObj) return null;

      const date = dateObj instanceof Date ? dateObj : new Date(dateObj);
      if (isNaN(date.getTime())) return null;

      const epochSecs = Math.floor(date.getTime() / 1000);
      const dateStr = date.toISOString().split('T')[0];

      return {
        latitude: lat,
        longitude: lng,
        timestamp: epochSecs,
        date: dateStr,
        source: 'photos',
        photoId: fileName,
      };
    } catch {
      // Silently skip files that can't be parsed
      return null;
    }
  }

  /**
   * Extract GPS locations from multiple photo buffers.
   * Processes in parallel with a concurrency limit.
   */
  async extractFromMultiple(
    files: Array<{ buffer: Buffer; fileName: string }>,
    onProgress?: (pct: number, msg: string) => void,
  ): Promise<LocationPoint[]> {
    const points: LocationPoint[] = [];
    const total = files.length;
    let processed = 0;

    // Process in batches of 10 for memory efficiency
    const BATCH_SIZE = 10;
    for (let i = 0; i < files.length; i += BATCH_SIZE) {
      const batch = files.slice(i, i + BATCH_SIZE);
      const results = await Promise.all(
        batch.map((f) => this.extractFromBuffer(f.buffer, f.fileName)),
      );

      for (const point of results) {
        if (point) points.push(point);
      }

      processed += batch.length;
      if (onProgress) {
        const pct = Math.round((processed / total) * 100);
        onProgress(pct, `Extracted ${points.length} GPS points from ${processed}/${total} photos`);
      }
    }

    return points;
  }
}
