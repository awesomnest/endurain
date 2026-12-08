import type {
  ActivityAnalytics,
  ActivityAnalyticsDto,
  AthleteSetting,
  AthleteSettingDto,
  AthleteSettingInput,
  AthleteSettingWireDto,
  BestEffort,
  BestEffortCategory,
  BestEffortEntry,
  BestEffortReadDto,
  BestEffortRecordDto,
  BestEfforts,
  BestEffortsResponseDto,
  CalendarDay,
  CalendarDayDto,
  CalendarResponseDto,
  CalendarSummary,
  CreateSegmentInput,
  EddingtonHistogramBin,
  EddingtonResponseDto,
  EddingtonSummary,
  FitnessTimeframe,
  FitnessTrendPoint,
  FitnessTrendPointDto,
  FitnessTrendResponseDto,
  FitnessTrendSummary,
  HeatmapData,
  HeatmapResponseDto,
  HeatmapTrack,
  HeatmapTrackDto,
  PrivateSegment,
  PrivateSegmentCreateDto,
  PrivateSegmentDto,
  ProgressionMetric,
  RecomputeResult,
  RecomputeResultDto,
  RewindHighlight,
  RewindHighlightDto,
  RewindMonthlySummary,
  RewindMonthlySummaryDto,
  RewindResponseDto,
  RewindSportBreakdown,
  RewindSportBreakdownDto,
  RewindSummary,
  SegmentEffort,
  SegmentEffortDto,
  SegmentRematchResult,
  SegmentRematchResultDto,
  SportFilter,
  WeeklyZoneBucket,
  WeeklyZoneBucketDto,
  YearProgressionPoint,
  YearProgressionPointDto,
  YearProgressions,
  YearProgressionSeries,
  YearProgressionSeriesDto,
  YearProgressionsResponseDto,
  ZoneBucket,
  ZoneBucketDto,
  ZoneDistribution,
  ZoneDistributionDto,
  ZoneMetric,
  ZoneTimeframe,
} from '@/features/analytics/types'

import { normalizeFormZone } from '@/features/analytics/utils/formatters'
import { apiFetch, HttpError } from '@/services/http'
import { ifMatchHeaders, rowVersion } from '@/services/ifMatch'
import { fetchAllPages } from '@/services/pagination'
import { isProblem } from '@/services/problems'

const TIMEFRAME_DAYS: Record<FitnessTimeframe | ZoneTimeframe, number> = {
  '30d': 30,
  '90d': 90,
  '180d': 180,
  '365d': 365,
  all: 0,
}

const EFFORT_KEY_LABELS: Record<string, string> = {
  '400m': '400m',
  '1k': '1 km',
  '5k': '5 km',
  '10k': '10 km',
  half_marathon: 'Half Marathon',
  marathon: 'Marathon',
  ride_10k: '10 km',
  ride_20k: '20 km',
  ride_40k: '40 km',
  ride_100k: '100 km',
  power_1m: '1m Power',
  power_5m: '5m Power',
  power_20m: '20m Power',
  power_60m: '60m Power',
}

/** Converts a UI timeframe token to the backend's numeric `days` query parameter. */
export function timeframeToDays(timeframe: FitnessTimeframe | ZoneTimeframe): number {
  return TIMEFRAME_DAYS[timeframe]
}

/** Formats a backend `effort_key` into a human-readable label. */
export function formatEffortKeyLabel(effortKey: string): string {
  const mapped = EFFORT_KEY_LABELS[effortKey]
  if (mapped) return mapped
  return effortKey.replace(/_/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function buildQuery(params: Record<string, string | number | null | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== '') {
      search.set(key, String(value))
    }
  }
  const encoded = search.toString()
  return encoded ? `?${encoded}` : ''
}

function computeCalendarLevel(stressScore: number, activityCount: number): 0 | 1 | 2 | 3 | 4 {
  if (activityCount <= 0) return 0
  if (stressScore > 0) {
    if (stressScore < 40) return 1
    if (stressScore < 80) return 2
    if (stressScore < 140) return 3
    return 4
  }
  if (activityCount === 1) return 1
  if (activityCount === 2) return 2
  if (activityCount === 3) return 3
  return 4
}

/* -------------------------------------------------------------------------- */
/* Pure DTO Mappers                                                           */
/* -------------------------------------------------------------------------- */

export function mapFitnessTrendPoint(dto: FitnessTrendPointDto): FitnessTrendPoint {
  const tsb = Number(dto.tsb ?? 0)
  return {
    date: dto.date,
    stressScore: Number(dto.stress_score ?? 0),
    ctl: Number(dto.ctl ?? 0),
    atl: Number(dto.atl ?? 0),
    tsb,
    formZone: normalizeFormZone(dto.form_zone, tsb),
  }
}

export function mapFitnessTrend(dto: FitnessTrendResponseDto): FitnessTrendSummary {
  const points = (dto.points ?? []).map(mapFitnessTrendPoint)
  const latest = points[points.length - 1]
  const currentCtl = Number(dto.current_ctl ?? latest?.ctl ?? 0)
  const currentAtl = Number(dto.current_atl ?? latest?.atl ?? 0)
  const currentTsb = Number(dto.current_tsb ?? latest?.tsb ?? currentCtl - currentAtl)

  return {
    startDate: dto.start_date,
    endDate: dto.end_date,
    sportCategory: dto.sport_category,
    currentCtl,
    currentAtl,
    currentTsb,
    currentFormZone: normalizeFormZone(dto.current_form_zone, currentTsb),
    points,
  }
}

export function mapAthleteSetting(dto: AthleteSettingDto): AthleteSetting {
  return {
    id: dto.id,
    effectiveFrom: dto.effective_from,
    maxHr: Number(dto.max_hr),
    restingHr: Number(dto.resting_hr),
    lthr: dto.lthr ?? null,
    ftpWatts: dto.ftp_watts ?? null,
    runningThresholdPaceSecKm: dto.running_threshold_pace_sec_km ?? null,
    weightKg: dto.weight_kg ?? null,
    hrZonesJson: dto.hr_zones_json ?? null,
    powerZonesJson: dto.power_zones_json ?? null,
    paceZonesJson: dto.pace_zones_json ?? null,
    version: rowVersion(dto.version),
  }
}

export function toAthleteSettingWire(input: AthleteSettingInput): AthleteSettingWireDto {
  return {
    effective_from: input.effectiveFrom,
    max_hr: Math.round(input.maxHr),
    resting_hr: Math.round(input.restingHr),
    lthr: input.lthr !== null ? Math.round(input.lthr) : null,
    ftp_watts: input.ftpWatts !== null ? Math.round(input.ftpWatts) : null,
    running_threshold_pace_sec_km:
      input.runningThresholdPaceSecKm !== null ? Math.round(input.runningThresholdPaceSecKm) : null,
    weight_kg: input.weightKg,
    hr_zones_json: input.hrZonesJson ?? null,
    power_zones_json: input.powerZonesJson ?? null,
    pace_zones_json: input.paceZonesJson ?? null,
  }
}

export function mapRecomputeResult(dto: RecomputeResultDto): RecomputeResult {
  return {
    activitiesProcessed: Number(dto.activities_processed ?? 0),
    segmentsMatched: Number(dto.segments_matched ?? 0),
  }
}

export function mapZoneBucket(dto: ZoneBucketDto, totalSeconds: number): ZoneBucket {
  const seconds = Math.max(0, Number(dto.seconds ?? 0))
  const computedPct = totalSeconds > 0 ? (seconds / totalSeconds) * 100 : 0
  return {
    zone: Number(dto.zone),
    label: dto.label,
    minValue: dto.min_value ?? null,
    maxValue: dto.max_value ?? null,
    seconds,
    percentage:
      dto.percentage !== null && dto.percentage !== undefined
        ? Number(dto.percentage)
        : computedPct,
  }
}

export function mapActivityAnalytics(dto: ActivityAnalyticsDto): ActivityAnalytics {
  return {
    id: dto.id,
    activityId: dto.activity_id,
    activityDate: dto.activity_date,
    activityType: dto.activity_type,
    sportCategory: dto.sport_category,
    distanceM: Number(dto.distance_m ?? 0),
    movingTimeS: Number(dto.moving_time_s ?? 0),
    elapsedTimeS: Number(dto.elapsed_time_s ?? 0),
    elevationGainM: Number(dto.elevation_gain_m ?? 0),
    elevationLossM: Number(dto.elevation_loss_m ?? 0),
    calories: Number(dto.calories ?? 0),
    trimp: dto.trimp ?? null,
    hrss: dto.hrss ?? null,
    pss: dto.pss ?? null,
    rtss: dto.rtss ?? null,
    stressScore: Number(dto.stress_score ?? 0),
    stressSource: dto.stress_source,
    intensityFactor: dto.intensity_factor ?? null,
    hrZonesSeconds: dto.hr_zones_seconds ? dto.hr_zones_seconds.map((v) => Number(v ?? 0)) : null,
    powerZonesSeconds: dto.power_zones_seconds
      ? dto.power_zones_seconds.map((v) => Number(v ?? 0))
      : null,
    paceZonesSeconds: dto.pace_zones_seconds
      ? dto.pace_zones_seconds.map((v) => Number(v ?? 0))
      : null,
    simplifiedPolyline: dto.simplified_polyline ?? null,
    computedAt: dto.computed_at,
  }
}

export function mapWeeklyZoneBucket(dto: WeeklyZoneBucketDto): WeeklyZoneBucket {
  const zones: Record<string, number> = {}
  for (const [key, sec] of Object.entries(dto.zones ?? {})) {
    zones[key] = Math.max(0, Number(sec ?? 0))
  }
  const computedTotal = Object.values(zones).reduce((sum, sec) => sum + sec, 0)
  return {
    weekStart: dto.week_start,
    zones,
    totalSeconds: Number(dto.total_seconds ?? computedTotal),
  }
}

export function mapZoneDistribution(dto: ZoneDistributionDto): ZoneDistribution {
  const rawZones = dto.zones ?? []
  const sumSeconds = rawZones.reduce((acc, item) => acc + Math.max(0, Number(item.seconds ?? 0)), 0)
  const totalSeconds = Number(dto.total_seconds ?? sumSeconds)

  return {
    metric: dto.metric,
    sportCategory: dto.sport_category,
    days: Number(dto.days),
    totalSeconds,
    zones: rawZones.map((bucket) => mapZoneBucket(bucket, totalSeconds)),
    weekly: (dto.weekly ?? [])
      .map(mapWeeklyZoneBucket)
      .sort((a, b) => a.weekStart.localeCompare(b.weekStart)),
  }
}

function mapYearProgressionPoint(dto: YearProgressionPointDto): YearProgressionPoint {
  return {
    dayOfYear: Number(dto.day_of_year),
    cumulativeValue: Number(dto.cumulative_value),
  }
}

function mapYearProgressionSeries(dto: YearProgressionSeriesDto): YearProgressionSeries {
  const points = (dto.points ?? []).map(mapYearProgressionPoint)
  const last = points[points.length - 1]
  return {
    year: dto.year,
    totalValue: Number(dto.total_value ?? last?.cumulativeValue ?? 0),
    points,
  }
}

export function mapYearProgressions(dto: YearProgressionsResponseDto): YearProgressions {
  return {
    metric: dto.metric,
    sportCategory: dto.sport_category,
    years: (dto.years ?? []).map(mapYearProgressionSeries).sort((a, b) => b.year - a.year),
  }
}

function mapBestEffortEntry(dto: BestEffortReadDto): BestEffortEntry {
  return {
    id: dto.id,
    activityId: dto.activity_id,
    sportCategory: dto.sport_category,
    effortKey: dto.effort_key,
    elapsedSeconds: Number(dto.elapsed_seconds),
    averagePower: dto.average_power ?? null,
    distanceM: Number(dto.distance_m),
    achievedAt: dto.achieved_at,
  }
}

function resolveRecordCategory(record: BestEffortRecordDto): BestEffortCategory {
  if (record.effort_key.startsWith('power_')) {
    return 'power'
  }
  if (record.sport_category === 'ride' || record.effort_key.startsWith('ride_')) {
    return 'ride'
  }
  return 'run'
}

export function mapBestEffortRecord(record: BestEffortRecordDto): BestEffort {
  const category = resolveRecordCategory(record)
  const best = record.best
  const isPower = category === 'power'
  return {
    id: best.id,
    category,
    effortKey: record.effort_key,
    label: formatEffortKeyLabel(record.effort_key),
    elapsedSeconds: Number(best.elapsed_seconds),
    averagePower: best.average_power ?? null,
    distanceM: Number(best.distance_m),
    value: isPower ? Number(best.average_power ?? 0) : Number(best.elapsed_seconds),
    unit: isPower ? 'W' : 's',
    activityId: best.activity_id,
    achievedAt: best.achieved_at,
    sportCategory: record.sport_category,
    history: (record.history ?? []).map(mapBestEffortEntry),
  }
}

export function mapBestEfforts(dto: BestEffortsResponseDto): BestEfforts {
  const runDistances: BestEffort[] = []
  const rideDistances: BestEffort[] = []
  const powerPeaks: BestEffort[] = []

  for (const record of dto.records ?? []) {
    const mapped = mapBestEffortRecord(record)
    if (mapped.category === 'power') {
      powerPeaks.push(mapped)
    } else if (mapped.category === 'ride') {
      rideDistances.push(mapped)
    } else {
      runDistances.push(mapped)
    }
  }

  return { runDistances, rideDistances, powerPeaks }
}

export function mapHeatmapTrack(dto: HeatmapTrackDto): HeatmapTrack {
  return {
    activityId: dto.activity_id,
    activityDate: dto.activity_date,
    sportCategory: dto.sport_category,
    polyline: dto.polyline,
    minLat: Number(dto.min_lat),
    maxLat: Number(dto.max_lat),
    minLon: Number(dto.min_lon),
    maxLon: Number(dto.max_lon),
  }
}

export function mapHeatmap(dto: HeatmapResponseDto): HeatmapData {
  const tracks = (dto.tracks ?? []).map(mapHeatmapTrack).filter((t) => t.polyline.length > 0)
  return {
    sportCategory: dto.sport_category,
    trackCount: Number(dto.track_count ?? tracks.length),
    tracks,
  }
}

export function mapPrivateSegment(dto: PrivateSegmentDto): PrivateSegment {
  return {
    id: dto.id,
    name: dto.name,
    description: dto.description ?? null,
    sportCategory: dto.sport_category,
    sourceActivityId: dto.source_activity_id ?? null,
    distanceM: Number(dto.distance_m),
    elevationGainM: Number(dto.elevation_gain_m),
    polyline: dto.polyline,
    startLat: Number(dto.start_lat),
    startLon: Number(dto.start_lon),
    endLat: Number(dto.end_lat),
    endLon: Number(dto.end_lon),
    minLat: Number(dto.min_lat),
    maxLat: Number(dto.max_lat),
    minLon: Number(dto.min_lon),
    maxLon: Number(dto.max_lon),
    createdAt: dto.created_at,
    version: rowVersion(dto.version),
  }
}

export function mapSegmentEffort(
  dto: SegmentEffortDto,
  options: { rank: number; isPr: boolean },
): SegmentEffort {
  return {
    id: dto.id,
    segmentId: dto.segment_id,
    activityId: dto.activity_id,
    elapsedSeconds: Number(dto.elapsed_seconds),
    movingSeconds: Number(dto.moving_seconds),
    averageHr: dto.average_hr ?? null,
    averagePower: dto.average_power ?? null,
    averageSpeed: dto.average_speed ?? null,
    achievedAt: dto.achieved_at,
    rank: options.rank,
    isPr: options.isPr,
  }
}

export function mapSegmentEfforts(dtos: SegmentEffortDto[]): SegmentEffort[] {
  if (dtos.length === 0) return []
  const sorted = [...dtos].sort((a, b) => a.elapsed_seconds - b.elapsed_seconds)
  const fastest = sorted[0]?.elapsed_seconds ?? Number.POSITIVE_INFINITY
  return sorted.map((dto, idx) =>
    mapSegmentEffort(dto, {
      rank: idx + 1,
      isPr: dto.elapsed_seconds === fastest,
    }),
  )
}

export function mapSegmentRematchResult(dto: SegmentRematchResultDto): SegmentRematchResult {
  return {
    segmentId: dto.segment_id,
    effortsMatched: Number(dto.efforts_matched ?? 0),
  }
}

export function mapEddington(dto: EddingtonResponseDto): EddingtonSummary {
  const eddingtonNumber = Number(dto.eddington_number ?? 0)
  const histogram: EddingtonHistogramBin[] = (dto.histogram ?? []).map((bar) => ({
    distanceKm: Number(bar.distance_km),
    daysCompleted: Number(bar.days_completed),
    daysNeeded: Number(bar.days_needed),
  }))

  return {
    sportCategory: dto.sport_category,
    eddingtonNumber,
    daysNeededForNext: Number(dto.days_needed_for_next ?? 1),
    totalActiveDays: Number(dto.total_active_days ?? 0),
    nextTarget: eddingtonNumber + 1,
    histogram,
  }
}

function mapCalendarDay(dto: CalendarDayDto): CalendarDay {
  const activityCount = Number(dto.activity_count ?? 0)
  const stressScore = Number(dto.stress_score ?? 0)
  return {
    date: dto.date,
    activityCount,
    distanceM: Number(dto.distance_m ?? 0),
    movingTimeS: Number(dto.moving_time_s ?? 0),
    elevationGainM: Number(dto.elevation_gain_m ?? 0),
    stressScore,
    sports: dto.sports ?? [],
    level: computeCalendarLevel(stressScore, activityCount),
  }
}

export function mapCalendar(dto: CalendarResponseDto): CalendarSummary {
  const days = (dto.days ?? []).map(mapCalendarDay)
  return {
    year: dto.year,
    sportCategory: dto.sport_category,
    activeDays: Number(dto.active_days ?? days.length),
    longestStreakDays: Number(dto.longest_streak_days ?? 0),
    currentStreakDays: Number(dto.current_streak_days ?? 0),
    days,
  }
}

function mapRewindSportBreakdown(dto: RewindSportBreakdownDto): RewindSportBreakdown {
  return {
    sportCategory: dto.sport_category,
    activityCount: Number(dto.activity_count ?? 0),
    distanceM: Number(dto.distance_m ?? 0),
    movingTimeS: Number(dto.moving_time_s ?? 0),
    elevationGainM: Number(dto.elevation_gain_m ?? 0),
    stressScore: Number(dto.stress_score ?? 0),
  }
}

function mapRewindHighlight(dto: RewindHighlightDto | null | undefined): RewindHighlight | null {
  if (!dto) return null
  return {
    activityId: dto.activity_id,
    activityDate: dto.activity_date,
    sportCategory: dto.sport_category,
    value: Number(dto.value),
  }
}

function mapRewindMonthlySummary(dto: RewindMonthlySummaryDto): RewindMonthlySummary {
  return {
    month: Number(dto.month),
    activityCount: Number(dto.activity_count ?? 0),
    distanceM: Number(dto.distance_m ?? 0),
    movingTimeS: Number(dto.moving_time_s ?? 0),
    elevationGainM: Number(dto.elevation_gain_m ?? 0),
    stressScore: Number(dto.stress_score ?? 0),
  }
}

export function mapRewind(dto: RewindResponseDto): RewindSummary {
  return {
    year: dto.year,
    totalActivities: Number(dto.total_activities ?? 0),
    totalDistanceM: Number(dto.total_distance_m ?? 0),
    totalMovingTimeS: Number(dto.total_moving_time_s ?? 0),
    totalElevationGainM: Number(dto.total_elevation_gain_m ?? 0),
    totalStressScore: Number(dto.total_stress_score ?? 0),
    activeDays: Number(dto.active_days ?? 0),
    longestStreakDays: Number(dto.longest_streak_days ?? 0),
    mostActiveMonth: dto.most_active_month ?? null,
    bySport: (dto.by_sport ?? []).map(mapRewindSportBreakdown),
    monthly: (dto.monthly ?? []).map(mapRewindMonthlySummary).sort((a, b) => a.month - b.month),
    longestDistanceActivity: mapRewindHighlight(dto.longest_distance_activity),
    biggestClimbActivity: mapRewindHighlight(dto.biggest_climb_activity),
    hardestEffortActivity: mapRewindHighlight(dto.hardest_effort_activity),
    peakCtl: Number(dto.peak_ctl ?? 0),
    eddingtonRunKm: Number(dto.eddington_run_km ?? 0),
    eddingtonRideKm: Number(dto.eddington_ride_km ?? 0),
    personalRecordsCount: Number(dto.personal_records_count ?? 0),
  }
}

/* -------------------------------------------------------------------------- */
/* API Calls                                                                  */
/* -------------------------------------------------------------------------- */

export async function fetchActivityAnalytics(
  activityId: string,
): Promise<ActivityAnalytics | null> {
  try {
    const dto = await apiFetch<ActivityAnalyticsDto>(`/analytics/activities/${activityId}`)
    return mapActivityAnalytics(dto)
  } catch (error) {
    if (isProblem(error, 'not-found') || (error instanceof HttpError && error.status === 404)) {
      return null
    }
    throw error
  }
}

export async function fetchFitnessTrend(params: {
  timeframe: FitnessTimeframe
  sport: SportFilter
}): Promise<FitnessTrendSummary> {
  const qs = buildQuery({
    days: timeframeToDays(params.timeframe),
    sport_category: params.sport,
  })
  const dto = await apiFetch<FitnessTrendResponseDto>(`/analytics/fitness-trend${qs}`)
  return mapFitnessTrend(dto)
}

export async function fetchAthleteSettings(): Promise<AthleteSetting[]> {
  const dtos = await fetchAllPages<AthleteSettingDto>('/analytics/athlete-settings')
  return dtos.map(mapAthleteSetting).sort((a, b) => b.effectiveFrom.localeCompare(a.effectiveFrom))
}

export async function createAthleteSetting(input: AthleteSettingInput): Promise<AthleteSetting> {
  const dto = await apiFetch<AthleteSettingDto>('/analytics/athlete-settings', {
    method: 'POST',
    body: JSON.stringify(toAthleteSettingWire(input)),
  })
  return mapAthleteSetting(dto)
}

export async function updateAthleteSetting(
  id: string,
  input: AthleteSettingInput,
  version: number,
): Promise<AthleteSetting> {
  const dto = await apiFetch<AthleteSettingDto>(`/analytics/athlete-settings/${id}`, {
    method: 'PUT',
    headers: ifMatchHeaders(version),
    body: JSON.stringify(toAthleteSettingWire(input)),
  })
  return mapAthleteSetting(dto)
}

export async function deleteAthleteSetting(id: string): Promise<void> {
  await apiFetch(`/analytics/athlete-settings/${id}`, {
    method: 'DELETE',
    responseType: 'void',
  })
}

export async function recomputeAnalytics(): Promise<RecomputeResult> {
  const dto = await apiFetch<RecomputeResultDto>('/analytics/recompute', {
    method: 'POST',
    timeoutMs: 120_000,
  })
  return mapRecomputeResult(dto)
}

export async function fetchZoneDistribution(params: {
  metric: ZoneMetric
  timeframe: ZoneTimeframe
  sport: SportFilter
}): Promise<ZoneDistribution> {
  const qs = buildQuery({
    days: timeframeToDays(params.timeframe),
    metric: params.metric,
    sport_category: params.sport,
  })
  const dto = await apiFetch<ZoneDistributionDto>(`/analytics/zones${qs}`)
  return mapZoneDistribution(dto)
}

export async function fetchYearProgressions(params: {
  metric: ProgressionMetric
  sport: SportFilter
}): Promise<YearProgressions> {
  const qs = buildQuery({
    metric: params.metric,
    sport_category: params.sport,
  })
  const dto = await apiFetch<YearProgressionsResponseDto>(`/analytics/year-progressions${qs}`)
  return mapYearProgressions(dto)
}

export async function fetchBestEfforts(params: { sport: SportFilter }): Promise<BestEfforts> {
  const qs = buildQuery({
    sport_category: params.sport,
  })
  const dto = await apiFetch<BestEffortsResponseDto>(`/analytics/best-efforts${qs}`)
  return mapBestEfforts(dto)
}

export async function fetchHeatmap(params: {
  sport: SportFilter
  startDate: string
  endDate: string
}): Promise<HeatmapData> {
  const qs = buildQuery({
    sport_category: params.sport,
    start_date: params.startDate || undefined,
    end_date: params.endDate || undefined,
  })
  const dto = await apiFetch<HeatmapResponseDto>(`/analytics/heatmap${qs}`)
  return mapHeatmap(dto)
}

export async function fetchSegments(): Promise<PrivateSegment[]> {
  const dtos = await fetchAllPages<PrivateSegmentDto>('/analytics/segments')
  return dtos.map(mapPrivateSegment)
}

export async function createSegment(input: CreateSegmentInput): Promise<PrivateSegment> {
  const payload: PrivateSegmentCreateDto = {
    activity_id: input.activityId.trim(),
    name: input.name.trim(),
    description: input.description,
    start_index: Math.round(input.startIndex),
    end_index: Math.round(input.endIndex),
  }
  const dto = await apiFetch<PrivateSegmentDto>('/analytics/segments', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return mapPrivateSegment(dto)
}

export async function deleteSegment(id: string): Promise<void> {
  await apiFetch(`/analytics/segments/${id}`, {
    method: 'DELETE',
    responseType: 'void',
  })
}

export async function rematchSegment(id: string): Promise<SegmentRematchResult> {
  const dto = await apiFetch<SegmentRematchResultDto>(`/analytics/segments/${id}/rematch`, {
    method: 'POST',
    timeoutMs: 60_000,
  })
  return mapSegmentRematchResult(dto)
}

export async function fetchSegmentEfforts(id: string): Promise<SegmentEffort[]> {
  const dtos = await fetchAllPages<SegmentEffortDto>(`/analytics/segments/${id}/efforts`)
  return mapSegmentEfforts(dtos)
}

export async function fetchEddington(params: { sport: SportFilter }): Promise<EddingtonSummary> {
  const qs = buildQuery({
    sport_category: params.sport,
  })
  const dto = await apiFetch<EddingtonResponseDto>(`/analytics/eddington${qs}`)
  return mapEddington(dto)
}

export async function fetchCalendar(params: {
  year: number
  sport: SportFilter
}): Promise<CalendarSummary> {
  const qs = buildQuery({
    year: params.year,
    sport_category: params.sport,
  })
  const dto = await apiFetch<CalendarResponseDto>(`/analytics/calendar${qs}`)
  return mapCalendar(dto)
}

export async function fetchRewind(params: { year: number }): Promise<RewindSummary> {
  const qs = buildQuery({ year: params.year })
  const dto = await apiFetch<RewindResponseDto>(`/analytics/rewind${qs}`)
  return mapRewind(dto)
}
