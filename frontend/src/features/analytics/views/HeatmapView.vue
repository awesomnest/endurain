<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { LocateFixed, Map as MapIcon, X } from '@lucide/vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

import type { SportFilter } from '@/features/analytics/types'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { inputFieldClass } from '@/components/ui/input/fieldClasses'
import { LoadingState } from '@/components/ui/loading-state'
import { Select } from '@/components/ui/select'
import { useHeatmapQuery } from '@/features/analytics/composables/useAnalytics'
import {
  computeTracksBounds,
  decodePolyline,
  type LatLngTuple,
} from '@/features/analytics/utils/polyline'
import { useAppConfig } from '@/features/config/composables/useAppConfig'
import { themeColor } from '@/lib/themeColor'
import { todayIsoDate } from '@/utils/datetime'

const { t } = useI18n()
const { config } = useAppConfig()

const sport = ref<SportFilter>('all')
const startDate = ref('')
const endDate = ref('')
const today = computed(() => todayIsoDate())

const heatmapQuery = useHeatmapQuery(sport, startDate, endDate)
const tracks = computed(() => heatmapQuery.data.value?.tracks ?? [])

const decodedTracks = computed(() =>
  tracks.value
    .map((track) => ({
      track,
      points: decodePolyline(track.polyline),
    }))
    .filter((item) => item.points.length > 0),
)

const containerEl = ref<HTMLElement | null>(null)
let mapInstance: L.Map | null = null
let layerGroup: L.LayerGroup | null = null
let canvasRenderer: L.Canvas | null = null
let lastBounds: [LatLngTuple, LatLngTuple] | null = null

function trackColorForSport(rawSport: string): string {
  const normalized = rawSport.toLowerCase()
  if (normalized.includes('run')) return themeColor('--color-hr')
  if (normalized.includes('ride') || normalized.includes('cycl') || normalized.includes('bike')) {
    return themeColor('--color-brand')
  }
  return themeColor('--color-info')
}

function fitToTracks(): void {
  if (!mapInstance) return
  if (lastBounds) {
    mapInstance.fitBounds(lastBounds, { padding: [24, 24] })
  } else {
    mapInstance.setView([20, 0], 2)
  }
}

function renderTracks(): void {
  if (!mapInstance || !layerGroup || !canvasRenderer) {
    return
  }

  layerGroup.clearLayers()

  const allPointLists: LatLngTuple[][] = []
  const opacity =
    decodedTracks.value.length > 40 ? 0.35 : decodedTracks.value.length > 10 ? 0.5 : 0.75

  for (const { track, points } of decodedTracks.value) {
    allPointLists.push(points)
    L.polyline(points, {
      renderer: canvasRenderer,
      color: trackColorForSport(track.sportCategory),
      weight: 2.5,
      opacity,
    })
      .bindTooltip(`${track.sportCategory} · ${track.activityDate}`)
      .addTo(layerGroup)
  }

  lastBounds = computeTracksBounds(allPointLists)
  fitToTracks()
}

function initMap(): void {
  if (mapInstance || !containerEl.value) {
    return
  }
  canvasRenderer = L.canvas({ padding: 0.5 })
  mapInstance = L.map(containerEl.value, {
    preferCanvas: true,
    renderer: canvasRenderer,
    attributionControl: true,
    zoomControl: true,
  })

  L.tileLayer(config.value.map.tileUrl, {
    attribution: config.value.map.attribution,
    maxZoom: 19,
    referrerPolicy: 'strict-origin-when-cross-origin',
  }).addTo(mapInstance)

  layerGroup = L.layerGroup().addTo(mapInstance)
  renderTracks()
}

function clearDates(): void {
  startDate.value = ''
  endDate.value = ''
}

onMounted(() => {
  initMap()
})

watch(containerEl, () => {
  initMap()
})

watch(decodedTracks, () => {
  if (!mapInstance) {
    initMap()
  }
  renderTracks()
})

onBeforeUnmount(() => {
  if (mapInstance) {
    mapInstance.remove()
    mapInstance = null
    layerGroup = null
    canvasRenderer = null
  }
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- Header + filters -->
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="flex flex-col gap-0.5">
        <div class="flex items-center gap-2">
          <h2 class="text-card-heading">{{ t('analytics.heatmap.title') }}</h2>
          <Badge v-if="decodedTracks.length > 0" variant="secondary">
            {{ t('analytics.heatmap.tracksShown', decodedTracks.length) }}
          </Badge>
        </div>
        <p class="text-body">{{ t('analytics.heatmap.subtitle') }}</p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <Select v-model="sport" class="w-32" :aria-label="t('analytics.common.allSports')">
          <option value="all">{{ t('analytics.common.allSports') }}</option>
          <option value="run">{{ t('analytics.common.run') }}</option>
          <option value="ride">{{ t('analytics.common.ride') }}</option>
        </Select>

        <input
          v-model="startDate"
          type="date"
          :max="endDate || today"
          :aria-label="t('analytics.heatmap.startDate')"
          :class="[inputFieldClass, 'w-36']"
        />

        <input
          v-model="endDate"
          type="date"
          :min="startDate || undefined"
          :max="today"
          :aria-label="t('analytics.heatmap.endDate')"
          :class="[inputFieldClass, 'w-36']"
        />

        <Button
          v-if="startDate || endDate"
          variant="ghost"
          size="sm"
          :aria-label="t('analytics.heatmap.clearDates')"
          @click="clearDates"
        >
          <X class="size-4" aria-hidden="true" />
          <span>{{ t('analytics.heatmap.clearDates') }}</span>
        </Button>
      </div>
    </div>

    <Card v-if="heatmapQuery.isPending.value">
      <LoadingState :label="t('analytics.common.loading')" />
    </Card>

    <Card v-else-if="heatmapQuery.isError.value">
      <ErrorState
        :title="t('analytics.common.loadErrorTitle')"
        :description="t('analytics.common.loadErrorDescription')"
      >
        <template #action>
          <Button variant="outline" @click="() => heatmapQuery.refetch()">
            {{ t('analytics.common.retry') }}
          </Button>
        </template>
      </ErrorState>
    </Card>

    <Card v-else-if="decodedTracks.length === 0">
      <EmptyState
        :title="t('analytics.heatmap.emptyTitle')"
        :description="t('analytics.heatmap.emptyDescription')"
      >
        <template #icon>
          <MapIcon class="size-8" aria-hidden="true" />
        </template>
      </EmptyState>
    </Card>

    <Card v-else padding="none" class="overflow-hidden">
      <div class="relative isolate h-[520px] w-full bg-muted">
        <div
          ref="containerEl"
          class="size-full"
          role="img"
          :aria-label="t('analytics.heatmap.mapLabel')"
        />
        <Button
          type="button"
          variant="outline"
          size="sm"
          class="absolute top-3 right-3 z-[1100] bg-card/90 backdrop-blur"
          :aria-label="t('analytics.heatmap.recenter')"
          @click="fitToTracks"
        >
          <LocateFixed class="size-4" aria-hidden="true" />
          <span>{{ t('analytics.heatmap.recenter') }}</span>
        </Button>
      </div>
    </Card>
  </div>
</template>
