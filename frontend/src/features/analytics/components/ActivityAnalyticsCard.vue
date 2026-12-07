<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Activity, Flag, RefreshCw } from '@lucide/vue'

import type { StressSource, ZoneMetric } from '@/features/analytics/types'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { MetricPill } from '@/components/ui/metric-pill'
import { useToasts } from '@/composables/useToasts'
import InteractiveSegmentCreatorDialog from '@/features/analytics/components/InteractiveSegmentCreatorDialog.vue'
import {
  useActivityAnalyticsQuery,
  useRecomputeAnalyticsMutation,
} from '@/features/analytics/composables/useAnalytics'
import { formatDurationClock } from '@/features/analytics/utils/formatters'
import { buildActivityZoneBars } from '@/features/analytics/utils/segmentRange'
import { useAuthStore } from '@/features/auth/stores/auth'
import { themeColor } from '@/lib/themeColor'
import { formatFixed } from '@/utils/formatNumber'

const props = withDefaults(
  defineProps<{
    /** Activity UUID to display Elevate analytics for. */
    activityId: string
    /** Whether the signed-in viewer owns this activity (gates segment creation & compute CTA). */
    isOwner?: boolean
    /** Optional hint that the activity has GPS coordinates when polyline isn't cached yet. */
    hasGps?: boolean
  }>(),
  { isOwner: true, hasGps: false },
)

const { t } = useI18n()
const toasts = useToasts()
const auth = useAuthStore()

const analyticsQuery = useActivityAnalyticsQuery(() => props.activityId)
const recomputeMutation = useRecomputeAnalyticsMutation()

const analytics = computed(() => analyticsQuery.data.value ?? null)
const isNotComputed = computed(
  () => auth.isAuthenticated && analyticsQuery.isSuccess.value && analytics.value === null,
)
const hasGpsData = computed(() => Boolean(analytics.value?.simplifiedPolyline) || props.hasGps)

const stressSourceLabel = computed(() => {
  const source: StressSource | undefined = analytics.value?.stressSource
  switch (source) {
    case 'power':
      return t('analytics.activityCard.sourcePower')
    case 'hr':
      return t('analytics.activityCard.sourceHr')
    case 'pace':
      return t('analytics.activityCard.sourcePace')
    default:
      return t('analytics.activityCard.sourceDuration')
  }
})

const hrBars = computed(() => buildActivityZoneBars('hr', analytics.value?.hrZonesSeconds))
const powerBars = computed(() => buildActivityZoneBars('power', analytics.value?.powerZonesSeconds))
const paceBars = computed(() => buildActivityZoneBars('pace', analytics.value?.paceZonesSeconds))

const availableZoneMetrics = computed<ZoneMetric[]>(() => {
  const available: ZoneMetric[] = []
  if (hrBars.value.length > 0) available.push('hr')
  if (powerBars.value.length > 0) available.push('power')
  if (paceBars.value.length > 0) available.push('pace')
  return available
})

const activeZoneMetric = ref<ZoneMetric>('hr')

watch(
  availableZoneMetrics,
  (metrics) => {
    const first = metrics[0]
    if (first && !metrics.includes(activeZoneMetric.value)) {
      activeZoneMetric.value = first
    }
  },
  { immediate: true },
)

const activeZoneBars = computed(() => {
  if (activeZoneMetric.value === 'power') return powerBars.value
  if (activeZoneMetric.value === 'pace') return paceBars.value
  return hrBars.value
})

const zoneColors = computed(() => [
  themeColor('--color-info'),
  themeColor('--color-brand'),
  themeColor('--color-goal'),
  themeColor('--color-effort'),
  themeColor('--color-hr-zone-4'),
  themeColor('--color-hr'),
  themeColor('--color-cadence'),
])

function colorForZone(index: number): string {
  const palette = zoneColors.value
  return palette[index % palette.length] ?? '#ca8a04'
}

function zoneTabLabel(metric: ZoneMetric): string {
  if (metric === 'power') return t('analytics.activityCard.zonePower')
  if (metric === 'pace') return t('analytics.activityCard.zonePace')
  return t('analytics.activityCard.zoneHr')
}

const isSegmentDialogOpen = ref(false)

function onComputeAnalytics(): void {
  recomputeMutation.mutate(undefined, {
    onSuccess: () => {
      toasts.success(t('analytics.fitness.recomputeSuccess'))
      void analyticsQuery.refetch()
    },
    onError: () => {
      toasts.error(t('analytics.fitness.recomputeError'))
    },
  })
}
</script>

<template>
  <template v-if="auth.isAuthenticated">
    <!-- Compact CTA when analytics have not yet been computed (404) -->
    <Card
      v-if="isNotComputed && props.isOwner"
      class="flex flex-wrap items-center justify-between gap-3"
    >
      <div class="flex items-center gap-2.5">
        <Activity class="size-5 shrink-0 text-brand" aria-hidden="true" />
        <div class="flex flex-col">
          <h2 class="text-item-title">{{ t('analytics.activityCard.notComputedTitle') }}</h2>
          <p class="text-hint">{{ t('analytics.activityCard.notComputedDescription') }}</p>
        </div>
      </div>

      <Button
        size="sm"
        variant="outline"
        :disabled="recomputeMutation.isPending.value"
        @click="onComputeAnalytics"
      >
        <RefreshCw
          class="size-4"
          :class="recomputeMutation.isPending.value ? 'animate-spin' : ''"
          aria-hidden="true"
        />
        <span>
          {{
            recomputeMutation.isPending.value
              ? t('analytics.activityCard.computing')
              : t('analytics.activityCard.computeCta')
          }}
        </span>
      </Button>
    </Card>

    <!-- Computed Elevate Analytics Card -->
    <Card v-else-if="analytics" class="flex flex-col gap-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          <Activity class="size-5 text-brand" aria-hidden="true" />
          <h2 class="text-card-heading">{{ t('analytics.activityCard.title') }}</h2>
          <Badge variant="secondary">{{ stressSourceLabel }}</Badge>
        </div>

        <Button
          v-if="props.isOwner && hasGpsData"
          size="sm"
          variant="outline"
          @click="isSegmentDialogOpen = true"
        >
          <Flag class="size-4" aria-hidden="true" />
          <span>{{ t('analytics.activityCard.createSegment') }}</span>
        </Button>
      </div>

      <!-- Elevate Stress & Intensity Pills -->
      <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <MetricPill
          :label="t('analytics.activityCard.stressScore')"
          :value="formatFixed(analytics.stressScore, 1)"
          :unit="stressSourceLabel"
          accent="brand"
        />
        <MetricPill
          v-if="analytics.intensityFactor !== null"
          :label="t('analytics.activityCard.intensityFactor')"
          :value="formatFixed(analytics.intensityFactor, 2)"
          accent="effort"
        />
        <MetricPill
          v-if="analytics.pss !== null"
          :label="t('analytics.activityCard.pss')"
          :value="formatFixed(analytics.pss, 1)"
          accent="info"
        />
        <MetricPill
          v-if="analytics.hrss !== null"
          :label="t('analytics.activityCard.hrss')"
          :value="formatFixed(analytics.hrss, 1)"
          accent="hr"
        />
        <MetricPill
          v-if="analytics.rtss !== null"
          :label="t('analytics.activityCard.rtss')"
          :value="formatFixed(analytics.rtss, 1)"
          accent="info"
        />
        <MetricPill
          v-if="analytics.trimp !== null"
          :label="t('analytics.activityCard.trimp')"
          :value="formatFixed(analytics.trimp, 1)"
        />
      </div>

      <!-- Visual HR / Power / Pace Time-in-Zone Horizontal Bars -->
      <div
        v-if="availableZoneMetrics.length > 0"
        class="flex flex-col gap-3 border-t border-border pt-3"
      >
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h3 class="text-item-title">{{ t('analytics.activityCard.zonesTitle') }}</h3>

          <div
            v-if="availableZoneMetrics.length > 1"
            class="inline-flex rounded-input border border-border bg-card p-0.5"
          >
            <Button
              v-for="metric in availableZoneMetrics"
              :key="metric"
              size="sm"
              :variant="activeZoneMetric === metric ? 'default' : 'ghost'"
              @click="activeZoneMetric = metric"
            >
              {{ zoneTabLabel(metric) }}
            </Button>
          </div>
        </div>

        <div class="flex flex-col gap-2">
          <div
            v-for="(bar, idx) in activeZoneBars"
            :key="bar.zone"
            class="flex items-center gap-3 text-sm"
          >
            <div class="flex w-36 shrink-0 items-center gap-2">
              <span
                class="inline-block size-2.5 shrink-0 rounded-full"
                :style="{ backgroundColor: colorForZone(idx) }"
              />
              <span class="truncate font-medium text-foreground">{{ bar.label }}</span>
            </div>

            <div
              class="h-2.5 flex-1 overflow-hidden rounded-full bg-muted"
              role="progressbar"
              :aria-valuenow="Math.round(bar.percentage)"
              aria-valuemin="0"
              aria-valuemax="100"
            >
              <div
                class="h-full rounded-full transition-all"
                :style="{
                  width: `${Math.min(100, Math.max(0, bar.percentage))}%`,
                  backgroundColor: colorForZone(idx),
                }"
              />
            </div>

            <div class="flex w-28 shrink-0 items-center justify-end gap-2 text-hint">
              <span class="font-medium text-foreground">
                {{ formatDurationClock(bar.seconds) }}
              </span>
              <span class="w-11 text-right">{{ formatFixed(bar.percentage, 1) }}%</span>
            </div>
          </div>
        </div>
      </div>

      <InteractiveSegmentCreatorDialog
        v-if="props.isOwner && hasGpsData"
        v-model:open="isSegmentDialogOpen"
        :activity-id="props.activityId"
      />
    </Card>
  </template>
</template>
