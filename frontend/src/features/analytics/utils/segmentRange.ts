import type { LatLngTuple } from '@/features/analytics/utils/polyline'
import type { ZoneMetric } from '@/features/analytics/types'

import { formatDistanceKm } from '@/features/analytics/utils/formatters'
import { formatNumber } from '@/utils/formatNumber'

/** WGS-84 mean Earth radius in metres (matches backend `haversine_m`). */
const EARTH_RADIUS_M = 6_371_000

/** A valid GPS waypoint preserving its 0-based index in the raw activity map stream. */
export interface IndexedGpsPoint {
  /** Exact 0-based index in the activity's `map` stream `waypoints` array. */
  index: number
  lat: number
  lng: number
}

/** Minimal stream shape needed to extract indexed GPS waypoints. */
export interface MapStreamLike {
  streamType?: string
  waypoints: readonly { lat?: number | null; lon?: number | null }[]
}

/** Computed sub-route selection produced by the interactive segment sliders. */
export interface SubrouteSelection {
  startPos: number
  endPos: number
  /** Exact 0-based start waypoint index in the activity's map stream. */
  startIndex: number
  /** Exact 0-based end waypoint index in the activity's map stream. */
  endIndex: number
  /** Ordered `[lat, lng]` coordinates of the highlighted sub-route. */
  coords: LatLngTuple[]
  /** Great-circle distance along the selected sub-route in metres. */
  distanceM: number
  /** Share of total route distance (0–100). */
  sharePercent: number
}

/** Single formatted zone bar entry for the inline Activity Analytics card. */
export interface ActivityZoneBar {
  zone: number
  label: string
  seconds: number
  percentage: number
}

const HR_ZONE_LABELS = ['Recovery', 'Endurance', 'Tempo', 'Threshold', 'VO2 Max'] as const
const POWER_ZONE_LABELS = [
  'Active Recovery',
  'Endurance',
  'Tempo',
  'Lactate Threshold',
  'VO2 Max',
  'Anaerobic Capacity',
  'Neuromuscular',
] as const
const PACE_ZONE_LABELS = ['Easy', 'Aerobic', 'Tempo', 'Threshold', 'Interval'] as const

/**
 * Great-circle haversine distance in metres between two WGS-84 coordinates.
 */
export function haversineDistanceM(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180
  const dLat = toRad(lat2 - lat1)
  const dLon = toRad(lon2 - lon1)
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0, 1 - a)))
  return EARTH_RADIUS_M * c
}

/**
 * Extracts finite GPS coordinates from the activity's `map` stream (or first stream
 * carrying `lat`/`lon` waypoints) while preserving each point's exact 0-based
 * stream index for `POST /api/v1/analytics/segments`.
 */
export function extractIndexedMapPoints(streams: readonly MapStreamLike[]): IndexedGpsPoint[] {
  const ordered = [
    ...streams.filter((stream) => stream.streamType === 'map'),
    ...streams.filter((stream) => stream.streamType !== 'map'),
  ]

  for (const stream of ordered) {
    const points: IndexedGpsPoint[] = []
    for (let i = 0; i < stream.waypoints.length; i += 1) {
      const wp = stream.waypoints[i]
      if (!wp) continue
      const lat = wp.lat
      const lon = wp.lon
      if (
        typeof lat === 'number' &&
        typeof lon === 'number' &&
        Number.isFinite(lat) &&
        Number.isFinite(lon)
      ) {
        points.push({ index: i, lat, lng: lon })
      }
    }
    if (points.length >= 2) {
      return points
    }
  }
  return []
}

/**
 * Clamps slider positions so `0 <= startPos < endPos <= pointCount - 1` whenever
 * at least two points exist.
 */
export function clampSegmentRange(
  startPos: number,
  endPos: number,
  pointCount: number,
): { startPos: number; endPos: number } {
  if (pointCount < 2) {
    return { startPos: 0, endPos: 0 }
  }
  const maxIdx = pointCount - 1
  const clampedStart = Math.max(0, Math.min(maxIdx - 1, Math.round(startPos)))
  const clampedEnd = Math.max(clampedStart + 1, Math.min(maxIdx, Math.round(endPos)))
  return { startPos: clampedStart, endPos: clampedEnd }
}

/**
 * Picks a sensible initial sub-route window (roughly 15%–85% of the track, or full
 * track for very short tracks) when opening the segment creator dialog.
 */
export function defaultSegmentRange(pointCount: number): { startPos: number; endPos: number } {
  if (pointCount < 2) {
    return { startPos: 0, endPos: 0 }
  }
  if (pointCount <= 10) {
    return { startPos: 0, endPos: pointCount - 1 }
  }
  const startPos = Math.floor((pointCount - 1) * 0.15)
  const endPos = Math.max(startPos + 1, Math.floor((pointCount - 1) * 0.85))
  return clampSegmentRange(startPos, endPos, pointCount)
}

/**
 * Computes cumulative haversine distance (in metres) across `points[startPos..endPos]`.
 */
export function computeSubrouteDistanceM(
  points: readonly IndexedGpsPoint[],
  startPos: number,
  endPos: number,
): number {
  if (points.length < 2) {
    return 0
  }
  const { startPos: s, endPos: e } = clampSegmentRange(startPos, endPos, points.length)
  let total = 0
  for (let i = s; i < e; i += 1) {
    const cur = points[i]
    const next = points[i + 1]
    if (cur && next) {
      total += haversineDistanceM(cur.lat, cur.lng, next.lat, next.lng)
    }
  }
  return total
}

/**
 * Builds the highlighted sub-route geometry, exact backend stream indices, and
 * live segment distance for the current slider range.
 */
export function buildSubrouteSelection(
  points: readonly IndexedGpsPoint[],
  startPos: number,
  endPos: number,
  totalDistanceM?: number,
): SubrouteSelection | null {
  if (points.length < 2) {
    return null
  }
  const clamped = clampSegmentRange(startPos, endPos, points.length)
  const startPoint = points[clamped.startPos]
  const endPoint = points[clamped.endPos]
  if (!startPoint || !endPoint) {
    return null
  }

  const coords: LatLngTuple[] = []
  let distanceM = 0
  for (let i = clamped.startPos; i <= clamped.endPos; i += 1) {
    const pt = points[i]
    if (!pt) continue
    coords.push([pt.lat, pt.lng])
    if (i > clamped.startPos) {
      const prev = points[i - 1]
      if (prev) {
        distanceM += haversineDistanceM(prev.lat, prev.lng, pt.lat, pt.lng)
      }
    }
  }

  const resolvedTotal =
    totalDistanceM !== undefined && totalDistanceM > 0
      ? totalDistanceM
      : computeSubrouteDistanceM(points, 0, points.length - 1)
  const sharePercent =
    resolvedTotal > 0 ? Math.min(100, Math.max(0, (distanceM / resolvedTotal) * 100)) : 0

  return {
    startPos: clamped.startPos,
    endPos: clamped.endPos,
    startIndex: startPoint.index,
    endIndex: endPoint.index,
    coords,
    distanceM,
    sharePercent,
  }
}

/**
 * Formats a segment distance in metres (e.g. `450 m` under 1 km, `2.35 km` at or above 1 km).
 */
export function formatSegmentDistance(meters: number): string {
  const safe = Math.max(0, meters)
  if (safe < 1000) {
    return `${formatNumber(Math.round(safe))} m`
  }
  return `${formatDistanceKm(safe, 2)} km`
}

/**
 * Converts a raw per-zone seconds array from `ActivityAnalytics` into labeled
 * horizontal bar entries with computed percentages.
 */
export function buildActivityZoneBars(
  metric: ZoneMetric,
  zoneSeconds: readonly number[] | null | undefined,
): ActivityZoneBar[] {
  if (!zoneSeconds || zoneSeconds.length === 0) {
    return []
  }
  const clean = zoneSeconds.map((sec) => (Number.isFinite(sec) && sec > 0 ? sec : 0))
  const total = clean.reduce((sum, sec) => sum + sec, 0)
  if (total <= 0) {
    return []
  }

  const labels =
    metric === 'hr' ? HR_ZONE_LABELS : metric === 'power' ? POWER_ZONE_LABELS : PACE_ZONE_LABELS

  return clean.map((seconds, idx) => ({
    zone: idx + 1,
    label: `Z${idx + 1} ${labels[idx] ?? `Zone ${idx + 1}`}`,
    seconds,
    percentage: Number(((seconds / total) * 100).toFixed(1)),
  }))
}
