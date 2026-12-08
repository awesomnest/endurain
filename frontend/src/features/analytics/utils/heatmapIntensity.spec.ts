import { describe, expect, it } from 'vitest'

import {
  buildIntensityBuckets,
  classifyIntensityTier,
  DARK_HEATMAP_PALETTE,
  DEFAULT_HEATMAP_CELL_DEG,
  getHeatmapPalette,
  HEATMAP_TIERS,
  LIGHT_HEATMAP_PALETTE,
  type IntensityTrackInput,
} from '@/features/analytics/utils/heatmapIntensity'
import type { LatLngTuple } from '@/features/analytics/utils/polyline'

describe('heatmapIntensity', () => {
  it('classifies distinct-activity counts into the 4 intensity tiers', () => {
    expect(classifyIntensityTier(0)).toBe(1)
    expect(classifyIntensityTier(1)).toBe(1)
    expect(classifyIntensityTier(2)).toBe(2)
    expect(classifyIntensityTier(4)).toBe(2)
    expect(classifyIntensityTier(5)).toBe(3)
    expect(classifyIntensityTier(9)).toBe(3)
    expect(classifyIntensityTier(10)).toBe(4)
    expect(classifyIntensityTier(42)).toBe(4)
  })

  it('returns distinct palettes for dark and light basemaps covering all 4 tiers', () => {
    const dark = getHeatmapPalette('dark')
    const light = getHeatmapPalette('light')

    expect(dark).toBe(DARK_HEATMAP_PALETTE)
    expect(light).toBe(LIGHT_HEATMAP_PALETTE)
    for (const tier of HEATMAP_TIERS) {
      expect(dark[tier].tier).toBe(tier)
      expect(light[tier].tier).toBe(tier)
      expect(dark[tier].weight).toBeGreaterThan(0)
      expect(light[tier].weight).toBeGreaterThan(0)
    }
    // High-frequency tiers carry a glow halo
    expect(dark[3].halo).not.toBeNull()
    expect(dark[4].halo).not.toBeNull()
    expect(light[3].halo).not.toBeNull()
    expect(light[4].halo).not.toBeNull()
  })

  it('handles empty tracks and single-point tracks safely', () => {
    const empty = buildIntensityBuckets([])
    expect(empty.maxCellCount).toBe(0)
    expect(empty.segmentCount).toBe(0)
    expect(empty.buckets).toEqual({ 1: [], 2: [], 3: [], 4: [] })

    const single = buildIntensityBuckets([{ activityId: 'a1', points: [[46.05, 14.5]] }])
    expect(single.maxCellCount).toBe(0)
    expect(single.segmentCount).toBe(0)
  })

  it('deduplicates repeated passes within the same activityId', () => {
    // Same activity goes back and forth across the exact same cells 5 times
    const loopPoints: LatLngTuple[] = [
      [46.05, 14.5],
      [46.0502, 14.5],
      [46.05, 14.5],
      [46.0502, 14.5],
      [46.05, 14.5],
      [46.0502, 14.5],
    ]
    const result = buildIntensityBuckets([{ activityId: 'same-act', points: loopPoints }])

    expect(result.maxCellCount).toBe(1)
    expect(result.buckets[1].length).toBe(1)
    expect(result.buckets[1][0]).toHaveLength(6)
    expect(result.buckets[2]).toHaveLength(0)
    expect(result.buckets[3]).toHaveLength(0)
    expect(result.buckets[4]).toHaveLength(0)
  })

  it('promotes overlapping routes across distinct activities through tiers 1 -> 2 -> 3 -> 4 and merges contiguous segments', () => {
    const sharedSegment: LatLngTuple[] = [
      [46.05, 14.5],
      [46.0503, 14.5],
      [46.0506, 14.5],
    ]
    const spurSegment: LatLngTuple[] = [
      [46.0506, 14.5],
      [46.055, 14.51],
      [46.056, 14.51],
    ]

    // 10 distinct activities share `sharedSegment`, only 1 takes `spurSegment`
    const tracks: IntensityTrackInput[] = Array.from({ length: 10 }, (_, idx) => ({
      activityId: `act-${idx + 1}`,
      points: idx === 0 ? [...sharedSegment, ...spurSegment.slice(1)] : sharedSegment,
    }))

    const result = buildIntensityBuckets(tracks, DEFAULT_HEATMAP_CELL_DEG)

    expect(result.maxCellCount).toBe(10)
    // All 10 shared tracks have their 2 contiguous segments merged into 1 tier-4 polyline each
    expect(result.buckets[4]).toHaveLength(10)
    expect(result.buckets[4][0]).toHaveLength(3)
    // The unique spur on act-1 has its 2 contiguous segments merged into 1 tier-1 polyline
    expect(result.buckets[1]).toHaveLength(1)
    expect(result.buckets[1][0]).toHaveLength(3)
    expect(result.buckets[2]).toHaveLength(0)
    expect(result.buckets[3]).toHaveLength(0)
  })

  it('assigns tier 2 for 3 activities and tier 3 for 6 activities on the same corridor', () => {
    const corridorA: LatLngTuple[] = [
      [46.0, 14.0],
      [46.0002, 14.0],
    ]
    const corridorB: LatLngTuple[] = [
      [46.1, 14.1],
      [46.1002, 14.1],
    ]
    const tracks: IntensityTrackInput[] = [
      ...Array.from({ length: 3 }, (_, i) => ({ activityId: `a-${i}`, points: corridorA })),
      ...Array.from({ length: 6 }, (_, i) => ({ activityId: `b-${i}`, points: corridorB })),
    ]

    const result = buildIntensityBuckets(tracks)

    expect(result.maxCellCount).toBe(6)
    expect(result.buckets[2]).toHaveLength(3)
    expect(result.buckets[3]).toHaveLength(6)
    expect(result.buckets[1]).toHaveLength(0)
    expect(result.buckets[4]).toHaveLength(0)
  })
})
