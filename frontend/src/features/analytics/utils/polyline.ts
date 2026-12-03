/**
 * Google Encoded Polyline Algorithm utilities for decoding GPS tracks on
 * the Route Heatmap and Private Segments views without an external dependency.
 */

/** A `[latitude, longitude]` coordinate pair matching Leaflet's tuple order. */
export type LatLngTuple = [number, number]

/**
 * Decodes a Google-encoded polyline string into `[lat, lng]` coordinate tuples.
 *
 * @param encoded - The encoded polyline string.
 * @param precision - Decimal precision exponent (defaults to 5 for standard Google/Strava polylines).
 * @returns An array of `[lat, lng]` tuples.
 */
export function decodePolyline(encoded: string, precision = 5): LatLngTuple[] {
  if (!encoded) {
    return []
  }

  const factor = 10 ** precision
  const points: LatLngTuple[] = []
  let index = 0
  let lat = 0
  let lng = 0

  while (index < encoded.length) {
    let result = 0
    let shift = 0
    let byte = 0

    do {
      if (index >= encoded.length) {
        return points
      }
      byte = encoded.charCodeAt(index++) - 63
      result |= (byte & 0x1f) << shift
      shift += 5
    } while (byte >= 0x20)

    const deltaLat = (result & 1) !== 0 ? ~(result >> 1) : result >> 1
    lat += deltaLat

    result = 0
    shift = 0
    byte = 0

    do {
      if (index >= encoded.length) {
        return points
      }
      byte = encoded.charCodeAt(index++) - 63
      result |= (byte & 0x1f) << shift
      shift += 5
    } while (byte >= 0x20)

    const deltaLng = (result & 1) !== 0 ? ~(result >> 1) : result >> 1
    lng += deltaLng

    points.push([lat / factor, lng / factor])
  }

  return points
}

/**
 * Encodes a single signed integer coordinate delta per the Google Polyline spec.
 */
function encodeSignedNumber(value: number): string {
  let shifted = value < 0 ? ~(value << 1) : value << 1
  let output = ''

  while (shifted >= 0x20) {
    output += String.fromCharCode((0x20 | (shifted & 0x1f)) + 63)
    shifted >>= 5
  }
  output += String.fromCharCode(shifted + 63)
  return output
}

/**
 * Encodes `[lat, lng]` coordinate tuples into a Google-encoded polyline string.
 *
 * @param points - Ordered `[lat, lng]` coordinates.
 * @param precision - Decimal precision exponent (defaults to 5).
 * @returns The encoded polyline string.
 */
export function encodePolyline(points: readonly LatLngTuple[], precision = 5): string {
  if (points.length === 0) {
    return ''
  }

  const factor = 10 ** precision
  let output = ''
  let prevLat = 0
  let prevLng = 0

  for (const [lat, lng] of points) {
    const scaledLat = Math.round(lat * factor)
    const scaledLng = Math.round(lng * factor)
    output += encodeSignedNumber(scaledLat - prevLat)
    output += encodeSignedNumber(scaledLng - prevLng)
    prevLat = scaledLat
    prevLng = scaledLng
  }

  return output
}

/**
 * Computes the bounding box covering one or more decoded tracks.
 *
 * @param tracks - Collection of decoded `[lat, lng]` point arrays.
 * @returns `[[south, west], [north, east]]`, or `null` when no coordinates exist.
 */
export function computeTracksBounds(
  tracks: readonly (readonly LatLngTuple[])[],
): [LatLngTuple, LatLngTuple] | null {
  let south = Number.POSITIVE_INFINITY
  let north = Number.NEGATIVE_INFINITY
  let west = Number.POSITIVE_INFINITY
  let east = Number.NEGATIVE_INFINITY
  let count = 0

  for (const track of tracks) {
    for (const [lat, lng] of track) {
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
        continue
      }
      if (lat < south) south = lat
      if (lat > north) north = lat
      if (lng < west) west = lng
      if (lng > east) east = lng
      count += 1
    }
  }

  if (count === 0) {
    return null
  }

  return [
    [south, west],
    [north, east],
  ]
}
