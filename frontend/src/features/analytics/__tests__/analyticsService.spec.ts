import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  createSegment,
  fetchActivityAnalytics,
  fetchAthleteSettings,
  fetchBestEfforts,
  fetchCalendar,
  fetchEddington,
  fetchFitnessTrend,
  fetchHeatmap,
  fetchRewind,
  fetchSegmentEfforts,
  fetchSegments,
  fetchYearProgressions,
  fetchZoneDistribution,
  mapActivityAnalytics,
  mapAthleteSetting,
  mapBestEfforts,
  mapCalendar,
  mapEddington,
  mapFitnessTrend,
  mapHeatmap,
  mapPrivateSegment,
  mapRecomputeResult,
  mapRewind,
  mapSegmentEfforts,
  mapSegmentRematchResult,
  mapYearProgressions,
  mapZoneDistribution,
  recomputeAnalytics,
  rematchSegment,
  timeframeToDays,
  toAthleteSettingWire,
  updateAthleteSetting,
} from '@/features/analytics/services/analytics'
import {
  classifyFormZone,
  formatDurationClock,
  formatPaceMinSec,
  parsePaceToSecPerKm,
} from '@/features/analytics/utils/formatters'
import { HttpError } from '@/services/http'

const apiFetchMock = vi.fn<(...args: unknown[]) => Promise<unknown>>()

vi.mock('@/services/http', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/http')>()),
  apiFetch: (...args: unknown[]) => apiFetchMock(...args),
}))

const UUID_1 = '11111111-1111-4111-8111-111111111111'
const UUID_2 = '22222222-2222-4222-8222-222222222222'
const UUID_3 = '33333333-3333-4333-8333-333333333333'
const UUID_4 = '44444444-4444-4444-8444-444444444444'

afterEach(() => {
  apiFetchMock.mockReset()
})

describe('analytics mappers and formatters', () => {
  it('converts UI timeframes to numeric days', () => {
    expect(timeframeToDays('30d')).toBe(30)
    expect(timeframeToDays('90d')).toBe(90)
    expect(timeframeToDays('180d')).toBe(180)
    expect(timeframeToDays('365d')).toBe(365)
    expect(timeframeToDays('all')).toBe(1825)
  })

  it('maps FitnessTrendResponse DTO to camelCase', () => {
    const summary = mapFitnessTrend({
      start_date: '2026-05-01',
      end_date: '2026-05-02',
      sport_category: 'all',
      current_ctl: 64.2,
      current_atl: 82.7,
      current_tsb: -18.5,
      current_form_zone: 'optimal',
      points: [
        {
          date: '2026-05-01',
          stress_score: 92,
          ctl: 60.1,
          atl: 70.5,
          tsb: -10.4,
          form_zone: 'optimal',
        },
        {
          date: '2026-05-02',
          stress_score: 115,
          ctl: 64.2,
          atl: 82.7,
          tsb: -18.5,
          form_zone: 'optimal',
        },
      ],
    })

    expect(summary.currentCtl).toBe(64.2)
    expect(summary.currentAtl).toBe(82.7)
    expect(summary.currentTsb).toBe(-18.5)
    expect(summary.currentFormZone).toBe('optimal')
    expect(summary.points).toHaveLength(2)
    expect(summary.points[1]?.stressScore).toBe(115)
    expect(classifyFormZone(-35)).toBe('overload')
    expect(classifyFormZone(12)).toBe('fresh')
    expect(classifyFormZone(30)).toBe('transition')
  })

  it('maps athlete settings both directions with version and exact schema keys', () => {
    const domain = mapAthleteSetting({
      id: UUID_1,
      effective_from: '2026-01-15',
      max_hr: 192,
      resting_hr: 48,
      lthr: 174,
      ftp_watts: 285,
      running_threshold_pace_sec_km: 255,
      weight_kg: 68.5,
      hr_zones_json: null,
      power_zones_json: null,
      pace_zones_json: null,
      version: 3,
    })

    expect(domain).toEqual({
      id: UUID_1,
      effectiveFrom: '2026-01-15',
      maxHr: 192,
      restingHr: 48,
      lthr: 174,
      ftpWatts: 285,
      runningThresholdPaceSecKm: 255,
      weightKg: 68.5,
      hrZonesJson: null,
      powerZonesJson: null,
      paceZonesJson: null,
      version: 3,
    })

    expect(toAthleteSettingWire(domain)).toEqual({
      effective_from: '2026-01-15',
      max_hr: 192,
      resting_hr: 48,
      lthr: 174,
      ftp_watts: 285,
      running_threshold_pace_sec_km: 255,
      weight_kg: 68.5,
      hr_zones_json: null,
      power_zones_json: null,
      pace_zones_json: null,
    })
  })

  it('maps ZoneDistributionResponse using zones with empty weekly by default', () => {
    const dist = mapZoneDistribution({
      metric: 'hr',
      sport_category: 'all',
      days: 90,
      total_seconds: 2400,
      zones: [
        {
          zone: 1,
          label: 'Z1 Recovery',
          min_value: 0,
          max_value: 130,
          seconds: 600,
          percentage: 25,
        },
        {
          zone: 2,
          label: 'Z2 Endurance',
          min_value: 130,
          max_value: 150,
          seconds: 1800,
          percentage: 75,
        },
      ],
    })

    expect(dist.totalSeconds).toBe(2400)
    expect(dist.zones[0]?.percentage).toBe(25)
    expect(dist.zones[1]?.percentage).toBe(75)
    expect(dist.weekly).toEqual([])
  })

  it('maps year progressions, best efforts, heatmap, segments, eddington, calendar, rewind, and recompute', () => {
    const prog = mapYearProgressions({
      metric: 'distance',
      sport_category: 'ride',
      years: [
        { year: 2025, total_value: 120000, points: [{ day_of_year: 1, cumulative_value: 15000 }] },
        { year: 2026, total_value: 80000, points: [{ day_of_year: 1, cumulative_value: 20000 }] },
      ],
    })
    expect(prog.years.map((s) => s.year)).toEqual([2026, 2025])
    expect(prog.years[0]?.totalValue).toBe(80000)

    const efforts = mapBestEfforts({
      sport_category: 'all',
      records: [
        {
          sport_category: 'run',
          effort_key: '5k',
          best: {
            id: UUID_1,
            activity_id: UUID_2,
            sport_category: 'run',
            effort_key: '5k',
            elapsed_seconds: 1180,
            average_power: null,
            distance_m: 5000,
            achieved_at: '2026-04-12T08:00:00Z',
          },
          history: [],
        },
        {
          sport_category: 'ride',
          effort_key: 'ride_40k',
          best: {
            id: UUID_2,
            activity_id: UUID_3,
            sport_category: 'ride',
            effort_key: 'ride_40k',
            elapsed_seconds: 3900,
            average_power: 245,
            distance_m: 40000,
            achieved_at: '2026-04-20T09:00:00Z',
          },
          history: [],
        },
        {
          sport_category: 'ride',
          effort_key: 'power_20m',
          best: {
            id: UUID_3,
            activity_id: UUID_4,
            sport_category: 'ride',
            effort_key: 'power_20m',
            elapsed_seconds: 1200,
            average_power: 310,
            distance_m: 12000,
            achieved_at: '2026-05-01T10:00:00Z',
          },
          history: [],
        },
      ],
    })
    expect(efforts.runDistances[0]).toMatchObject({
      label: '5 km',
      activityId: UUID_2,
      elapsedSeconds: 1180,
    })
    expect(efforts.rideDistances[0]).toMatchObject({
      label: '40 km',
      activityId: UUID_3,
      elapsedSeconds: 3900,
    })
    expect(efforts.powerPeaks[0]).toMatchObject({
      label: '20m Power',
      activityId: UUID_4,
      value: 310,
      unit: 'W',
    })

    const heatmap = mapHeatmap({
      sport_category: 'ride',
      track_count: 1,
      tracks: [
        {
          activity_id: UUID_1,
          activity_date: '2026-05-01',
          sport_category: 'ride',
          polyline: '_p~iF~ps|U_ulLnnqC',
          min_lat: 38.5,
          max_lat: 40.7,
          min_lon: -120.95,
          max_lon: -120.2,
        },
        {
          activity_id: UUID_2,
          activity_date: '2026-05-02',
          sport_category: 'ride',
          polyline: '',
          min_lat: 0,
          max_lat: 0,
          min_lon: 0,
          max_lon: 0,
        },
      ],
    })
    expect(heatmap.trackCount).toBe(1)
    expect(heatmap.tracks).toHaveLength(1)
    expect(heatmap.tracks[0]?.activityId).toBe(UUID_1)

    const seg = mapPrivateSegment({
      id: UUID_1,
      name: 'Hill Climb',
      description: 'Steep finish',
      sport_category: 'ride',
      source_activity_id: UUID_2,
      distance_m: 2450,
      elevation_gain_m: 190,
      polyline: '_p~iF~ps|U_ulLnnqC',
      start_lat: 38.5,
      start_lon: -120.2,
      end_lat: 40.7,
      end_lon: -120.95,
      min_lat: 38.5,
      max_lat: 40.7,
      min_lon: -120.95,
      max_lon: -120.2,
      created_at: '2026-05-01T12:00:00Z',
      version: 2,
    })
    expect(seg.distanceM).toBe(2450)
    expect(seg.elevationGainM).toBe(190)
    expect(seg.version).toBe(2)

    const segEfforts = mapSegmentEfforts([
      {
        id: UUID_3,
        segment_id: UUID_1,
        activity_id: UUID_2,
        elapsed_seconds: 440,
        moving_seconds: 435,
        average_hr: 165,
        average_power: 280,
        average_speed: 5.5,
        achieved_at: '2026-05-01T10:00:00Z',
      },
      {
        id: UUID_4,
        segment_id: UUID_1,
        activity_id: UUID_3,
        elapsed_seconds: 412,
        moving_seconds: 410,
        average_hr: 171,
        average_power: 295,
        average_speed: 5.9,
        achieved_at: '2026-05-05T10:00:00Z',
      },
    ])
    expect(segEfforts[0]).toMatchObject({ id: UUID_4, rank: 1, isPr: true, averagePower: 295 })
    expect(segEfforts[1]).toMatchObject({ id: UUID_3, rank: 2, isPr: false })

    const rematch = mapSegmentRematchResult({ segment_id: UUID_1, efforts_matched: 4 })
    expect(rematch).toEqual({ segmentId: UUID_1, effortsMatched: 4 })

    const edd = mapEddington({
      sport_category: 'ride',
      eddington_number: 42,
      days_needed_for_next: 3,
      total_active_days: 90,
      histogram: [{ distance_km: 42, days_completed: 42, days_needed: 0 }],
    })
    expect(edd.nextTarget).toBe(43)
    expect(edd.daysNeededForNext).toBe(3)
    expect(edd.histogram[0]).toEqual({ distanceKm: 42, daysCompleted: 42, daysNeeded: 0 })

    const cal = mapCalendar({
      year: 2026,
      sport_category: 'all',
      active_days: 1,
      current_streak_days: 4,
      longest_streak_days: 14,
      days: [
        {
          date: '2026-05-01',
          activity_count: 2,
          distance_m: 12000,
          moving_time_s: 3600,
          elevation_gain_m: 250,
          stress_score: 85,
          sports: ['run', 'ride'],
        },
      ],
    })
    expect(cal.activeDays).toBe(1)
    expect(cal.days[0]?.level).toBe(3)

    const rewind = mapRewind({
      year: 2026,
      total_activities: 55,
      total_distance_m: 1_450_000,
      total_moving_time_s: 180_000,
      total_elevation_gain_m: 22_000,
      total_stress_score: 4200,
      active_days: 48,
      longest_streak_days: 10,
      most_active_month: 5,
      by_sport: [
        {
          sport_category: 'ride',
          activity_count: 35,
          distance_m: 1_200_000,
          moving_time_s: 140_000,
          elevation_gain_m: 19_000,
          stress_score: 3100,
        },
      ],
      longest_distance_activity: {
        activity_id: UUID_1,
        activity_date: '2026-05-10',
        sport_category: 'ride',
        value: 150_000,
      },
      biggest_climb_activity: {
        activity_id: UUID_2,
        activity_date: '2026-05-15',
        sport_category: 'ride',
        value: 2400,
      },
      hardest_effort_activity: {
        activity_id: UUID_3,
        activity_date: '2026-05-20',
        sport_category: 'run',
        value: 185,
      },
      peak_ctl: 72.5,
      eddington_run_km: 15,
      eddington_ride_km: 52,
      personal_records_count: 6,
    })
    expect(rewind.totalStressScore).toBe(4200)
    expect(rewind.mostActiveMonth).toBe(5)
    expect(rewind.longestDistanceActivity?.activityId).toBe(UUID_1)
    expect(rewind.hardestEffortActivity?.activityId).toBe(UUID_3)
    expect(rewind.peakCtl).toBe(72.5)

    expect(mapRecomputeResult({ activities_processed: 12, segments_matched: 7 })).toEqual({
      activitiesProcessed: 12,
      segmentsMatched: 7,
    })
  })

  it('calls apiFetch with exact query params, pagination unwrapping, If-Match, and strict payloads', async () => {
    apiFetchMock.mockResolvedValueOnce({
      start_date: '2025-11-01',
      end_date: '2026-05-01',
      sport_category: 'run',
      current_ctl: 10,
      current_atl: 8,
      current_tsb: 2,
      current_form_zone: 'neutral',
      points: [],
    })
    const trend = await fetchFitnessTrend({ timeframe: '180d', sport: 'run' })
    expect(apiFetchMock).toHaveBeenCalledWith(
      '/analytics/fitness-trend?days=180&sport_category=run',
    )
    expect(trend.currentCtl).toBe(10)

    apiFetchMock.mockResolvedValueOnce({
      metric: 'power',
      sport_category: 'ride',
      days: 30,
      total_seconds: 0,
      zones: [],
    })
    await fetchZoneDistribution({ metric: 'power', timeframe: '30d', sport: 'ride' })
    expect(apiFetchMock).toHaveBeenCalledWith(
      '/analytics/zones?days=30&metric=power&sport_category=ride',
    )

    apiFetchMock.mockResolvedValueOnce({ metric: 'distance', sport_category: 'all', years: [] })
    await fetchYearProgressions({ metric: 'distance', sport: 'all' })
    expect(apiFetchMock).toHaveBeenCalledWith(
      '/analytics/year-progressions?metric=distance&sport_category=all',
    )

    apiFetchMock.mockResolvedValueOnce({ sport_category: 'run', records: [] })
    await fetchBestEfforts({ sport: 'run' })
    expect(apiFetchMock).toHaveBeenCalledWith('/analytics/best-efforts?sport_category=run')

    apiFetchMock.mockResolvedValueOnce({ sport_category: 'all', track_count: 0, tracks: [] })
    await fetchHeatmap({ sport: 'all', startDate: '2026-01-01', endDate: '2026-05-01' })
    expect(apiFetchMock).toHaveBeenCalledWith(
      '/analytics/heatmap?sport_category=all&start_date=2026-01-01&end_date=2026-05-01',
    )

    apiFetchMock.mockResolvedValueOnce({
      items: [
        {
          id: UUID_1,
          effective_from: '2026-01-01',
          max_hr: 190,
          resting_hr: 55,
          version: 4,
        },
      ],
      total: 1,
      page: 1,
      num_records: 200,
      next: null,
    })
    const settings = await fetchAthleteSettings()
    expect(apiFetchMock).toHaveBeenCalledWith(
      '/analytics/athlete-settings?num_records=200&page_number=1',
      {},
    )
    expect(settings).toHaveLength(1)
    expect(settings[0]?.version).toBe(4)

    apiFetchMock.mockResolvedValueOnce({
      id: UUID_1,
      effective_from: '2026-01-01',
      max_hr: 192,
      resting_hr: 54,
      lthr: 172,
      ftp_watts: 280,
      running_threshold_pace_sec_km: 260,
      weight_kg: 70,
      hr_zones_json: null,
      power_zones_json: null,
      pace_zones_json: null,
      version: 5,
    })
    await updateAthleteSetting(
      UUID_1,
      {
        effectiveFrom: '2026-01-01',
        maxHr: 192,
        restingHr: 54,
        lthr: 172,
        ftpWatts: 280,
        runningThresholdPaceSecKm: 260,
        weightKg: 70,
      },
      4,
    )
    expect(apiFetchMock).toHaveBeenCalledWith(`/analytics/athlete-settings/${UUID_1}`, {
      method: 'PUT',
      headers: { 'If-Match': '"4"' },
      body: JSON.stringify({
        effective_from: '2026-01-01',
        max_hr: 192,
        resting_hr: 54,
        lthr: 172,
        ftp_watts: 280,
        running_threshold_pace_sec_km: 260,
        weight_kg: 70,
        hr_zones_json: null,
        power_zones_json: null,
        pace_zones_json: null,
      }),
    })

    apiFetchMock.mockResolvedValueOnce({
      items: [],
      total: 0,
      page: 1,
      num_records: 200,
      next: null,
    })
    await fetchSegments()
    expect(apiFetchMock).toHaveBeenCalledWith(
      '/analytics/segments?num_records=200&page_number=1',
      {},
    )

    apiFetchMock.mockResolvedValueOnce({
      id: UUID_1,
      name: 'Sprint',
      description: 'Final 500m',
      sport_category: 'ride',
      source_activity_id: UUID_2,
      distance_m: 500,
      elevation_gain_m: 12,
      polyline: '_p~iF~ps|U',
      start_lat: 0,
      start_lon: 0,
      end_lat: 0,
      end_lon: 0,
      min_lat: 0,
      max_lat: 0,
      min_lon: 0,
      max_lon: 0,
      created_at: '2026-05-01T00:00:00Z',
      version: 1,
    })
    const created = await createSegment({
      activityId: UUID_2,
      name: 'Sprint',
      description: 'Final 500m',
      startIndex: 20,
      endIndex: 35,
    })
    expect(apiFetchMock).toHaveBeenCalledWith('/analytics/segments', {
      method: 'POST',
      body: JSON.stringify({
        activity_id: UUID_2,
        name: 'Sprint',
        description: 'Final 500m',
        start_index: 20,
        end_index: 35,
      }),
    })
    expect(created.id).toBe(UUID_1)

    apiFetchMock.mockResolvedValueOnce({
      items: [],
      total: 0,
      page: 1,
      num_records: 200,
      next: null,
    })
    await fetchSegmentEfforts(UUID_1)
    expect(apiFetchMock).toHaveBeenCalledWith(
      `/analytics/segments/${UUID_1}/efforts?num_records=200&page_number=1`,
      {},
    )

    apiFetchMock.mockResolvedValueOnce({ segment_id: UUID_1, efforts_matched: 2 })
    const rematched = await rematchSegment(UUID_1)
    expect(rematched.effortsMatched).toBe(2)

    apiFetchMock.mockResolvedValueOnce({
      sport_category: 'ride',
      eddington_number: 20,
      days_needed_for_next: 2,
      total_active_days: 30,
      histogram: [],
    })
    await fetchEddington({ sport: 'ride' })
    expect(apiFetchMock).toHaveBeenCalledWith('/analytics/eddington?sport_category=ride')

    apiFetchMock.mockResolvedValueOnce({
      year: 2026,
      sport_category: 'all',
      active_days: 0,
      longest_streak_days: 0,
      current_streak_days: 0,
      days: [],
    })
    await fetchCalendar({ year: 2026, sport: 'all' })
    expect(apiFetchMock).toHaveBeenCalledWith('/analytics/calendar?year=2026&sport_category=all')

    apiFetchMock.mockResolvedValueOnce({ activities_processed: 5, segments_matched: 3 })
    const recomputed = await recomputeAnalytics()
    expect(recomputed).toEqual({ activitiesProcessed: 5, segmentsMatched: 3 })
  })

  it('maps weekly zone buckets chronologically with z1..zN keys', () => {
    const dist = mapZoneDistribution({
      metric: 'hr',
      sport_category: 'run',
      days: 90,
      total_seconds: 1800,
      zones: [
        { zone: 1, label: 'Recovery', seconds: 600, percentage: 33.3 },
        { zone: 2, label: 'Endurance', seconds: 1200, percentage: 66.7 },
      ],
      weekly: [
        {
          week_start: '2026-03-09',
          zones: { z1: 200, z2: 400 },
          total_seconds: 600,
        },
        {
          week_start: '2026-03-02',
          zones: { z1: 400, z2: 800 },
          total_seconds: 1200,
        },
      ],
    })

    expect(dist.weekly.map((w) => w.weekStart)).toEqual(['2026-03-02', '2026-03-09'])
    expect(dist.weekly[0]).toEqual({
      weekStart: '2026-03-02',
      zones: { z1: 400, z2: 800 },
      totalSeconds: 1200,
    })
    expect(dist.weekly[1]?.totalSeconds).toBe(600)
  })

  it('maps Rewind monthly breakdown sorted Jan-Dec', async () => {
    const rewindDto = {
      year: 2026,
      total_activities: 5,
      total_distance_m: 80_000,
      total_moving_time_s: 14_400,
      total_elevation_gain_m: 900,
      total_stress_score: 340,
      active_days: 5,
      longest_streak_days: 2,
      most_active_month: 5,
      by_sport: [],
      monthly: [
        {
          month: 5,
          activity_count: 3,
          distance_m: 50_000,
          moving_time_s: 9000,
          elevation_gain_m: 600,
          stress_score: 210,
        },
        {
          month: 1,
          activity_count: 2,
          distance_m: 30_000,
          moving_time_s: 5400,
          elevation_gain_m: 300,
          stress_score: 130,
        },
      ],
      peak_ctl: 45,
      eddington_run_km: 10,
      eddington_ride_km: 25,
      personal_records_count: 2,
    }
    apiFetchMock.mockResolvedValueOnce(rewindDto)
    const summary = await fetchRewind({ year: 2026 })
    expect(apiFetchMock).toHaveBeenCalledWith('/analytics/rewind?year=2026')
    expect(summary.monthly).toEqual([
      {
        month: 1,
        activityCount: 2,
        distanceM: 30_000,
        movingTimeS: 5400,
        elevationGainM: 300,
        stressScore: 130,
      },
      {
        month: 5,
        activityCount: 3,
        distanceM: 50_000,
        movingTimeS: 9000,
        elevationGainM: 600,
        stressScore: 210,
      },
    ])
  })

  it('maps ActivityAnalytics and returns null on 404', async () => {
    const dto = {
      id: UUID_1,
      activity_id: UUID_2,
      activity_date: '2026-05-01',
      activity_type: 'ride',
      sport_category: 'ride' as const,
      distance_m: 42_000,
      moving_time_s: 4500,
      elevation_gain_m: 620,
      trimp: 112.4,
      hrss: 88.5,
      pss: 96.2,
      rtss: null,
      stress_score: 96.2,
      stress_source: 'power' as const,
      intensity_factor: 0.88,
      hr_zones_seconds: [300, 1200, 1500, 1000, 500],
      power_zones_seconds: [400, 1100, 1200, 900, 500, 300, 100],
      pace_zones_seconds: null,
      simplified_polyline: '_p~iF~ps|U_ulLnnqC',
      computed_at: '2026-05-01T12:00:00Z',
    }
    const mapped = mapActivityAnalytics(dto)
    expect(mapped.stressScore).toBe(96.2)
    expect(mapped.stressSource).toBe('power')
    expect(mapped.intensityFactor).toBe(0.88)
    expect(mapped.hrZonesSeconds).toEqual([300, 1200, 1500, 1000, 500])
    expect(mapped.powerZonesSeconds).toHaveLength(7)

    apiFetchMock.mockResolvedValueOnce(dto)
    const fetched = await fetchActivityAnalytics(UUID_2)
    expect(apiFetchMock).toHaveBeenCalledWith(`/analytics/activities/${UUID_2}`)
    expect(fetched?.activityId).toBe(UUID_2)

    apiFetchMock.mockRejectedValueOnce(
      new HttpError(404, 'Not Found', null, 'urn:endurain:error:not-found'),
    )
    const missing = await fetchActivityAnalytics(UUID_3)
    expect(missing).toBeNull()
  })

  it('formats and parses pace and durations accurately', () => {
    expect(formatDurationClock(3665)).toBe('1:01:05')
    expect(formatDurationClock(245)).toBe('4:05')
    expect(formatPaceMinSec(270)).toBe('4:30')
    expect(parsePaceToSecPerKm('4:30')).toBe(270)
    expect(parsePaceToSecPerKm('255')).toBe(255)
    expect(parsePaceToSecPerKm('bad')).toBeNull()
  })
})
