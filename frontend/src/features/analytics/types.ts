/**
 * Domain types and wire DTO shapes for the Analytics feature (Elevate / Strava style).
 * Wire DTOs match `backend/app/modules/analytics/schema.py` 1:1 (snake_case, UUID strings);
 * domain models use strict camelCase.
 */

export type SportCategory = 'run' | 'ride' | 'swim' | 'walk' | 'other'
export type SportFilter = 'all' | SportCategory
export type FitnessTimeframe = '30d' | '90d' | '180d' | '365d' | 'all'
export type ZoneMetric = 'hr' | 'power' | 'pace'
export type ZoneTimeframe = '30d' | '90d' | '365d'
export type ProgressionMetric =
  | 'distance'
  | 'time'
  | 'elapsed_time'
  | 'elevation'
  | 'elevation_loss'
  | 'count'
  | 'stress'
  | 'calories'
export type FormZone = 'overload' | 'optimal' | 'neutral' | 'fresh' | 'transition'
export type StressSource = 'power' | 'hr' | 'pace' | 'duration'

/* -------------------------------------------------------------------------- */
/* Single Activity Analytics                                                  */
/* -------------------------------------------------------------------------- */

export interface ActivityAnalyticsDto {
  id: string
  activity_id: string
  user_id?: string
  activity_date: string
  activity_type: string
  sport_category: SportCategory
  distance_m: number
  moving_time_s: number
  elapsed_time_s?: number
  elevation_gain_m: number
  elevation_loss_m?: number
  calories?: number
  trimp?: number | null
  hrss?: number | null
  pss?: number | null
  rtss?: number | null
  stress_score: number
  stress_source: StressSource
  intensity_factor?: number | null
  hr_zones_seconds?: number[] | null
  power_zones_seconds?: number[] | null
  pace_zones_seconds?: number[] | null
  simplified_polyline?: string | null
  min_lat?: number | null
  max_lat?: number | null
  min_lon?: number | null
  max_lon?: number | null
  computed_at: string
}

export interface ActivityAnalytics {
  id: string
  activityId: string
  activityDate: string
  activityType: string
  sportCategory: SportCategory
  distanceM: number
  movingTimeS: number
  elapsedTimeS: number
  elevationGainM: number
  elevationLossM: number
  calories: number
  trimp: number | null
  hrss: number | null
  pss: number | null
  rtss: number | null
  stressScore: number
  stressSource: StressSource
  intensityFactor: number | null
  hrZonesSeconds: number[] | null
  powerZonesSeconds: number[] | null
  paceZonesSeconds: number[] | null
  simplifiedPolyline: string | null
  computedAt: string
}

/* -------------------------------------------------------------------------- */
/* Fitness Trend (PMC: CTL / ATL / TSB)                                       */
/* -------------------------------------------------------------------------- */

export interface FitnessTrendPointDto {
  date: string
  stress_score: number
  ctl: number
  atl: number
  tsb: number
  form_zone: FormZone
}

export interface FitnessTrendResponseDto {
  start_date: string
  end_date: string
  sport_category: SportFilter
  current_ctl: number
  current_atl: number
  current_tsb: number
  current_form_zone: FormZone
  points: FitnessTrendPointDto[]
}

export interface FitnessTrendPoint {
  date: string
  stressScore: number
  ctl: number
  atl: number
  tsb: number
  formZone: FormZone
}

export interface FitnessTrendSummary {
  startDate: string
  endDate: string
  sportCategory: SportFilter
  currentCtl: number
  currentAtl: number
  currentTsb: number
  currentFormZone: FormZone
  points: FitnessTrendPoint[]
}

/* -------------------------------------------------------------------------- */
/* Dated Athlete Settings                                                     */
/* -------------------------------------------------------------------------- */

export interface ZoneBound {
  name?: string | null
  min?: number | null
  max?: number | null
}

export interface AthleteSettingDto {
  id: string
  user_id?: string
  effective_from: string
  max_hr: number
  resting_hr: number
  lthr?: number | null
  ftp_watts?: number | null
  running_threshold_pace_sec_km?: number | null
  weight_kg?: number | null
  hr_zones_json?: ZoneBound[] | null
  power_zones_json?: ZoneBound[] | null
  pace_zones_json?: ZoneBound[] | null
  version: number
}

export interface AthleteSettingWireDto {
  effective_from: string
  max_hr: number
  resting_hr: number
  lthr: number | null
  ftp_watts: number | null
  running_threshold_pace_sec_km: number | null
  weight_kg: number | null
  hr_zones_json: ZoneBound[] | null
  power_zones_json: ZoneBound[] | null
  pace_zones_json: ZoneBound[] | null
}

export interface AthleteSetting {
  id: string
  effectiveFrom: string
  maxHr: number
  restingHr: number
  lthr: number | null
  ftpWatts: number | null
  runningThresholdPaceSecKm: number | null
  weightKg: number | null
  hrZonesJson: ZoneBound[] | null
  powerZonesJson: ZoneBound[] | null
  paceZonesJson: ZoneBound[] | null
  version: number
}

export interface AthleteSettingInput {
  effectiveFrom: string
  maxHr: number
  restingHr: number
  lthr: number | null
  ftpWatts: number | null
  runningThresholdPaceSecKm: number | null
  weightKg: number | null
  hrZonesJson?: ZoneBound[] | null
  powerZonesJson?: ZoneBound[] | null
  paceZonesJson?: ZoneBound[] | null
}

export interface RecomputeResultDto {
  activities_processed: number
  segments_matched: number
}

export interface RecomputeResult {
  activitiesProcessed: number
  segmentsMatched: number
}

/* -------------------------------------------------------------------------- */
/* Training Zones                                                             */
/* -------------------------------------------------------------------------- */

export interface ZoneBucketDto {
  zone: number
  label: string
  min_value?: number | null
  max_value?: number | null
  seconds: number
  percentage: number
}

export interface WeeklyZoneBucketDto {
  week_start: string
  zones: Record<string, number>
  total_seconds?: number
}

export interface ZoneDistributionDto {
  metric: ZoneMetric
  sport_category: SportFilter
  days: number
  total_seconds: number
  zones: ZoneBucketDto[]
  weekly?: WeeklyZoneBucketDto[]
}

export interface ZoneBucket {
  zone: number
  label: string
  minValue: number | null
  maxValue: number | null
  seconds: number
  percentage: number
}

export interface WeeklyZoneBucket {
  weekStart: string
  zones: Record<string, number>
  totalSeconds: number
}

export interface ZoneDistribution {
  metric: ZoneMetric
  sportCategory: SportFilter
  days: number
  totalSeconds: number
  zones: ZoneBucket[]
  weekly: WeeklyZoneBucket[]
}

/* -------------------------------------------------------------------------- */
/* Year Progressions & Best Efforts                                           */
/* -------------------------------------------------------------------------- */

export interface YearProgressionPointDto {
  day_of_year: number
  cumulative_value: number
}

export interface YearProgressionSeriesDto {
  year: number
  total_value: number
  points: YearProgressionPointDto[]
}

export interface YearProgressionsResponseDto {
  metric: ProgressionMetric
  sport_category: SportFilter
  years: YearProgressionSeriesDto[]
}

export interface YearProgressionPoint {
  dayOfYear: number
  cumulativeValue: number
}

export interface YearProgressionSeries {
  year: number
  totalValue: number
  points: YearProgressionPoint[]
}

export interface YearProgressions {
  metric: ProgressionMetric
  sportCategory: SportFilter
  years: YearProgressionSeries[]
}

export type BestEffortCategory = 'run' | 'ride' | 'power'

export interface BestEffortReadDto {
  id: string
  activity_id: string
  user_id?: string
  sport_category: SportCategory
  effort_key: string
  elapsed_seconds: number
  average_power?: number | null
  distance_m: number
  achieved_at: string
}

export interface BestEffortRecordDto {
  sport_category: SportCategory
  effort_key: string
  best: BestEffortReadDto
  history: BestEffortReadDto[]
}

export interface BestEffortsResponseDto {
  sport_category: SportFilter
  records: BestEffortRecordDto[]
}

export interface BestEffortEntry {
  id: string
  activityId: string
  sportCategory: SportCategory
  effortKey: string
  elapsedSeconds: number
  averagePower: number | null
  distanceM: number
  achievedAt: string
}

export interface BestEffort {
  id: string
  category: BestEffortCategory
  effortKey: string
  label: string
  elapsedSeconds: number
  averagePower: number | null
  distanceM: number
  value: number
  unit: string
  activityId: string
  achievedAt: string
  sportCategory: SportCategory
  history: BestEffortEntry[]
}

export interface BestEfforts {
  runDistances: BestEffort[]
  rideDistances: BestEffort[]
  powerPeaks: BestEffort[]
}

/* -------------------------------------------------------------------------- */
/* Route Heatmap                                                              */
/* -------------------------------------------------------------------------- */

export interface HeatmapTrackDto {
  activity_id: string
  activity_date: string
  sport_category: SportCategory
  polyline: string
  min_lat: number
  max_lat: number
  min_lon: number
  max_lon: number
}

export interface HeatmapResponseDto {
  sport_category: SportFilter
  track_count: number
  tracks: HeatmapTrackDto[]
}

export interface HeatmapTrack {
  activityId: string
  activityDate: string
  sportCategory: SportCategory
  polyline: string
  minLat: number
  maxLat: number
  minLon: number
  maxLon: number
}

export interface HeatmapData {
  sportCategory: SportFilter
  trackCount: number
  tracks: HeatmapTrack[]
}

/* -------------------------------------------------------------------------- */
/* Private Segments                                                           */
/* -------------------------------------------------------------------------- */

export interface PrivateSegmentCreateDto {
  activity_id: string
  name: string
  description: string | null
  start_index: number
  end_index: number
}

export interface PrivateSegmentDto {
  id: string
  user_id?: string
  name: string
  description?: string | null
  sport_category: SportCategory
  source_activity_id?: string | null
  distance_m: number
  elevation_gain_m: number
  polyline: string
  start_lat: number
  start_lon: number
  end_lat: number
  end_lon: number
  min_lat: number
  max_lat: number
  min_lon: number
  max_lon: number
  created_at: string
  version: number
}

export interface PrivateSegment {
  id: string
  name: string
  description: string | null
  sportCategory: SportCategory
  sourceActivityId: string | null
  distanceM: number
  elevationGainM: number
  polyline: string
  startLat: number
  startLon: number
  endLat: number
  endLon: number
  minLat: number
  maxLat: number
  minLon: number
  maxLon: number
  createdAt: string
  version: number
}

export interface SegmentEffortDto {
  id: string
  segment_id: string
  activity_id: string
  user_id?: string
  elapsed_seconds: number
  moving_seconds: number
  average_hr?: number | null
  average_power?: number | null
  average_speed?: number | null
  achieved_at: string
}

export interface SegmentEffort {
  id: string
  segmentId: string
  activityId: string
  elapsedSeconds: number
  movingSeconds: number
  averageHr: number | null
  averagePower: number | null
  averageSpeed: number | null
  achievedAt: string
  rank: number
  isPr: boolean
}

export interface CreateSegmentInput {
  activityId: string
  name: string
  description: string | null
  startIndex: number
  endIndex: number
}

export interface SegmentRematchResultDto {
  segment_id: string
  efforts_matched: number
}

export interface SegmentRematchResult {
  segmentId: string
  effortsMatched: number
}

/* -------------------------------------------------------------------------- */
/* Rewind, Eddington & Calendar                                               */
/* -------------------------------------------------------------------------- */

export interface EddingtonHistogramBinDto {
  distance_km: number
  days_completed: number
  days_needed: number
}

export interface EddingtonResponseDto {
  sport_category: SportFilter
  eddington_number: number
  days_needed_for_next: number
  total_active_days: number
  histogram: EddingtonHistogramBinDto[]
}

export interface EddingtonHistogramBin {
  distanceKm: number
  daysCompleted: number
  daysNeeded: number
}

export interface EddingtonSummary {
  sportCategory: SportFilter
  eddingtonNumber: number
  daysNeededForNext: number
  totalActiveDays: number
  nextTarget: number
  histogram: EddingtonHistogramBin[]
}

export interface CalendarDayDto {
  date: string
  activity_count: number
  distance_m: number
  moving_time_s: number
  elevation_gain_m: number
  stress_score: number
  sports: SportCategory[]
}

export interface CalendarResponseDto {
  year: number
  sport_category: SportFilter
  active_days: number
  longest_streak_days: number
  current_streak_days: number
  days: CalendarDayDto[]
}

export interface CalendarDay {
  date: string
  activityCount: number
  distanceM: number
  movingTimeS: number
  elevationGainM: number
  stressScore: number
  sports: SportCategory[]
  level: 0 | 1 | 2 | 3 | 4
}

export interface CalendarSummary {
  year: number
  sportCategory: SportFilter
  activeDays: number
  longestStreakDays: number
  currentStreakDays: number
  days: CalendarDay[]
}

export interface RewindSportBreakdownDto {
  sport_category: SportCategory
  activity_count: number
  distance_m: number
  moving_time_s: number
  elevation_gain_m: number
  stress_score: number
}

export interface RewindHighlightDto {
  activity_id: string
  activity_date: string
  sport_category: SportCategory
  value: number
}

export interface RewindMonthlySummaryDto {
  month: number
  activity_count: number
  distance_m: number
  moving_time_s: number
  elevation_gain_m: number
  stress_score: number
}

export interface RewindResponseDto {
  year: number
  total_activities: number
  total_distance_m: number
  total_moving_time_s: number
  total_elevation_gain_m: number
  total_stress_score: number
  active_days: number
  longest_streak_days: number
  most_active_month?: number | null
  by_sport: RewindSportBreakdownDto[]
  monthly?: RewindMonthlySummaryDto[]
  longest_distance_activity?: RewindHighlightDto | null
  biggest_climb_activity?: RewindHighlightDto | null
  hardest_effort_activity?: RewindHighlightDto | null
  peak_ctl: number
  eddington_run_km: number
  eddington_ride_km: number
  personal_records_count: number
}

export interface RewindSportBreakdown {
  sportCategory: SportCategory
  activityCount: number
  distanceM: number
  movingTimeS: number
  elevationGainM: number
  stressScore: number
}

export interface RewindHighlight {
  activityId: string
  activityDate: string
  sportCategory: SportCategory
  value: number
}

export interface RewindMonthlySummary {
  month: number
  activityCount: number
  distanceM: number
  movingTimeS: number
  elevationGainM: number
  stressScore: number
}

export interface RewindSummary {
  year: number
  totalActivities: number
  totalDistanceM: number
  totalMovingTimeS: number
  totalElevationGainM: number
  totalStressScore: number
  activeDays: number
  longestStreakDays: number
  mostActiveMonth: number | null
  bySport: RewindSportBreakdown[]
  monthly: RewindMonthlySummary[]
  longestDistanceActivity: RewindHighlight | null
  biggestClimbActivity: RewindHighlight | null
  hardestEffortActivity: RewindHighlight | null
  peakCtl: number
  eddingtonRunKm: number
  eddingtonRideKm: number
  personalRecordsCount: number
}
