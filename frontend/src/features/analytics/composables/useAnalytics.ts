import { computed, toValue, type MaybeRefOrGetter } from 'vue'
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'

import type {
  AthleteSettingInput,
  CreateSegmentInput,
  FitnessTimeframe,
  ProgressionMetric,
  SportFilter,
  ZoneMetric,
  ZoneTimeframe,
} from '@/features/analytics/types'

import {
  createAthleteSetting,
  createSegment,
  deleteAthleteSetting,
  deleteSegment,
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
  recomputeAnalytics,
  rematchSegment,
  updateAthleteSetting,
} from '@/features/analytics/services/analytics'
import { useAuthStore } from '@/features/auth/stores/auth'

/** Local TanStack Query key factory for the Analytics feature. */
export const analyticsQueryKeys = {
  all: () => ['analytics'] as const,
  activityAnalytics: (activityId: string) => ['analytics', 'activity', activityId] as const,
  fitnessTrend: (timeframe: FitnessTimeframe, sport: SportFilter) =>
    ['analytics', 'fitness-trend', timeframe, sport] as const,
  athleteSettings: () => ['analytics', 'athlete-settings'] as const,
  zones: (metric: ZoneMetric, timeframe: ZoneTimeframe, sport: SportFilter) =>
    ['analytics', 'zones', metric, timeframe, sport] as const,
  yearProgressions: (metric: ProgressionMetric, sport: SportFilter) =>
    ['analytics', 'year-progressions', metric, sport] as const,
  bestEfforts: (sport: SportFilter) => ['analytics', 'best-efforts', sport] as const,
  heatmap: (sport: SportFilter, startDate: string, endDate: string) =>
    ['analytics', 'heatmap', sport, startDate, endDate] as const,
  segments: () => ['analytics', 'segments'] as const,
  segmentEfforts: (segmentId: string) => ['analytics', 'segments', segmentId, 'efforts'] as const,
  eddington: (sport: SportFilter) => ['analytics', 'eddington', sport] as const,
  calendar: (year: number, sport: SportFilter) => ['analytics', 'calendar', year, sport] as const,
  rewind: (year: number) => ['analytics', 'rewind', year] as const,
}

export function useActivityAnalyticsQuery(activityId: MaybeRefOrGetter<string | null>) {
  const auth = useAuthStore()
  const resolvedId = computed(() => toValue(activityId) ?? '')
  return useQuery({
    queryKey: computed(() => analyticsQueryKeys.activityAnalytics(resolvedId.value)),
    queryFn: () => fetchActivityAnalytics(resolvedId.value),
    enabled: computed(() => auth.isAuthenticated && resolvedId.value !== ''),
    staleTime: 5 * 60_000,
  })
}

export function useFitnessTrendQuery(
  timeframe: MaybeRefOrGetter<FitnessTimeframe>,
  sport: MaybeRefOrGetter<SportFilter>,
) {
  return useQuery({
    queryKey: computed(() => analyticsQueryKeys.fitnessTrend(toValue(timeframe), toValue(sport))),
    queryFn: () => fetchFitnessTrend({ timeframe: toValue(timeframe), sport: toValue(sport) }),
  })
}

export function useAthleteSettingsQuery() {
  return useQuery({
    queryKey: analyticsQueryKeys.athleteSettings(),
    queryFn: fetchAthleteSettings,
  })
}

export function useCreateAthleteSettingMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: AthleteSettingInput) => createAthleteSetting(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: analyticsQueryKeys.athleteSettings() })
    },
  })
}

export function useUpdateAthleteSettingMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      id,
      input,
      version,
    }: {
      id: string
      input: AthleteSettingInput
      version: number
    }) => updateAthleteSetting(id, input, version),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: analyticsQueryKeys.athleteSettings() })
    },
  })
}

export function useDeleteAthleteSettingMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => deleteAthleteSetting(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: analyticsQueryKeys.athleteSettings() })
    },
  })
}

export function useRecomputeAnalyticsMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => recomputeAnalytics(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: analyticsQueryKeys.all() })
    },
  })
}

export function useZoneDistributionQuery(
  metric: MaybeRefOrGetter<ZoneMetric>,
  timeframe: MaybeRefOrGetter<ZoneTimeframe>,
  sport: MaybeRefOrGetter<SportFilter>,
) {
  return useQuery({
    queryKey: computed(() =>
      analyticsQueryKeys.zones(toValue(metric), toValue(timeframe), toValue(sport)),
    ),
    queryFn: () =>
      fetchZoneDistribution({
        metric: toValue(metric),
        timeframe: toValue(timeframe),
        sport: toValue(sport),
      }),
  })
}

export function useYearProgressionsQuery(
  metric: MaybeRefOrGetter<ProgressionMetric>,
  sport: MaybeRefOrGetter<SportFilter>,
) {
  return useQuery({
    queryKey: computed(() => analyticsQueryKeys.yearProgressions(toValue(metric), toValue(sport))),
    queryFn: () => fetchYearProgressions({ metric: toValue(metric), sport: toValue(sport) }),
  })
}

export function useBestEffortsQuery(sport: MaybeRefOrGetter<SportFilter>) {
  return useQuery({
    queryKey: computed(() => analyticsQueryKeys.bestEfforts(toValue(sport))),
    queryFn: () => fetchBestEfforts({ sport: toValue(sport) }),
  })
}

export function useHeatmapQuery(
  sport: MaybeRefOrGetter<SportFilter>,
  startDate: MaybeRefOrGetter<string>,
  endDate: MaybeRefOrGetter<string>,
) {
  return useQuery({
    queryKey: computed(() =>
      analyticsQueryKeys.heatmap(toValue(sport), toValue(startDate), toValue(endDate)),
    ),
    queryFn: () =>
      fetchHeatmap({
        sport: toValue(sport),
        startDate: toValue(startDate),
        endDate: toValue(endDate),
      }),
  })
}

export function useSegmentsQuery() {
  return useQuery({
    queryKey: analyticsQueryKeys.segments(),
    queryFn: fetchSegments,
  })
}

export function useSegmentEffortsQuery(segmentId: MaybeRefOrGetter<string | null>) {
  return useQuery({
    queryKey: computed(() => analyticsQueryKeys.segmentEfforts(toValue(segmentId) ?? '')),
    queryFn: () => {
      const id = toValue(segmentId)
      if (id === null) {
        return Promise.resolve([])
      }
      return fetchSegmentEfforts(id)
    },
    enabled: computed(() => toValue(segmentId) !== null),
  })
}

export function useCreateSegmentMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: CreateSegmentInput) => createSegment(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: analyticsQueryKeys.segments() })
    },
  })
}

export function useDeleteSegmentMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => deleteSegment(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: analyticsQueryKeys.segments() })
    },
  })
}

export function useRematchSegmentMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => rematchSegment(id),
    onSuccess: (_result, id) => {
      void queryClient.invalidateQueries({ queryKey: analyticsQueryKeys.segments() })
      void queryClient.invalidateQueries({ queryKey: analyticsQueryKeys.segmentEfforts(id) })
    },
  })
}

export function useEddingtonQuery(sport: MaybeRefOrGetter<SportFilter>) {
  return useQuery({
    queryKey: computed(() => analyticsQueryKeys.eddington(toValue(sport))),
    queryFn: () => fetchEddington({ sport: toValue(sport) }),
  })
}

export function useCalendarQuery(
  year: MaybeRefOrGetter<number>,
  sport: MaybeRefOrGetter<SportFilter>,
) {
  return useQuery({
    queryKey: computed(() => analyticsQueryKeys.calendar(toValue(year), toValue(sport))),
    queryFn: () => fetchCalendar({ year: toValue(year), sport: toValue(sport) }),
  })
}

export function useRewindQuery(year: MaybeRefOrGetter<number>) {
  return useQuery({
    queryKey: computed(() => analyticsQueryKeys.rewind(toValue(year))),
    queryFn: () => fetchRewind({ year: toValue(year) }),
  })
}
