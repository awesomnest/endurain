<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink } from 'vue-router'
import { ExternalLink, Flame, Sparkles } from '@lucide/vue'
import type { ChartConfiguration } from 'chart.js'

import type { SportFilter } from '@/features/analytics/types'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { LoadingState } from '@/components/ui/loading-state'
import { MetricPill } from '@/components/ui/metric-pill'
import { Select } from '@/components/ui/select'
import AnalyticsChartCanvas from '@/features/analytics/components/AnalyticsChartCanvas.vue'
import CalendarHeatmapGrid from '@/features/analytics/components/CalendarHeatmapGrid.vue'
import {
  useCalendarQuery,
  useEddingtonQuery,
  useRewindQuery,
} from '@/features/analytics/composables/useAnalytics'
import { useTheme } from '@/composables/useTheme'
import { formatDistanceKm, formatDurationCompact } from '@/features/analytics/utils/formatters'
import { themeColor } from '@/lib/themeColor'
import { formatMediumDate } from '@/utils/datetime'
import { formatFixed, formatNumber } from '@/utils/formatNumber'

const { t, locale } = useI18n()
const { theme } = useTheme()

const MONTH_SHORT_LABELS = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
] as const

const currentYear = new Date().getFullYear()
const availableYears = Array.from({ length: 6 }, (_, idx) => currentYear - idx)

const selectedYear = ref<number>(currentYear)
const sport = ref<SportFilter>('all')

const rewindQuery = useRewindQuery(selectedYear)
const eddingtonQuery = useEddingtonQuery(sport)
const calendarQuery = useCalendarQuery(selectedYear, sport)

const rewind = computed(() => rewindQuery.data.value ?? null)
const eddington = computed(() => eddingtonQuery.data.value ?? null)
const calendar = computed(() => calendarQuery.data.value ?? null)

const mostActiveMonthLabel = computed(() => {
  const month = rewind.value?.mostActiveMonth
  if (!month || month < 1 || month > 12) return null
  return MONTH_SHORT_LABELS[month - 1] ?? String(month)
})

const monthlyChartConfig = computed<ChartConfiguration>(() => {
  void theme.value
  const monthly = rewind.value?.monthly ?? []
  const byMonth = new Map(monthly.map((row) => [row.month, row]))
  const brand = themeColor('--color-brand')
  const pink = themeColor('--color-brand-pink')

  const distancesKm = MONTH_SHORT_LABELS.map((_, idx) => {
    const row = byMonth.get(idx + 1)
    return Number(((row?.distanceM ?? 0) / 1000).toFixed(1))
  })
  const counts = MONTH_SHORT_LABELS.map((_, idx) => byMonth.get(idx + 1)?.activityCount ?? 0)

  return {
    type: 'bar',
    data: {
      labels: [...MONTH_SHORT_LABELS],
      datasets: [
        {
          type: 'bar',
          label: t('analytics.common.distance'),
          data: distancesKm,
          backgroundColor: brand,
          borderRadius: 4,
          yAxisID: 'y',
        },
        {
          type: 'line',
          label: t('analytics.common.activities'),
          data: counts,
          borderColor: pink,
          backgroundColor: pink,
          borderWidth: 2,
          pointRadius: 3,
          tension: 0.25,
          yAxisID: 'y1',
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: true, position: 'top' },
      },
      scales: {
        y: {
          beginAtZero: true,
          title: { display: true, text: 'km' },
        },
        y1: {
          beginAtZero: true,
          position: 'right',
          grid: { drawOnChartArea: false },
          ticks: { precision: 0 },
          title: { display: true, text: t('analytics.common.activities') },
        },
      },
    },
  }
})

const sportChartConfig = computed<ChartConfiguration>(() => {
  void theme.value
  const breakdown = rewind.value?.bySport ?? []
  const brand = themeColor('--color-brand')

  return {
    type: 'bar',
    data: {
      labels: breakdown.map((row) => row.sportCategory),
      datasets: [
        {
          label: t('analytics.common.distance'),
          data: breakdown.map((row) => Number((row.distanceM / 1000).toFixed(1))),
          backgroundColor: brand,
          borderRadius: 4,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      plugins: {
        legend: { display: false },
      },
      scales: {
        y: {
          title: { display: true, text: 'km' },
        },
      },
    },
  }
})

const eddingtonChartConfig = computed<ChartConfiguration>(() => {
  void theme.value
  const ed = eddington.value
  if (!ed) {
    return { type: 'bar', data: { labels: [], datasets: [] } }
  }
  const brand = themeColor('--color-brand')
  const info = themeColor('--color-info')
  const eVal = ed.eddingtonNumber

  return {
    type: 'bar',
    data: {
      labels: ed.histogram.map((bar) => `${bar.distanceKm} km`),
      datasets: [
        {
          label: t('analytics.rewind.eddingtonDaysUnit'),
          data: ed.histogram.map((bar) => bar.daysCompleted),
          backgroundColor: ed.histogram.map((bar) =>
            bar.distanceKm <= eVal ? brand : `${info}99`,
          ),
          borderRadius: 3,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      plugins: {
        legend: { display: false },
      },
      scales: {
        x: { ticks: { maxTicksLimit: 12 } },
      },
    },
  }
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- Header + Year/Sport selectors -->
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="flex flex-col gap-0.5">
        <h2 class="text-card-heading">{{ t('analytics.rewind.title') }}</h2>
        <p class="text-body">{{ t('analytics.rewind.subtitle') }}</p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <Select v-model="selectedYear" class="w-28" :aria-label="t('analytics.rewind.yearLabel')">
          <option v-for="yr in availableYears" :key="yr" :value="yr">
            {{ yr }}
          </option>
        </Select>

        <Select v-model="sport" class="w-32" :aria-label="t('analytics.common.allSports')">
          <option value="all">{{ t('analytics.common.allSports') }}</option>
          <option value="run">{{ t('analytics.common.run') }}</option>
          <option value="ride">{{ t('analytics.common.ride') }}</option>
        </Select>
      </div>
    </div>

    <!-- Year in Review / Rewind section -->
    <Card v-if="rewindQuery.isPending.value">
      <LoadingState :label="t('analytics.common.loading')" />
    </Card>

    <Card v-else-if="rewindQuery.isError.value">
      <ErrorState
        :title="t('analytics.common.loadErrorTitle')"
        :description="t('analytics.common.loadErrorDescription')"
      >
        <template #action>
          <Button variant="outline" @click="() => rewindQuery.refetch()">
            {{ t('analytics.common.retry') }}
          </Button>
        </template>
      </ErrorState>
    </Card>

    <template v-else-if="rewind">
      <Card v-if="rewind.totalActivities === 0">
        <EmptyState
          :title="t('analytics.rewind.emptyTitle', { year: selectedYear })"
          :description="t('analytics.rewind.emptyDescription', { year: selectedYear })"
        >
          <template #icon>
            <Sparkles class="size-8" aria-hidden="true" />
          </template>
        </EmptyState>
      </Card>

      <template v-else>
        <!-- Annual Totals -->
        <div class="grid grid-cols-2 gap-3 lg:grid-cols-5">
          <Card>
            <MetricPill
              :label="t('analytics.rewind.totalActivities')"
              :value="formatNumber(rewind.totalActivities)"
              accent="brand"
            />
          </Card>
          <Card>
            <MetricPill
              :label="t('analytics.rewind.totalDistance')"
              :value="formatDistanceKm(rewind.totalDistanceM, 1)"
              unit="km"
              accent="info"
            />
          </Card>
          <Card>
            <MetricPill
              :label="t('analytics.rewind.totalTime')"
              :value="formatDurationCompact(rewind.totalMovingTimeS)"
            />
          </Card>
          <Card>
            <MetricPill
              :label="t('analytics.rewind.totalElevation')"
              :value="formatNumber(Math.round(rewind.totalElevationGainM))"
              unit="m"
              accent="effort"
            />
          </Card>
          <Card>
            <MetricPill
              :label="t('analytics.rewind.totalStressScore')"
              :value="formatNumber(Math.round(rewind.totalStressScore))"
              accent="hr"
            />
          </Card>
        </div>

        <!-- Secondary Rewind Stats -->
        <div class="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <Card>
            <MetricPill
              :label="t('analytics.rewind.peakCtl')"
              :value="formatFixed(rewind.peakCtl, 1)"
              accent="info"
            />
          </Card>
          <Card>
            <MetricPill
              :label="t('analytics.rewind.personalRecords')"
              :value="formatNumber(rewind.personalRecordsCount)"
              accent="brand"
            />
          </Card>
          <Card v-if="mostActiveMonthLabel">
            <MetricPill
              :label="t('analytics.rewind.mostActiveMonth')"
              :value="mostActiveMonthLabel"
              accent="effort"
            />
          </Card>
        </div>

        <!-- Monthly Distance & Activity Chart (Jan-Dec) -->
        <Card v-if="rewind.monthly.length > 0" class="flex flex-col gap-3">
          <h3 class="text-section-heading">{{ t('analytics.rewind.monthlyTitle') }}</h3>
          <AnalyticsChartCanvas
            :config="monthlyChartConfig"
            :label="t('analytics.rewind.monthlyTitle')"
            height-class="h-64"
          />
        </Card>

        <!-- By Sport Chart + Highlights -->
        <div class="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_18rem]">
          <Card v-if="rewind.bySport.length > 0" class="flex flex-col gap-3">
            <h3 class="text-section-heading">{{ t('analytics.rewind.sportBreakdownTitle') }}</h3>
            <AnalyticsChartCanvas
              :config="sportChartConfig"
              :label="t('analytics.rewind.sportBreakdownTitle')"
              height-class="h-64"
            />
          </Card>

          <Card class="flex flex-col gap-4">
            <h3 class="text-section-heading">{{ t('analytics.rewind.highlightsTitle') }}</h3>

            <div v-if="rewind.longestDistanceActivity" class="flex flex-col gap-0.5">
              <p class="text-caption">{{ t('analytics.rewind.longestActivity') }}</p>
              <RouterLink
                :to="{
                  name: 'activity',
                  params: { id: rewind.longestDistanceActivity.activityId },
                }"
                class="inline-flex items-center gap-1 text-item-title hover:text-brand-mid hover:underline dark:hover:text-brand-dark-foreground"
              >
                <span class="truncate">
                  {{ formatDistanceKm(rewind.longestDistanceActivity.value, 1) }} km
                </span>
                <ExternalLink class="size-3.5 shrink-0 opacity-70" aria-hidden="true" />
              </RouterLink>
              <p class="text-hint">
                {{
                  formatMediumDate(rewind.longestDistanceActivity.activityDate, locale, 'UTC') ||
                  rewind.longestDistanceActivity.activityDate
                }}
              </p>
            </div>

            <div v-if="rewind.biggestClimbActivity" class="flex flex-col gap-0.5">
              <p class="text-caption">{{ t('analytics.rewind.biggestClimb') }}</p>
              <RouterLink
                :to="{
                  name: 'activity',
                  params: { id: rewind.biggestClimbActivity.activityId },
                }"
                class="inline-flex items-center gap-1 text-item-title hover:text-brand-mid hover:underline dark:hover:text-brand-dark-foreground"
              >
                <span class="truncate">
                  {{ formatNumber(Math.round(rewind.biggestClimbActivity.value)) }} m
                </span>
                <ExternalLink class="size-3.5 shrink-0 opacity-70" aria-hidden="true" />
              </RouterLink>
              <p class="text-hint">
                {{
                  formatMediumDate(rewind.biggestClimbActivity.activityDate, locale, 'UTC') ||
                  rewind.biggestClimbActivity.activityDate
                }}
              </p>
            </div>

            <div v-if="rewind.hardestEffortActivity" class="flex flex-col gap-0.5">
              <p class="text-caption">{{ t('analytics.rewind.hardestEffort') }}</p>
              <RouterLink
                :to="{
                  name: 'activity',
                  params: { id: rewind.hardestEffortActivity.activityId },
                }"
                class="inline-flex items-center gap-1 text-item-title hover:text-brand-mid hover:underline dark:hover:text-brand-dark-foreground"
              >
                <span class="truncate">
                  {{ formatFixed(rewind.hardestEffortActivity.value, 1) }}
                </span>
                <ExternalLink class="size-3.5 shrink-0 opacity-70" aria-hidden="true" />
              </RouterLink>
              <p class="text-hint">
                {{
                  formatMediumDate(rewind.hardestEffortActivity.activityDate, locale, 'UTC') ||
                  rewind.hardestEffortActivity.activityDate
                }}
              </p>
            </div>

            <div
              v-if="rewind.bySport.length > 0"
              class="flex flex-col gap-2 border-t border-border pt-3"
            >
              <p class="text-caption">{{ t('analytics.rewind.sportBreakdownTitle') }}</p>
              <div
                v-for="row in rewind.bySport"
                :key="row.sportCategory"
                class="flex items-center justify-between text-sm"
              >
                <span class="font-medium capitalize text-foreground">{{ row.sportCategory }}</span>
                <span class="text-hint">
                  {{ formatNumber(row.activityCount) }} ·
                  {{ formatDistanceKm(row.distanceM, 0) }} km
                </span>
              </div>
            </div>
          </Card>
        </div>
      </template>
    </template>

    <!-- Eddington Number Card -->
    <Card class="flex flex-col gap-4">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div class="flex flex-col gap-0.5">
          <h3 class="text-section-heading">{{ t('analytics.rewind.eddingtonTitle') }}</h3>
          <p class="text-hint">
            {{
              t('analytics.rewind.eddingtonSubtitle', {
                unit: 'km',
              })
            }}
          </p>
        </div>
      </div>

      <LoadingState v-if="eddingtonQuery.isPending.value" :label="t('analytics.common.loading')" />

      <ErrorState
        v-else-if="eddingtonQuery.isError.value"
        :title="t('analytics.common.loadErrorTitle')"
        :description="t('analytics.common.loadErrorDescription')"
      >
        <template #action>
          <Button variant="outline" @click="() => eddingtonQuery.refetch()">
            {{ t('analytics.common.retry') }}
          </Button>
        </template>
      </ErrorState>

      <template v-else-if="eddington">
        <div class="flex flex-wrap gap-6">
          <MetricPill
            :label="t('analytics.rewind.eddingtonValue')"
            :value="`E = ${formatNumber(eddington.eddingtonNumber)}`"
            unit="km"
            accent="brand"
          />
          <MetricPill
            :label="
              t('analytics.rewind.eddingtonNext', {
                target: eddington.nextTarget,
                unit: 'km',
              })
            "
            :value="formatNumber(eddington.daysNeededForNext)"
            :unit="t('analytics.rewind.eddingtonDaysUnit')"
            accent="info"
          />
        </div>

        <AnalyticsChartCanvas
          v-if="eddington.histogram.length > 0"
          :config="eddingtonChartConfig"
          :label="t('analytics.rewind.eddingtonTitle')"
          height-class="h-60"
        />
      </template>
    </Card>

    <!-- Activity Calendar Heatmap & Streaks -->
    <Card class="flex flex-col gap-4">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-2">
          <Flame class="size-5 text-effort" aria-hidden="true" />
          <h3 class="text-section-heading">{{ t('analytics.rewind.calendarTitle') }}</h3>
        </div>
      </div>

      <LoadingState v-if="calendarQuery.isPending.value" :label="t('analytics.common.loading')" />

      <ErrorState
        v-else-if="calendarQuery.isError.value"
        :title="t('analytics.common.loadErrorTitle')"
        :description="t('analytics.common.loadErrorDescription')"
      >
        <template #action>
          <Button variant="outline" @click="() => calendarQuery.refetch()">
            {{ t('analytics.common.retry') }}
          </Button>
        </template>
      </ErrorState>

      <template v-else-if="calendar">
        <div class="flex flex-wrap gap-6">
          <MetricPill
            :label="t('analytics.rewind.currentStreak')"
            :value="formatNumber(calendar.currentStreakDays)"
            :unit="t('analytics.rewind.daysSuffix')"
            accent="effort"
          />
          <MetricPill
            :label="t('analytics.rewind.longestStreak')"
            :value="formatNumber(calendar.longestStreakDays)"
            :unit="t('analytics.rewind.daysSuffix')"
            accent="brand"
          />
          <MetricPill
            :label="t('analytics.rewind.activeDays')"
            :value="formatNumber(calendar.activeDays)"
            :unit="t('analytics.rewind.daysSuffix')"
            accent="info"
          />
        </div>

        <CalendarHeatmapGrid :year="selectedYear" :days="calendar.days" />
      </template>
    </Card>
  </div>
</template>
