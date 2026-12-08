<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink } from 'vue-router'
import { ExternalLink, Trophy } from '@lucide/vue'
import type { ChartConfiguration } from 'chart.js'

import type { BestEffort, ProgressionMetric, SportFilter } from '@/features/analytics/types'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { LoadingState } from '@/components/ui/loading-state'
import { MetricPill } from '@/components/ui/metric-pill'
import { Select } from '@/components/ui/select'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import AnalyticsChartCanvas from '@/features/analytics/components/AnalyticsChartCanvas.vue'
import {
  useBestEffortsQuery,
  useYearProgressionsQuery,
} from '@/features/analytics/composables/useAnalytics'
import { useTheme } from '@/composables/useTheme'
import { formatDurationClock, formatDurationCompact } from '@/features/analytics/utils/formatters'
import { themeColor } from '@/lib/themeColor'
import { formatMediumDate } from '@/utils/datetime'
import { formatFixed, formatNumber } from '@/utils/formatNumber'

const { t, locale } = useI18n()
const { theme } = useTheme()

const metric = ref<ProgressionMetric>('distance')
const sport = ref<SportFilter>('all')
const activeEffortTab = ref<'run' | 'ride' | 'power'>('run')

const progressionsQuery = useYearProgressionsQuery(metric, sport)
const effortsQuery = useBestEffortsQuery(sport)

const progressions = computed(() => progressionsQuery.data.value ?? null)
const efforts = computed(() => effortsQuery.data.value ?? null)

const yearPalette = computed(() => {
  void theme.value
  return [
    themeColor('--color-brand'),
    themeColor('--color-brand-pink'),
    themeColor('--color-info'),
    themeColor('--color-goal'),
    themeColor('--color-cadence'),
    themeColor('--color-effort'),
  ]
})

/**
 * Formats a 1-based ordinal day of the year (1..366) into a readable short calendar
 * date such as `May 22` using a standard 365-day year (with day 366 clamped to Dec 31).
 */
function formatDayOfYearLabel(dayOfYear: number, activeLocale: string): string {
  const safeDay = Math.max(1, Math.min(366, Math.round(dayOfYear)))
  const utcDate =
    safeDay === 366 ? new Date(Date.UTC(2024, 11, 31)) : new Date(Date.UTC(2025, 0, safeDay))
  return new Intl.DateTimeFormat(activeLocale || 'en', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  }).format(utcDate)
}

function scaleProgressionValue(value: number, activeMetric: ProgressionMetric): number {
  switch (activeMetric) {
    case 'distance':
      return Number((value / 1000).toFixed(2))
    case 'time':
    case 'elapsed_time':
      return Number((value / 3600).toFixed(2))
    default:
      return Number(value.toFixed(1))
  }
}

function formatProgressionTotal(value: number, activeMetric: ProgressionMetric): string {
  switch (activeMetric) {
    case 'distance':
      return `${formatFixed(value / 1000, 1)} km`
    case 'time':
    case 'elapsed_time':
      return formatDurationCompact(value)
    case 'elevation':
    case 'elevation_loss':
      return `${formatNumber(Math.round(value))} m`
    case 'count':
      return formatNumber(Math.round(value))
    case 'stress':
      return `${formatNumber(Math.round(value))} TSS`
    case 'calories':
      return `${formatNumber(Math.round(value))} kcal`
  }
}

function formatScaledTooltipValue(scaledValue: number, activeMetric: ProgressionMetric): string {
  switch (activeMetric) {
    case 'distance':
      return `${formatFixed(scaledValue, 1)} km`
    case 'time':
    case 'elapsed_time':
      return formatDurationCompact(scaledValue * 3600)
    case 'elevation':
    case 'elevation_loss':
      return `${formatNumber(Math.round(scaledValue))} m`
    case 'count':
      return formatNumber(Math.round(scaledValue))
    case 'stress':
      return `${formatNumber(Math.round(scaledValue))} TSS`
    case 'calories':
      return `${formatNumber(Math.round(scaledValue))} kcal`
  }
}

function formatYAxisTick(value: number | string, activeMetric: ProgressionMetric): string {
  const num = Number(value)
  if (!Number.isFinite(num)) return String(value)
  switch (activeMetric) {
    case 'distance':
      return `${formatNumber(num)} km`
    case 'time':
    case 'elapsed_time':
      return `${formatNumber(num)} h`
    case 'elevation':
    case 'elevation_loss':
      return `${formatNumber(num)} m`
    case 'count':
      return formatNumber(num)
    case 'stress':
      return `${formatNumber(num)} TSS`
    case 'calories':
      return `${formatNumber(num)} kcal`
  }
}

function formatEffortResult(effort: BestEffort): string {
  if (effort.category === 'power') {
    return `${formatNumber(Math.round(effort.value))} ${effort.unit}`
  }
  return formatDurationClock(effort.elapsedSeconds)
}

const progressionChartConfig = computed<ChartConfiguration>(() => {
  const activeMetric = progressions.value?.metric ?? metric.value
  const activeLocale = locale.value
  const series = progressions.value?.years ?? []
  const maxDay = Math.max(365, ...series.flatMap((yr) => yr.points.map((pt) => pt.dayOfYear)))
  const dateLabels = Array.from({ length: maxDay }, (_, i) =>
    formatDayOfYearLabel(i + 1, activeLocale),
  )

  const datasets = series.map((yr, idx) => {
    const color = yearPalette.value[idx % yearPalette.value.length] ?? '#ca8a04'
    const byDay = new Map(
      yr.points.map((pt) => [
        pt.dayOfYear,
        scaleProgressionValue(pt.cumulativeValue, activeMetric),
      ]),
    )
    const values: (number | null)[] = []
    let lastKnown: number | null = null
    const lastDayForYear = yr.points[yr.points.length - 1]?.dayOfYear ?? 0

    for (let day = 1; day <= maxDay; day += 1) {
      if (day > lastDayForYear) {
        values.push(null)
      } else {
        const val = byDay.get(day)
        if (val !== undefined) {
          lastKnown = val
        }
        values.push(lastKnown)
      }
    }

    return {
      label: String(yr.year),
      data: values,
      borderColor: color,
      backgroundColor: `${color}22`,
      borderWidth: idx === 0 ? 2.5 : 1.75,
      pointRadius: 0,
      tension: 0.2,
      spanGaps: true,
    }
  })

  return {
    type: 'line',
    data: { labels: dateLabels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: true, position: 'top' },
        tooltip: {
          callbacks: {
            title: (items) => {
              const first = items[0]
              if (!first) return ''
              return formatDayOfYearLabel(first.dataIndex + 1, activeLocale)
            },
            label: (ctx) => {
              const yVal = ctx.parsed.y
              if (yVal === null || yVal === undefined) {
                return `${ctx.dataset.label ?? ''}: —`
              }
              return `${ctx.dataset.label ?? ''}: ${formatScaledTooltipValue(yVal, activeMetric)}`
            },
          },
        },
      },
      scales: {
        x: {
          ticks: { maxTicksLimit: 12 },
        },
        y: {
          beginAtZero: true,
          ticks: {
            callback: (tickValue) => formatYAxisTick(tickValue, activeMetric),
          },
        },
      },
    },
  }
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- Header + filters -->
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="flex flex-col gap-0.5">
        <h2 class="text-card-heading">{{ t('analytics.progressions.title') }}</h2>
        <p class="text-body">{{ t('analytics.progressions.subtitle') }}</p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <Select
          v-model="metric"
          class="w-48"
          :aria-label="t('analytics.progressions.yearProgressionsTitle')"
        >
          <option value="distance">{{ t('analytics.progressions.metricDistance') }}</option>
          <option value="time">{{ t('analytics.progressions.metricTime') }}</option>
          <option value="elapsed_time">{{ t('analytics.progressions.metricElapsedTime') }}</option>
          <option value="elevation">{{ t('analytics.progressions.metricElevation') }}</option>
          <option value="elevation_loss">
            {{ t('analytics.progressions.metricElevationLoss') }}
          </option>
          <option value="count">{{ t('analytics.progressions.metricCount') }}</option>
          <option value="stress">{{ t('analytics.progressions.metricStress') }}</option>
          <option value="calories">{{ t('analytics.progressions.metricCalories') }}</option>
        </Select>

        <Select v-model="sport" class="w-36" :aria-label="t('analytics.common.allSports')">
          <option value="all">{{ t('analytics.common.allSports') }}</option>
          <option value="run">{{ t('analytics.common.run') }}</option>
          <option value="ride">{{ t('analytics.common.ride') }}</option>
          <option value="swim">{{ t('analytics.common.swim') }}</option>
          <option value="walk">{{ t('analytics.common.walk') }}</option>
          <option value="other">{{ t('analytics.common.other') }}</option>
        </Select>
      </div>
    </div>

    <!-- Year Progressions Card -->
    <Card class="flex flex-col gap-4">
      <h3 class="text-section-heading">{{ t('analytics.progressions.yearProgressionsTitle') }}</h3>

      <LoadingState
        v-if="progressionsQuery.isPending.value"
        :label="t('analytics.common.loading')"
      />

      <ErrorState
        v-else-if="progressionsQuery.isError.value"
        :title="t('analytics.common.loadErrorTitle')"
        :description="t('analytics.common.loadErrorDescription')"
      >
        <template #action>
          <Button variant="outline" @click="() => progressionsQuery.refetch()">
            {{ t('analytics.common.retry') }}
          </Button>
        </template>
      </ErrorState>

      <EmptyState
        v-else-if="!progressions || progressions.years.length === 0"
        :title="t('analytics.progressions.emptyProgressionsTitle')"
        :description="t('analytics.progressions.emptyProgressionsDescription')"
      >
        <template #icon>
          <Trophy class="size-8" aria-hidden="true" />
        </template>
      </EmptyState>

      <template v-else>
        <div class="flex flex-wrap gap-4">
          <MetricPill
            v-for="yr in progressions.years.slice(0, 4)"
            :key="yr.year"
            :label="String(yr.year)"
            :value="formatProgressionTotal(yr.totalValue, progressions.metric)"
          />
        </div>

        <AnalyticsChartCanvas
          :config="progressionChartConfig"
          :label="t('analytics.progressions.yearProgressionsTitle')"
          height-class="h-80"
        />
      </template>
    </Card>

    <!-- Best Efforts / PRs Card -->
    <Card class="flex flex-col gap-4">
      <h3 class="text-section-heading">{{ t('analytics.progressions.bestEffortsTitle') }}</h3>

      <LoadingState v-if="effortsQuery.isPending.value" :label="t('analytics.common.loading')" />

      <ErrorState
        v-else-if="effortsQuery.isError.value"
        :title="t('analytics.common.loadErrorTitle')"
        :description="t('analytics.common.loadErrorDescription')"
      >
        <template #action>
          <Button variant="outline" @click="() => effortsQuery.refetch()">
            {{ t('analytics.common.retry') }}
          </Button>
        </template>
      </ErrorState>

      <Tabs v-else-if="efforts" v-model="activeEffortTab">
        <TabsList>
          <TabsTrigger value="run">{{ t('analytics.progressions.tabRun') }}</TabsTrigger>
          <TabsTrigger value="ride">{{ t('analytics.progressions.tabRide') }}</TabsTrigger>
          <TabsTrigger value="power">{{ t('analytics.progressions.tabPower') }}</TabsTrigger>
        </TabsList>

        <TabsContent
          v-for="tab in ['run', 'ride', 'power'] as const"
          :key="tab"
          :value="tab"
          class="mt-3"
        >
          <EmptyState
            v-if="
              (tab === 'run'
                ? efforts.runDistances
                : tab === 'ride'
                  ? efforts.rideDistances
                  : efforts.powerPeaks
              ).length === 0
            "
            :title="t('analytics.progressions.emptyEffortsTitle')"
            :description="t('analytics.progressions.emptyEffortsDescription')"
          >
            <template #icon>
              <Trophy class="size-8" aria-hidden="true" />
            </template>
          </EmptyState>

          <div v-else class="overflow-x-auto">
            <table class="w-full border-collapse text-left text-sm">
              <thead>
                <tr class="border-b border-border text-caption">
                  <th class="py-2 pr-3 font-medium">
                    {{ t('analytics.progressions.effortColumn') }}
                  </th>
                  <th class="px-3 py-2 font-medium">
                    {{ t('analytics.progressions.resultColumn') }}
                  </th>
                  <th class="px-3 py-2 font-medium">
                    {{ t('analytics.progressions.activityColumn') }}
                  </th>
                  <th class="py-2 pl-3 text-right font-medium">
                    {{ t('analytics.progressions.dateColumn') }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="effort in tab === 'run'
                    ? efforts.runDistances
                    : tab === 'ride'
                      ? efforts.rideDistances
                      : efforts.powerPeaks"
                  :key="effort.id"
                  class="border-b border-border/60 last:border-b-0"
                >
                  <td class="py-2.5 pr-3 font-medium text-foreground">{{ effort.label }}</td>
                  <td
                    class="px-3 py-2.5 font-semibold text-brand-mid dark:text-brand-dark-foreground"
                  >
                    {{ formatEffortResult(effort) }}
                  </td>
                  <td class="px-3 py-2.5">
                    <RouterLink
                      :to="{ name: 'activity', params: { id: effort.activityId } }"
                      class="inline-flex items-center gap-1 text-foreground underline-offset-4 hover:text-brand-mid hover:underline dark:hover:text-brand-dark-foreground"
                    >
                      <span>{{ t('analytics.common.viewActivity') }}</span>
                      <ExternalLink class="size-3.5 shrink-0 opacity-70" aria-hidden="true" />
                    </RouterLink>
                  </td>
                  <td class="py-2.5 pl-3 text-right text-hint">
                    {{ formatMediumDate(effort.achievedAt, locale) || effort.achievedAt }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </TabsContent>
      </Tabs>
    </Card>
  </div>
</template>
