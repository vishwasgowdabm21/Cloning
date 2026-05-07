// ============================================================
// Takeout Parser Service — Google Takeout ZIP → LocationPoints
// ============================================================
// Parses Google Takeout export ZIPs. Google Takeout stores photo
// metadata in JSON sidecar files alongside the actual photos.
// We ONLY read the JSON sidecars — we never extract photo files.
//
// Sidecar format:
// {
//   "title": "IMG_20200215_193042.jpg",
//   "photoTakenTime": { "timestamp": "1581786642", "formatted": "..." },
//   "geoData": { "latitude": 12.93, "longitude": 77.62, "altitude": 920 },
//   "geoDataExif": { "latitude": 12.93, "longitude": 77.62, "altitude": 920 }
// }

import { Readable } from 'stream';
import yauzl from 'yauzl';
import { LocationPoint, TakeoutParseResult } from '../types';

interface TakeoutJsonSidecar {
  title?: string;
  photoTakenTime?: {
    timestamp?: string;
    formatted?: string;
  };
  geoData?: {
    latitude?: number;
    longitude?: number;
    altitude?: number;
  };
  geoDataExif?: {
    latitude?: number;
    longitude?: number;
    altitude?: number;
  };
}

export class TakeoutParserService {
  /**
   * Parse a Google Takeout ZIP buffer and extract location points.
   * Only reads .json sidecar files — photo binaries are ignored.
   *
   * @param buffer - The ZIP file buffer
   * @param onProgress - Progress callback (0-100)
   * @returns Parsed location points and stats
   */
  async parseZipBuffer(
    buffer: Buffer,
    onProgress?: (pct: number, msg: string) => void,
  ): Promise<TakeoutParseResult> {
    const points: LocationPoint[] = [];
    let totalPhotos = 0;
    let photosWithGps = 0;
    let earliest = Infinity;
    let latest = -Infinity;

    return new Promise((resolve, reject) => {
      yauzl.fromBuffer(buffer, { lazyEntries: true }, (err, zipfile) => {
        if (err || !zipfile) {
          return reject(new Error(`Failed to open ZIP: ${err?.message || 'unknown error'}`));
        }

        const totalEntries = zipfile.entryCount;
        let processedEntries = 0;
        const jsonEntries: string[] = [];

        // Collect all JSON sidecar filenames first
        zipfile.readEntry();

        zipfile.on('entry', (entry) => {
          processedEntries++;
          const fileName = entry.fileName;

          // Google Takeout JSON sidecars are named like:
          //   "Takeout/Google Photos/Album/photo.jpg.json"
          //   or "Takeout/Google Photos/Photos from YYYY/photo.jpg.json"
          const isJsonSidecar =
            fileName.endsWith('.json') &&
            !fileName.endsWith('metadata.json') &&
            !fileName.endsWith('print-subscriptions.json') &&
            !fileName.endsWith('shared_album_comments.json') &&
            !fileName.includes('user-generated-memory-titles.json') &&
            fileName.includes('Google Photos');

          if (isJsonSidecar) {
            // Read the JSON content
            zipfile.openReadStream(entry, (streamErr, readStream) => {
              if (streamErr || !readStream) {
                zipfile.readEntry();
                return;
              }

              const chunks: Buffer[] = [];
              readStream.on('data', (chunk: Buffer) => chunks.push(chunk));
              readStream.on('end', () => {
                try {
                  const content = Buffer.concat(chunks).toString('utf-8');
                  const sidecar = JSON.parse(content) as TakeoutJsonSidecar;
                  const point = this.parseSidecar(sidecar, fileName);

                  totalPhotos++;
                  if (point) {
                    points.push(point);
                    photosWithGps++;

                    if (point.timestamp < earliest) earliest = point.timestamp;
                    if (point.timestamp > latest) latest = point.timestamp;
                  }
                } catch {
                  // Silently skip malformed JSON files
                }

                // Report progress
                if (onProgress && totalEntries > 0) {
                  const pct = Math.round((processedEntries / totalEntries) * 100);
                  if (pct % 10 === 0) {
                    onProgress(pct, `Parsing: ${processedEntries}/${totalEntries} entries, ${photosWithGps} GPS points found`);
                  }
                }

                zipfile.readEntry();
              });
              readStream.on('error', () => {
                zipfile.readEntry();
              });
            });
          } else {
            // Skip non-JSON entries (actual photo files)
            zipfile.readEntry();
          }
        });

        zipfile.on('end', () => {
          onProgress?.(100, `Done: ${photosWithGps} GPS points from ${totalPhotos} photos`);

          resolve({
            points,
            totalPhotos,
            photosWithGps,
            dateRange: {
              earliest: earliest === Infinity ? '' : new Date(earliest * 1000).toISOString().split('T')[0],
              latest: latest === -Infinity ? '' : new Date(latest * 1000).toISOString().split('T')[0],
            },
          });
        });

        zipfile.on('error', (zipErr) => {
          reject(new Error(`ZIP processing error: ${zipErr.message}`));
        });
      });
    });
  }

  /**
   * Parse a single Google Takeout JSON sidecar into a LocationPoint.
   * Returns null if no valid GPS data is found.
   */
  private parseSidecar(sidecar: TakeoutJsonSidecar, fileName: string): LocationPoint | null {
    // Prefer geoData over geoDataExif (geoData is Google-corrected)
    const geo = sidecar.geoData || sidecar.geoDataExif;
    if (!geo) return null;

    const lat = geo.latitude;
    const lng = geo.longitude;

    // Filter out null-island (0,0) and invalid coordinates
    if (lat == null || lng == null) return null;
    if (lat === 0 && lng === 0) return null;
    if (Math.abs(lat) > 90 || Math.abs(lng) > 180) return null;

    // Parse timestamp
    const timestamp = sidecar.photoTakenTime?.timestamp;
    if (!timestamp) return null;

    const epochSecs = parseInt(timestamp, 10);
    if (isNaN(epochSecs) || epochSecs <= 0) return null;

    const dateStr = new Date(epochSecs * 1000).toISOString().split('T')[0];

    return {
      latitude: lat,
      longitude: lng,
      timestamp: epochSecs,
      date: dateStr,
      source: 'photos',
      photoId: sidecar.title || fileName.replace('.json', ''),
    };
  }

  /**
   * Parse individual JSON sidecar files (for non-ZIP uploads).
   */
  parseSidecarContent(jsonContent: string, fileName: string): LocationPoint | null {
    try {
      const sidecar = JSON.parse(jsonContent) as TakeoutJsonSidecar;
      return this.parseSidecar(sidecar, fileName);
    } catch {
      return null;
    }
  }
}
