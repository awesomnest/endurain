<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { BarChart3 } from '@lucide/vue'
import type { ChartConfiguration } from 'chart.js'

import type { SportFilter, ZoneMetric, ZoneTimeframe } from '@/features/analytics/types'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { LoadingState } from '@/components/ui/loading-state'
import { Select } from '@/components/ui/select'
import AnalyticsChartCanvas from '@/features/analytics/components/AnalyticsChartCanvas.vue'
import { useZoneDistributionQuery } from '@/features/analytics/composables/useAnalytics'
import { useTheme } from '@/composables/useTheme'
import { formatDurationCompact } from '@/features/analytics/utils/formatters'
import { themeColor } from '@/lib/themeColor'
import { formatFixed } from '@/utils/formatNumber'

const { t } = useI18n()
const { theme } = useTheme()

const metric = ref<ZoneMetric>('hr')
const timeframe = ref<ZoneTimeframe>('90d')
const sport = ref<SportFilter>('all')

const zonesQuery = useZoneDistributionQuery(metric, timeframe, sport)
const distribution = computed(() => zonesQuery.data.value ?? null)

const zoneColors = computed(() => {
  void theme.value
  return [
    themeColor('--color-info'),
    themeColor('--color-brand'),
    themeColor('--color-goal'),
    themeColor('--color-effort'),
    themeColor('--color-hr-zone-4'),
    themeColor('--color-brand-pink'),
    themeColor('--color-cadence'),
  ]
})

function colorForZone(index: number): string {
  const palette = zoneColors.value
  return palette[index % palette.length] ?? '#ca8a04'
}

const weeklyChartConfig = computed<ChartConfiguration>(() => {
  const data = distribution.value
  if (!data || data.weekly.length === 0) {
    return { type: 'bar', data: { labels: [], datasets: [] } }
  }

  const labels = data.weekly.map((week) => week.weekStart)
  const datasets =
    data.zones.length > 0
      ? data.zones.map((bucket, idx) => {
          const zKey = `z${bucket.zone}`
          const numKey = String(bucket.zone)
          return {
            label: `Z${bucket.zone} ${bucket.label}`,
            data: data.weekly.map((week) => {
              const seconds = week.zones[zKey] ?? week.zones[numKey] ?? 0
              return Number((seconds / 60).toFixed(1))
            }),
            backgroundColor: colorForZone(idx),
            borderRadius: 2,
          }
        })
      : Array.from(new Set(data.weekly.flatMap((week) => Object.keys(week.zones)))).map(
          (zoneKey, idx) => ({
            label: zoneKey.toUpperCase(),
            data: data.weekly.map((week) => Number(((week.zones[zoneKey] ?? 0) / 60).toFixed(1))),
            backgroundColor: colorForZone(idx),
            borderRadius: 2,
          }),
        )

  return {
    type: 'bar',
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      plugins: {
        legend: { display: true, position: 'top' },
      },
      scales: {
        x: { stacked: true },
        y: {
          stacked: true,
          title: { display: true, text: 'min' },
        },
      },
    },
  }
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- Header + Controls -->
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="flex flex-col gap-0.5">
        <h2 class="text-card-heading">{{ t('analytics.zones.title') }}</h2>
        <p class="text-body">{{ t('analytics.zones.subtitle') }}</p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <div class="inline-flex rounded-input border border-border bg-card p-0.5">
          <Button size="sm" :variant="metric === 'hr' ? 'default' : 'ghost'" @click="metric = 'hr'">
            {{ t('analytics.zones.metricHr') }}
          </Button>
          <Button
            size="sm"
            :variant="metric === 'power' ? 'default' : 'ghost'"
            @click="metric = 'power'"
          >
            {{ t('analytics.zones.metricPower') }}
          </Button>
          <Button
            size="sm"
            :variant="metric === 'pace' ? 'default' : 'ghost'"
            @click="metric = 'pace'"
          >
            {{ t('analytics.zones.metricPace') }}
          </Button>
        </div>

        <Select v-model="timeframe" class="w-32" :aria-label="t('analytics.zones.title')">
          <option value="30d">{{ t('analytics.common.days30') }}</option>
          <option value="90d">{{ t('analytics.common.days90') }}</option>
          <option value="365d">{{ t('analytics.common.days365') }}</option>
        </Select>

        <Select v-model="sport" class="w-32" :aria-label="t('analytics.common.allSports')">
          <option value="all">{{ t('analytics.common.allSports') }}</option>
          <option value="run">{{ t('analytics.common.run') }}</option>
          <option value="ride">{{ t('analytics.common.ride') }}</option>
        </Select>
      </div>
    </div>

    <Card v-if="zonesQuery.isPending.value">
      <LoadingState :label="t('analytics.common.loading')" />
    </Card>

    <Card v-else-if="zonesQuery.isError.value">
      <ErrorState
        :title="t('analytics.common.loadErrorTitle')"
        :description="t('analytics.common.loadErrorDescription')"
      >
        <template #action>
          <Button variant="outline" @click="() => zonesQuery.refetch()">
            {{ t('analytics.common.retry') }}
          </Button>
        </template>
      </ErrorState>
    </Card>

    <template v-else-if="distribution">
      <Card v-if="distribution.zones.length === 0 && distribution.weekly.length === 0">
        <EmptyState
          :title="t('analytics.zones.emptyTitle')"
          :description="t('analytics.zones.emptyDescription')"
        >
          <template #icon>
            <BarChart3 class="size-8" aria-hidden="true" />
          </template>
        </EmptyState>
      </Card>

      <template v-else>
        <!-- Total time-in-zone horizontal bar breakdown -->
        <Card class="flex flex-col gap-4">
          <div class="flex flex-wrap items-baseline justify-between gap-2">
            <h3 class="text-section-heading">{{ t('analytics.zones.totalBreakdown') }}</h3>
            <p class="text-hint">
              {{ t('analytics.zones.totalTime') }}:
              <span class="font-medium text-foreground">
                {{ formatDurationCompact(distribution.totalSeconds) }}
              </span>
            </p>
          </div>

          <div class="flex flex-col gap-3">
            <div
              v-for="(bucket, idx) in distribution.zones"
              :key="bucket.zone"
              class="flex flex-col gap-1"
            >
              <div class="flex items-center justify-between gap-2 text-sm">
                <div class="flex items-center gap-2">
                  <span
                    class="inline-block size-2.5 rounded-full"
                    :style="{ backgroundColor: colorForZone(idx) }"
                  />
                  <span class="font-medium text-foreground">{{ bucket.label }}</span>
                </div>
                <div class="flex items-center gap-3 text-hint">
                  <span class="font-medium text-foreground">
                    {{ formatDurationCompact(bucket.seconds) }}
                  </span>
                  <span class="w-12 text-right">{{ formatFixed(bucket.percentage, 1) }}%</span>
                </div>
              </div>
              <div class="h-2.5 w-full overflow-hidden rounded-full bg-muted">
                <div
                  class="h-full rounded-full transition-all"
                  :style="{
                    width: `${Math.min(100, Math.max(0, bucket.percentage))}%`,
                    backgroundColor: colorForZone(idx),
                  }"
                />
              </div>
            </div>
          </div>
        </Card>

        <!-- Weekly stacked bar chart -->
        <Card v-if="distribution.weekly.length > 0" class="flex flex-col gap-3">
          <h3 class="text-section-heading">{{ t('analytics.zones.weeklyBreakdown') }}</h3>
          <AnalyticsChartCanvas
            :config="weeklyChartConfig"
            :label="t('analytics.zones.weeklyBreakdown')"
            height-class="h-80"
          />
        </Card>
      </template>
    </template>
  </div>
</template>
