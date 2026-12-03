import { describe, expect, it } from 'vitest'

import {
  computeTracksBounds,
  decodePolyline,
  encodePolyline,
  type LatLngTuple,
} from '@/features/analytics/utils/polyline'

describe('polyline utilities', () => {
  it('decodes the canonical Google Encoded Polyline example', () => {
    const encoded = '_p~iF~ps|U_ulLnnqC_mqNvxq`@'
    const decoded = decodePolyline(encoded)

    expect(decoded).toHaveLength(3)
    expect(decoded[0]?.[0]).toBeCloseTo(38.5, 5)
    expect(decoded[0]?.[1]).toBeCloseTo(-120.2, 5)
    expect(decoded[1]?.[0]).toBeCloseTo(40.7, 5)
    expect(decoded[1]?.[1]).toBeCloseTo(-120.95, 5)
    expect(decoded[2]?.[0]).toBeCloseTo(43.252, 5)
    expect(decoded[2]?.[1]).toBeCloseTo(-126.453, 5)
  })

  it('round-trips arbitrary coordinates across hemispheres', () => {
    const original: LatLngTuple[] = [
      [46.05695, 14.50575],
      [46.05812, 14.51021],
      [-33.86882, 151.20929],
      [0, 0],
    ]

    const encoded = encodePolyline(original)
    const decoded = decodePolyline(encoded)

    expect(decoded).toHaveLength(original.length)
    for (let i = 0; i < original.length; i += 1) {
      expect(decoded[i]?.[0]).toBeCloseTo(original[i]![0], 5)
      expect(decoded[i]?.[1]).toBeCloseTo(original[i]![1], 5)
    }
  })

  it('returns an empty array for empty or truncated inputs', () => {
    expect(decodePolyline('')).toEqual([])
    expect(encodePolyline([])).toEqual('')
  })

  it('computes bounding boxes across multiple tracks', () => {
    const bounds = computeTracksBounds([
      [
        [46.0, 14.0],
        [46.5, 14.8],
      ],
      [
        [45.8, 13.5],
        [46.2, 15.2],
      ],
    ])

    expect(bounds).toEqual([
      [45.8, 13.5],
      [46.5, 15.2],
    ])
  })

  it('returns null bounds when tracks contain no points', () => {
    expect(computeTracksBounds([])).toBeNull()
    expect(computeTracksBounds([[], []])).toBeNull()
  })
})
