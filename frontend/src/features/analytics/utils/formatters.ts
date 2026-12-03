import type { FormZone } from '@/features/analytics/types'
import { formatFixed, formatNumber } from '@/utils/formatNumber'

/**
 * Classifies a Training Stress Balance (TSB) score into Elevate's 5 standard form zones.
 *
 * @param tsb - Current Training Stress Balance (`CTL - ATL`).
 * @returns The matching {@link FormZone}.
 */
export function classifyFormZone(tsb: number): FormZone {
  if (tsb < -30) return 'overload'
  if (tsb < -10) return 'optimal'
  if (tsb <= 5) return 'neutral'
  if (tsb <= 25) return 'fresh'
  return 'transition'
}

/**
 * Normalizes a backend form-zone string into a strict {@link FormZone},
 * falling back to classifying the provided TSB value.
 */
export function normalizeFormZone(raw: string | null | undefined, tsb: number): FormZone {
  const normalized = (raw ?? '').trim().toLowerCase()
  switch (normalized) {
    case 'overload':
    case 'high_risk':
      return 'overload'
    case 'optimal':
    case 'productive':
      return 'optimal'
    case 'neutral':
    case 'grey':
    case 'gray':
      return 'neutral'
    case 'fresh':
      return 'fresh'
    case 'transition':
    case 'detraining':
      return 'transition'
    default:
      return classifyFormZone(tsb)
  }
}

/**
 * Formats seconds as a clock string (`H:MM:SS` when >= 1 hour, `M:SS` otherwise).
 */
export function formatDurationClock(totalSeconds: number): string {
  const safe = Math.max(0, Math.round(totalSeconds))
  const hours = Math.floor(safe / 3600)
  const minutes = Math.floor((safe % 3600) / 60)
  const seconds = safe % 60
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
  }
  return `${minutes}:${String(seconds).padStart(2, '0')}`
}

/**
 * Formats seconds as compact hours & minutes (`12h 30m` or `45m`).
 */
export function formatDurationCompact(totalSeconds: number): string {
  const totalMinutes = Math.max(0, Math.round(totalSeconds / 60))
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  if (hours > 0) {
    return `${formatNumber(hours)}h ${minutes}m`
  }
  return `${minutes}m`
}

/**
 * Formats running pace stored in seconds per kilometre as `M:SS`.
 */
export function formatPaceMinSec(secPerKm: number | null): string {
  if (secPerKm === null || !Number.isFinite(secPerKm) || secPerKm <= 0) {
    return '—'
  }
  const rounded = Math.round(secPerKm)
  const mins = Math.floor(rounded / 60)
  const secs = rounded % 60
  return `${mins}:${String(secs).padStart(2, '0')}`
}

/**
 * Parses a user-entered pace string (`4:30` or raw seconds `270`) into seconds per km.
 */
export function parsePaceToSecPerKm(raw: string): number | null {
  const trimmed = raw.trim()
  if (!trimmed) {
    return null
  }
  if (trimmed.includes(':')) {
    const parts = trimmed.split(':')
    if (parts.length !== 2) {
      return null
    }
    const mins = Number(parts[0])
    const secs = Number(parts[1])
    if (!Number.isFinite(mins) || !Number.isFinite(secs) || mins < 0 || secs < 0 || secs >= 60) {
      return null
    }
    const total = Math.round(mins * 60 + secs)
    return total > 0 ? total : null
  }
  const numeric = Number(trimmed)
  if (!Number.isFinite(numeric) || numeric <= 0) {
    return null
  }
  return Math.round(numeric)
}

/**
 * Formats a distance in meters as kilometres with fixed decimal places.
 */
export function formatDistanceKm(meters: number, digits = 1): string {
  return formatFixed(meters / 1000, digits)
}
