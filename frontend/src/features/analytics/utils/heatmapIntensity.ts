import type { LatLngTuple } from '@/features/analytics/utils/polyline'

/**
 * Spatial grid resolution in decimal degrees (~45 meters at the equator).
 * Segments whose midpoints fall into the same cell increment that cell's
 * activity frequency (deduplicated per `activityId`).
 */
export const DEFAULT_HEATMAP_CELL_DEG = 0.0004

/** Maximum interpolated sub-steps per segment to guard against GPS jumps. */
const MAX_SEGMENT_STEPS = 64

/** Ordered density tiers from least-travelled (1x) to core route (10+x). */
export type IntensityTier = 1 | 2 | 3 | 4

/** Ordered list of tiers for bottom-to-top Canvas rendering. */
export const HEATMAP_TIERS: readonly IntensityTier[] = [1, 2, 3, 4] as const

/** Minimal decoded track shape consumed by the intensity bucketing engine. */
export interface IntensityTrackInput {
  activityId: string
  points: readonly LatLngTuple[]
}

/** Optional soft glow halo drawn beneath a high-frequency tier stroke. */
export interface TierHaloStyle {
  color: string
  weight: number
  opacity: number
}

/** Canvas polyline styling for one intensity tier on a dark or light basemap. */
export interface TierStrokeStyle {
  tier: IntensityTier
  color: string
  weight: number
  opacity: number
  halo: TierHaloStyle | null
}

/** Merged polylines grouped by intensity tier plus summary statistics. */
export interface HeatmapIntensityResult {
  buckets: Record<IntensityTier, LatLngTuple[][]>
  maxCellCount: number
  segmentCount: number
}

/** High-contrast glowing heat palette designed for CARTO Dark Matter tiles. */
export const DARK_HEATMAP_PALETTE: Readonly<Record<IntensityTier, TierStrokeStyle>> = {
  1: {
    tier: 1,
    color: '#38bdf8',
    weight: 2.0,
    opacity: 0.45,
    halo: null,
  },
  2: {
    tier: 2,
    color: '#f59e0b',
    weight: 2.6,
    opacity: 0.72,
    halo: null,
  },
  3: {
    tier: 3,
    color: '#f97316',
    weight: 3.4,
    opacity: 0.88,
    halo: { color: '#f97316', weight: 7.5, opacity: 0.18 },
  },
  4: {
    tier: 4,
    color: '#fef08a',
    weight: 4.0,
    opacity: 0.98,
    halo: { color: '#ef4444', weight: 10.0, opacity: 0.32 },
  },
}

/** Crisp deep-to-crimson heat palette readable on CARTO Positron & OSM light tiles. */
export const LIGHT_HEATMAP_PALETTE: Readonly<Record<IntensityTier, TierStrokeStyle>> = {
  1: {
    tier: 1,
    color: '#3b82f6',
    weight: 2.0,
    opacity: 0.42,
    halo: null,
  },
  2: {
    tier: 2,
    color: '#d97706',
    weight: 2.7,
    opacity: 0.75,
    halo: null,
  },
  3: {
    tier: 3,
    color: '#ea580c',
    weight: 3.5,
    opacity: 0.9,
    halo: { color: '#fb923c', weight: 7.5, opacity: 0.22 },
  },
  4: {
    tier: 4,
    color: '#b91c1c',
    weight: 4.2,
    opacity: 0.98,
    halo: { color: '#f97316', weight: 9.5, opacity: 0.3 },
  },
}

/**
 * Returns the intensity stroke palette matching the active basemap surface.
 *
 * @param surface - Whether the active basemap tiles are dark or light.
 */
export function getHeatmapPalette(
  surface: 'dark' | 'light',
): Readonly<Record<IntensityTier, TierStrokeStyle>> {
  return surface === 'dark' ? DARK_HEATMAP_PALETTE : LIGHT_HEATMAP_PALETTE
}

/**
 * Maps a distinct-activity cell frequency count into one of 4 visual tiers:
 * - `1`: Explored (`1x`)
 * - `2`: Familiar (`2–4x`)
 * - `3`: Frequent (`5–9x`)
 * - `4`: Core Route (`10+x`)
 */
export function classifyIntensityTier(count: number): IntensityTier {
  if (count >= 10) return 4
  if (count >= 5) return 3
  if (count >= 2) return 2
  return 1
}

function cellKey(lat: number, lng: number, cellSizeDeg: number): string {
  return `${Math.floor(lat / cellSizeDeg)}:${Math.floor(lng / cellSizeDeg)}`
}

function segmentMidpointKey(p1: LatLngTuple, p2: LatLngTuple, cellSizeDeg: number): string {
  return cellKey((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2, cellSizeDeg)
}

function sampleSegmentCellKeys(
  p1: LatLngTuple,
  p2: LatLngTuple,
  cellSizeDeg: number,
  target: Set<string>,
): void {
  target.add(segmentMidpointKey(p1, p2, cellSizeDeg))
  const dLat = p2[0] - p1[0]
  const dLng = p2[1] - p1[1]
  const maxSpan = Math.max(Math.abs(dLat), Math.abs(dLng))
  if (maxSpan <= cellSizeDeg) {
    return
  }
  const steps = Math.min(MAX_SEGMENT_STEPS, Math.ceil(maxSpan / cellSizeDeg))
  for (let i = 0; i < steps; i += 1) {
    const t = (i + 0.5) / steps
    target.add(cellKey(p1[0] + dLat * t, p1[1] + dLng * t, cellSizeDeg))
  }
}

/**
 * Buckets decoded GPS tracks into 4 activity-frequency intensity tiers using a
 * spatial grid (~45 m cells), deduplicating repeated passes within the same
 * `activityId` and merging contiguous same-tier segments into polylines for
 * fast Leaflet Canvas rendering.
 *
 * @param tracks - Decoded tracks with their parent `activityId`.
 * @param cellSizeDeg - Spatial grid cell size in decimal degrees (defaults to `0.0004`).
 */
export function buildIntensityBuckets(
  tracks: readonly IntensityTrackInput[],
  cellSizeDeg = DEFAULT_HEATMAP_CELL_DEG,
): HeatmapIntensityResult {
  const buckets: Record<IntensityTier, LatLngTuple[][]> = {
    1: [],
    2: [],
    3: [],
    4: [],
  }

  if (tracks.length === 0) {
    return { buckets, maxCellCount: 0, segmentCount: 0 }
  }

  const safeCellSize = cellSizeDeg > 0 ? cellSizeDeg : DEFAULT_HEATMAP_CELL_DEG

  // Pass 1: collect unique grid cells visited per activityId.
  const cellsByActivity = new Map<string, Set<string>>()
  for (const track of tracks) {
    const pts = track.points
    if (pts.length < 2) continue
    let seen = cellsByActivity.get(track.activityId)
    if (!seen) {
      seen = new Set<string>()
      cellsByActivity.set(track.activityId, seen)
    }
    for (let i = 0; i < pts.length - 1; i += 1) {
      const p1 = pts[i]!
      const p2 = pts[i + 1]!
      sampleSegmentCellKeys(p1, p2, safeCellSize, seen)
    }
  }

  const cellCounts = new Map<string, number>()
  let maxCellCount = 0
  for (const seen of cellsByActivity.values()) {
    for (const key of seen) {
      const next = (cellCounts.get(key) ?? 0) + 1
      cellCounts.set(key, next)
      if (next > maxCellCount) {
        maxCellCount = next
      }
    }
  }

  // Pass 2: assign each segment its tier and merge contiguous same-tier runs.
  let segmentCount = 0
  for (const track of tracks) {
    const pts = track.points
    if (pts.length < 2) continue

    let activeTier: IntensityTier | null = null
    let activeRun: LatLngTuple[] = []

    for (let i = 0; i < pts.length - 1; i += 1) {
      const p1 = pts[i]!
      const p2 = pts[i + 1]!
      const count = cellCounts.get(segmentMidpointKey(p1, p2, safeCellSize)) ?? 1
      const tier = classifyIntensityTier(count)
      segmentCount += 1

      if (activeTier === tier) {
        activeRun.push(p2)
      } else {
        if (activeTier !== null && activeRun.length >= 2) {
          buckets[activeTier].push(activeRun)
        }
        activeTier = tier
        activeRun = [p1, p2]
      }
    }

    if (activeTier !== null && activeRun.length >= 2) {
      buckets[activeTier].push(activeRun)
    }
  }

  return { buckets, maxCellCount, segmentCount }
}
