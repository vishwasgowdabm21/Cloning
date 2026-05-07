// ============================================================
// Haversine Distance Calculation
// ============================================================
// Returns the great-circle distance between two GPS coordinates
// in meters. Accurate to within 0.3% for distances up to 1000km.

const EARTH_RADIUS_METERS = 6_371_000;

/**
 * Computes the Haversine distance between two lat/lng points.
 * @returns Distance in meters
 */
export function haversineDistance(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number,
): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;

  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);

  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) *
    Math.sin(dLng / 2) * Math.sin(dLng / 2);

  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));

  return EARTH_RADIUS_METERS * c;
}

/**
 * Quick approximate distance check using Euclidean projection.
 * Much faster than haversine, suitable for pre-filtering candidates
 * within small distances (< 10km) at non-polar latitudes.
 * @returns Approximate distance in meters
 */
export function quickDistanceMeters(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number,
): number {
  const avgLat = (lat1 + lat2) / 2;
  const cosLat = Math.cos((avgLat * Math.PI) / 180);

  const dLat = (lat2 - lat1) * 111_320; // 1 degree latitude ≈ 111.32 km
  const dLng = (lng2 - lng1) * 111_320 * cosLat;

  return Math.sqrt(dLat * dLat + dLng * dLng);
}
