// ============================================================
// Geocoding Service — Reverse Geocode via Mapbox
// ============================================================

import { config } from '../config/env';
import { getSupabase } from '../config/supabase';
import { CrossingEvent } from '../types';

export class GeocodingService {
  private supabase = getSupabase();

  /**
   * Reverse geocode a single coordinate.
   * Checks cache first, then calls Mapbox API.
   */
  async reverseGeocode(lat: number, lng: number): Promise<string> {
    // Round to 4 decimal places for cache key (~11m precision)
    const gridKey = `${lat.toFixed(4)}_${lng.toFixed(4)}`;

    // Check cache first
    const { data: cached } = await this.supabase
      .from('geocode_cache')
      .select('place_name')
      .eq('grid_key', gridKey)
      .single();

    if (cached?.place_name) {
      return cached.place_name;
    }

    // Call Mapbox if token is available
    if (!config.hasMapbox) {
      return `${lat.toFixed(4)}, ${lng.toFixed(4)}`;
    }

    try {
      const url = `https://api.mapbox.com/geocoding/v5/mapbox.places/${lng},${lat}.json?access_token=${config.mapbox.accessToken}&types=poi,address,neighborhood,locality,place&limit=1&language=en`;
      const response = await fetch(url);

      if (!response.ok) {
        console.warn(`[Geocoding] Mapbox returned ${response.status}`);
        return `${lat.toFixed(4)}, ${lng.toFixed(4)}`;
      }

      const data = await response.json() as {
        features: Array<{
          text: string;
          place_name: string;
          place_type: string[];
          context?: Array<{ text: string; id: string }>;
        }>;
      };

      let placeName: string;
      if (data.features && data.features.length > 0) {
        const feature = data.features[0];
        // Build a readable place name
        // For POI: "Restaurant Name, Neighborhood"
        // For address: "Street, Neighborhood"
        const parts: string[] = [feature.text];
        if (feature.context) {
          const neighborhood = feature.context.find((c) => c.id.startsWith('neighborhood'));
          const locality = feature.context.find((c) => c.id.startsWith('locality'));
          const place = feature.context.find((c) => c.id.startsWith('place'));
          if (neighborhood) parts.push(neighborhood.text);
          else if (locality) parts.push(locality.text);
          else if (place) parts.push(place.text);
        }
        placeName = parts.join(', ');
      } else {
        placeName = `${lat.toFixed(4)}, ${lng.toFixed(4)}`;
      }

      // Cache the result
      await this.supabase
        .from('geocode_cache')
        .upsert({ grid_key: gridKey, place_name: placeName })
        .select();

      return placeName;
    } catch (error) {
      console.warn('[Geocoding] Error:', error);
      return `${lat.toFixed(4)}, ${lng.toFixed(4)}`;
    }
  }

  /**
   * Batch reverse geocode all crossing events.
   * Adds place names to each crossing.
   */
  async enrichCrossings(
    crossings: CrossingEvent[],
    onProgress?: (pct: number) => void,
  ): Promise<CrossingEvent[]> {
    const total = crossings.length;

    for (let i = 0; i < crossings.length; i++) {
      const crossing = crossings[i];
      crossing.placeName = await this.reverseGeocode(crossing.latitude, crossing.longitude);

      if (onProgress) {
        onProgress(Math.round(((i + 1) / total) * 100));
      }

      // Rate limit: max 10 requests per second for Mapbox
      if (i < crossings.length - 1) {
        await new Promise((r) => setTimeout(r, 100));
      }
    }

    return crossings;
  }
}
