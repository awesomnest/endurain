<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RefreshCw, TrendingUp } from '@lucide/vue'
import type { ChartConfiguration } from 'chart.js'

import type { BadgeVariants } from '@/components/ui/badge'
import type { FitnessTimeframe, FormZone, SportFilter } from '@/features/analytics/types'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { LoadingState } from '@/components/ui/loading-state'
import { MetricPill } from '@/components/ui/metric-pill'
import { Select } from '@/components/ui/select'
import { useTheme } from '@/composables/useTheme'
import { useToasts } from '@/composables/useToasts'
import AnalyticsChartCanvas from '@/features/analytics/components/AnalyticsChartCanvas.vue'
import AthleteSettingsPanel from '@/features/analytics/components/AthleteSettingsPanel.vue'
import {
  useFitnessTrendQuery,
  useRecomputeAnalyticsMutation,
} from '@/features/analytics/composables/useAnalytics'
import { themeColor } from '@/lib/themeColor'
import { formatFixed } from '@/utils/formatNumber'

const { t } = useI18n()
const { theme } = useTheme()
const toasts = useToasts()

const timeframe = ref<FitnessTimeframe>('90d')
const sport = ref<SportFilter>('all')

const fitnessQuery = useFitnessTrendQuery(timeframe, sport)
const recomputeMutation = useRecomputeAnalyticsMutation()

const summary = computed(() => fitnessQuery.data.value ?? null)
const points = computed(() => summary.value?.points ?? [])

const FORM_ZONE_BADGE_VARIANT: Record<FormZone, BadgeVariants['variant']> = {
  overload: 'destructive',
  optimal: 'default',
  neutral: 'secondary',
  fresh: 'info',
  transition: 'warning',
}

const formZoneVariant = computed<BadgeVariants['variant']>(() =>
  summary.value ? FORM_ZONE_BADGE_VARIANT[summary.value.currentFormZone] : 'secondary',
)

const formZoneLabel = computed(() => {
  const zone = summary.value?.currentFormZone
  if (!zone) return ''
  return t(`analytics.fitness.zones.${zone}`)
})

const formZoneHint = computed(() => {
  const zone = summary.value?.currentFormZone
  if (!zone) return ''
  return t(`analytics.fitness.zoneHints.${zone}`)
})

const chartConfig = computed<ChartConfiguration>(() => {
  void theme.value
  const ctlColor = themeColor('--color-info')
  const atlColor = themeColor('--color-brand-pink')
  const tsbColor = themeColor('--color-brand')

  return {
    type: 'line',
    data: {
      labels: points.value.map((pt) => pt.date),
      datasets: [
        {
          label: t('analytics.fitness.ctl'),
          data: points.value.map((pt) => Number(pt.ctl.toFixed(1))),
          borderColor: ctlColor,
          backgroundColor: `${ctlColor}22`,
          borderWidth: 2,
          pointRadius: points.value.length === 1 ? 4 : 0,
          tension: 0.25,
          fill: false,
        },
        {
          label: t('analytics.fitness.atl'),
          data: points.value.map((pt) => Number(pt.atl.toFixed(1))),
          borderColor: atlColor,
          backgroundColor: `${atlColor}22`,
          borderWidth: 2,
          pointRadius: points.value.length === 1 ? 4 : 0,
          tension: 0.25,
          fill: false,
        },
        {
          label: t('analytics.fitness.tsb'),
          data: points.value.map((pt) => Number(pt.tsb.toFixed(1))),
          borderColor: tsbColor,
          backgroundColor: `${tsbColor}28`,
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.2,
          fill: true,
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
        x: {
          ticks: { maxTicksLimit: 10 },
        },
        y: {
          grid: { color: 'rgba(128, 128, 128, 0.15)' },
        },
      },
    },
  }
})

function onRecompute(): void {
  recomputeMutation.mutate(undefined, {
    onSuccess: () => {
      toasts.success(t('analytics.fitness.recomputeSuccess'))
    },
    onError: () => {
      toasts.error(t('analytics.fitness.recomputeError'))
    },
  })
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- Header + filters + recompute action -->
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="flex flex-col gap-0.5">
        <h2 class="text-card-heading">{{ t('analytics.fitness.title') }}</h2>
        <p class="text-body">{{ t('analytics.fitness.subtitle') }}</p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <Select v-model="timeframe" class="w-32" :aria-label="t('analytics.fitness.title')">
          <option value="30d">{{ t('analytics.common.days30') }}</option>
          <option value="90d">{{ t('analytics.common.days90') }}</option>
          <option value="180d">{{ t('analytics.common.days180') }}</option>
          <option value="365d">{{ t('analytics.common.days365') }}</option>
          <option value="all">{{ t('analytics.common.allTime') }}</option>
        </Select>

        <Select v-model="sport" class="w-32" :aria-label="t('analytics.common.allSports')">
          <option value="all">{{ t('analytics.common.allSports') }}</option>
          <option value="run">{{ t('analytics.common.run') }}</option>
          <option value="ride">{{ t('analytics.common.ride') }}</option>
        </Select>

        <Button
          variant="outline"
          size="sm"
          :disabled="recomputeMutation.isPending.value"
          @click="onRecompute"
        >
          <RefreshCw
            class="size-4"
            :class="recomputeMutation.isPending.value ? 'animate-spin' : ''"
            aria-hidden="true"
          />
          <span>
            {{
              recomputeMutation.isPending.value
                ? t('analytics.fitness.recomputing')
                : t('analytics.fitness.recompute')
            }}
          </span>
        </Button>
      </div>
    </div>

    <!-- Loading -->
    <Card v-if="fitnessQuery.isPending.value">
      <LoadingState :label="t('analytics.common.loading')" />
    </Card>

    <!-- Error -->
    <Card v-else-if="fitnessQuery.isError.value">
      <ErrorState
        :title="t('analytics.common.loadErrorTitle')"
        :description="t('analytics.common.loadErrorDescription')"
      >
        <template #action>
          <Button variant="outline" @click="() => fitnessQuery.refetch()">
            {{ t('analytics.common.retry') }}
          </Button>
        </template>
      </ErrorState>
    </Card>

    <!-- Loaded -->
    <template v-else-if="summary">
      <!-- KPI cards -->
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <MetricPill
            :label="t('analytics.fitness.ctl')"
            :value="formatFixed(summary.currentCtl, 1)"
            accent="info"
          />
        </Card>
        <Card>
          <MetricPill
            :label="t('analytics.fitness.atl')"
            :value="formatFixed(summary.currentAtl, 1)"
            accent="hr"
          />
        </Card>
        <Card>
          <MetricPill
            :label="t('analytics.fitness.tsb')"
            :value="formatFixed(summary.currentTsb, 1)"
            accent="brand"
          />
        </Card>
        <Card class="flex flex-col justify-between gap-1.5">
          <p class="text-caption">{{ t('analytics.fitness.formZone') }}</p>
          <div class="flex items-center gap-2">
            <Badge :variant="formZoneVariant">{{ formZoneLabel }}</Badge>
          </div>
          <p class="text-hint">{{ formZoneHint }}</p>
        </Card>
      </div>

      <!-- PMC Chart -->
      <Card class="flex flex-col gap-3">
        <h3 class="text-section-heading">{{ t('analytics.fitness.chartTitle') }}</h3>
        <EmptyState
          v-if="points.length === 0"
          :title="t('analytics.fitness.emptyTitle')"
          :description="t('analytics.fitness.emptyDescription')"
        >
          <template #icon>
            <TrendingUp class="size-8" aria-hidden="true" />
          </template>
        </EmptyState>
        <AnalyticsChartCanvas
          v-else
          :config="chartConfig"
          :label="t('analytics.fitness.chartTitle')"
          height-class="h-80"
        />
      </Card>
    </template>

    <!-- Dated Athlete Settings Panel -->
    <AthleteSettingsPanel />
  </div>
</template>
