import { describe, expect, it } from 'vitest'

import {
  buildActivityZoneBars,
  buildSubrouteSelection,
  clampSegmentRange,
  computeSubrouteDistanceM,
  defaultSegmentRange,
  extractIndexedMapPoints,
  formatSegmentDistance,
  haversineDistanceM,
} from '@/features/analytics/utils/segmentRange'

describe('segmentRange and activity zone bar helpers', () => {
  it('computes accurate haversine distance in metres', () => {
    // 1 degree of latitude is ~111,195 m
    const dist = haversineDistanceM(46.0, 14.5, 46.01, 14.5)
    expect(dist).toBeGreaterThan(1105)
    expect(dist).toBeLessThan(1120)
    expect(haversineDistanceM(46.0, 14.5, 46.0, 14.5)).toBe(0)
  })

  it('extracts indexed map waypoints preserving exact 0-based stream indices', () => {
    const streams = [
      { streamType: 'heart_rate', waypoints: [{ lat: undefined, lon: undefined }] },
      {
        streamType: 'map',
        waypoints: [
          { lat: null, lon: null },
          { lat: 46.0, lon: 14.5 },
          { lat: 46.001, lon: 14.5 },
          { lat: Number.NaN, lon: 14.5 },
          { lat: 46.002, lon: 14.5 },
        ],
      },
    ]

    const points = extractIndexedMapPoints(streams)
    expect(points).toEqual([
      { index: 1, lat: 46.0, lng: 14.5 },
      { index: 2, lat: 46.001, lng: 14.5 },
      { index: 4, lat: 46.002, lng: 14.5 },
    ])
  })

  it('clamps segment ranges and builds subroute selections with exact stream indices', () => {
    expect(clampSegmentRange(-5, 99, 10)).toEqual({ startPos: 0, endPos: 9 })
    expect(clampSegmentRange(7, 5, 10)).toEqual({ startPos: 7, endPos: 8 })
    expect(clampSegmentRange(9, 9, 10)).toEqual({ startPos: 8, endPos: 9 })
    expect(clampSegmentRange(0, 1, 1)).toEqual({ startPos: 0, endPos: 0 })

    expect(defaultSegmentRange(100)).toEqual({ startPos: 14, endPos: 84 })
    expect(defaultSegmentRange(5)).toEqual({ startPos: 0, endPos: 4 })

    const points = [
      { index: 10, lat: 46.0, lng: 14.5 },
      { index: 20, lat: 46.005, lng: 14.5 },
      { index: 30, lat: 46.01, lng: 14.5 },
      { index: 40, lat: 46.015, lng: 14.5 },
    ]
    const total = computeSubrouteDistanceM(points, 0, 3)
    const sel = buildSubrouteSelection(points, 1, 3, total)

    expect(sel).not.toBeNull()
    expect(sel?.startIndex).toBe(20)
    expect(sel?.endIndex).toBe(40)
    expect(sel?.coords).toHaveLength(3)
    expect(sel?.sharePercent).toBeCloseTo(66.67, 1)
    expect(sel?.distanceM).toBeGreaterThan(1100)

    expect(formatSegmentDistance(450)).toBe('450 m')
    expect(formatSegmentDistance(1520)).toBe('1.52 km')
  })

  it('builds labeled HR, Power, and Pace activity zone bars with percentages', () => {
    const hrBars = buildActivityZoneBars('hr', [300, 600, 100, 0, 0])
    expect(hrBars).toHaveLength(5)
    expect(hrBars[0]).toEqual({
      zone: 1,
      label: 'Z1 Recovery',
      seconds: 300,
      percentage: 30,
    })
    expect(hrBars[1]?.percentage).toBe(60)
    expect(hrBars[2]?.percentage).toBe(10)

    const powerBars = buildActivityZoneBars('power', [100, 200, 300, 200, 100, 50, 50])
    expect(powerBars).toHaveLength(7)
    expect(powerBars[3]?.label).toBe('Z4 Lactate Threshold')

    const paceBars = buildActivityZoneBars('pace', [0, 500, 500, 0, 0])
    expect(paceBars).toHaveLength(5)
    expect(paceBars[1]?.label).toBe('Z2 Aerobic')

    expect(buildActivityZoneBars('hr', [0, 0, 0, 0, 0])).toEqual([])
    expect(buildActivityZoneBars('power', null)).toEqual([])
  })
})
