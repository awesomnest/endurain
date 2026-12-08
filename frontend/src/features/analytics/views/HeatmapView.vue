<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Flame, Info, Layers, LocateFixed, Map as MapIcon, X } from '@lucide/vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

import type { SportCategory, SportFilter } from '@/features/analytics/types'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { inputFieldClass } from '@/components/ui/input/fieldClasses'
import { LoadingState } from '@/components/ui/loading-state'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Select } from '@/components/ui/select'
import { useTheme } from '@/composables/useTheme'
import { useHeatmapQuery } from '@/features/analytics/composables/useAnalytics'
import {
  buildIntensityBuckets,
  getHeatmapPalette,
  HEATMAP_TIERS,
  type IntensityTier,
} from '@/features/analytics/utils/heatmapIntensity'
import {
  computeTracksBounds,
  decodePolyline,
  type LatLngTuple,
} from '@/features/analytics/utils/polyline'
import { useAppConfig } from '@/features/config/composables/useAppConfig'
import { themeColor } from '@/lib/themeColor'
import { todayIsoDate } from '@/utils/datetime'

type DatePreset = 'all' | 'month' | '90d' | 'thisYear' | 'lastYear'
type MapStyleOption = 'auto' | 'dark' | 'light' | 'osm'
type ColorMode = 'heat' | 'sport'

const CARTO_DARK_URL = 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png'
const CARTO_LIGHT_URL = 'https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png'
const CARTO_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'

const { t } = useI18n()
const { config } = useAppConfig()
const { theme } = useTheme()

const sport = ref<SportFilter>('all')
const startDate = ref('')
const endDate = ref('')
const mapStyle = ref<MapStyleOption>('auto')
const colorMode = ref<ColorMode>('heat')
const today = computed(() => todayIsoDate())

function isoDaysAgo(baseIso: string, daysAgo: number): string {
  const parts = baseIso.split('-').map(Number)
  const year = parts[0] ?? new Date().getUTCFullYear()
  const month = (parts[1] ?? 1) - 1
  const day = parts[2] ?? 1
  const dt = new Date(Date.UTC(year, month, day))
  dt.setUTCDate(dt.getUTCDate() - daysAgo)
  return dt.toISOString().slice(0, 10)
}

function dateRangeForPreset(preset: DatePreset): { start: string; end: string } {
  const currentIso = today.value
  const currentYear = Number(currentIso.slice(0, 4)) || new Date().getUTCFullYear()
  switch (preset) {
    case 'all':
      return { start: '', end: '' }
    case 'month':
      return { start: isoDaysAgo(currentIso, 29), end: currentIso }
    case '90d':
      return { start: isoDaysAgo(currentIso, 89), end: currentIso }
    case 'thisYear':
      return { start: `${currentYear}-01-01`, end: currentIso }
    case 'lastYear':
      return { start: `${currentYear - 1}-01-01`, end: `${currentYear - 1}-12-31` }
  }
}

const datePresets: readonly { key: DatePreset; labelKey: string }[] = [
  { key: 'all', labelKey: 'analytics.heatmap.presetAllTime' },
  { key: 'month', labelKey: 'analytics.heatmap.presetLastMonth' },
  { key: '90d', labelKey: 'analytics.heatmap.presetLast90d' },
  { key: 'thisYear', labelKey: 'analytics.heatmap.presetThisYear' },
  { key: 'lastYear', labelKey: 'analytics.heatmap.presetLastYear' },
]

const activeDatePreset = computed<DatePreset | null>(() => {
  for (const preset of datePresets) {
    const range = dateRangeForPreset(preset.key)
    if (startDate.value === range.start && endDate.value === range.end) {
      return preset.key
    }
  }
  return null
})

function applyDatePreset(preset: DatePreset): void {
  const range = dateRangeForPreset(preset)
  startDate.value = range.start
  endDate.value = range.end
}

const resolvedMapStyle = computed<'dark' | 'light' | 'osm'>(() => {
  if (mapStyle.value === 'auto') {
    return theme.value === 'dark' ? 'dark' : 'light'
  }
  return mapStyle.value
})

const basemapSurface = computed<'dark' | 'light'>(() =>
  resolvedMapStyle.value === 'dark' ? 'dark' : 'light',
)

const activeHeatPalette = computed(() => getHeatmapPalette(basemapSurface.value))

const sportColors = computed<Record<SportCategory, string>>(() => {
  void theme.value
  return {
    run: themeColor('--color-hr'),
    ride: themeColor('--color-brand'),
    swim: themeColor('--color-info'),
    walk: themeColor('--color-goal'),
    other: themeColor('--color-cadence'),
  }
})

const heatLegendItems = computed(() => {
  const palette = activeHeatPalette.value
  const labelMap: Record<IntensityTier, string> = {
    1: t('analytics.heatmap.tier1Label'),
    2: t('analytics.heatmap.tier2Label'),
    3: t('analytics.heatmap.tier3Label'),
    4: t('analytics.heatmap.tier4Label'),
  }
  return HEATMAP_TIERS.map((tier) => ({
    tier,
    label: labelMap[tier],
    style: palette[tier],
  }))
})

const sportLegendItems = computed(() => [
  { key: 'run' as const, label: t('analytics.common.run'), color: sportColors.value.run },
  { key: 'ride' as const, label: t('analytics.common.ride'), color: sportColors.value.ride },
  { key: 'swim' as const, label: t('analytics.common.swim'), color: sportColors.value.swim },
  { key: 'walk' as const, label: t('analytics.common.walk'), color: sportColors.value.walk },
  { key: 'other' as const, label: t('analytics.common.other'), color: sportColors.value.other },
])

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

const intensityBuckets = computed(() =>
  buildIntensityBuckets(
    decodedTracks.value.map((item) => ({
      activityId: item.track.activityId,
      points: item.points,
    })),
  ),
)

const containerEl = ref<HTMLElement | null>(null)
let mapInstance: L.Map | null = null
let tileLayer: L.TileLayer | null = null
let layerGroup: L.LayerGroup | null = null
let canvasRenderer: L.Canvas | null = null
let lastBounds: [LatLngTuple, LatLngTuple] | null = null

function trackColorForSport(rawSport: string): string {
  const normalized = rawSport.toLowerCase()
  if (normalized === 'run' || normalized.includes('run')) return sportColors.value.run
  if (
    normalized === 'ride' ||
    normalized.includes('ride') ||
    normalized.includes('cycl') ||
    normalized.includes('bike')
  ) {
    return sportColors.value.ride
  }
  if (normalized === 'swim' || normalized.includes('swim')) return sportColors.value.swim
  if (normalized === 'walk' || normalized.includes('walk') || normalized.includes('hik')) {
    return sportColors.value.walk
  }
  return sportColors.value.other
}

function sportLabelForCategory(category: SportCategory): string {
  switch (category) {
    case 'run':
      return t('analytics.common.run')
    case 'ride':
      return t('analytics.common.ride')
    case 'swim':
      return t('analytics.common.swim')
    case 'walk':
      return t('analytics.common.walk')
    default:
      return t('analytics.common.other')
  }
}

function createTileLayer(style: 'dark' | 'light' | 'osm'): L.TileLayer {
  if (style === 'dark') {
    return L.tileLayer(CARTO_DARK_URL, {
      attribution: CARTO_ATTRIBUTION,
      subdomains: 'abcd',
      maxZoom: 19,
      referrerPolicy: 'strict-origin-when-cross-origin',
    })
  }
  if (style === 'light') {
    return L.tileLayer(CARTO_LIGHT_URL, {
      attribution: CARTO_ATTRIBUTION,
      subdomains: 'abcd',
      maxZoom: 19,
      referrerPolicy: 'strict-origin-when-cross-origin',
    })
  }
  return L.tileLayer(config.value.map.tileUrl, {
    attribution: config.value.map.attribution,
    maxZoom: 19,
    referrerPolicy: 'strict-origin-when-cross-origin',
  })
}

function swapTileLayer(): void {
  if (!mapInstance) return
  if (tileLayer) {
    tileLayer.remove()
    tileLayer = null
  }
  tileLayer = createTileLayer(resolvedMapStyle.value).addTo(mapInstance)
  tileLayer.bringToBack()
}

function fitToTracks(): void {
  if (!mapInstance) return
  if (lastBounds) {
    mapInstance.fitBounds(lastBounds, { padding: [24, 24] })
  } else {
    mapInstance.setView([20, 0], 2)
  }
}

function renderTracks(options: { refit?: boolean } = {}): void {
  if (!mapInstance || !layerGroup || !canvasRenderer) {
    return
  }

  layerGroup.clearLayers()

  const allPointLists: LatLngTuple[][] = decodedTracks.value.map((item) => item.points)

  if (colorMode.value === 'heat') {
    const palette = activeHeatPalette.value
    const { buckets } = intensityBuckets.value

    // Multi-pass rendering from Tier 1 (Explored) up to Tier 4 (Core Route)
    // so frequent corridors and their glow halos always sit crisply on top.
    for (const tier of HEATMAP_TIERS) {
      const polylines = buckets[tier]
      if (polylines.length === 0) continue
      const style = palette[tier]

      if (style.halo) {
        for (const pts of polylines) {
          L.polyline(pts, {
            renderer: canvasRenderer,
            color: style.halo.color,
            weight: style.halo.weight,
            opacity: style.halo.opacity,
            lineCap: 'round',
            lineJoin: 'round',
            interactive: false,
          }).addTo(layerGroup)
        }
      }

      for (const pts of polylines) {
        L.polyline(pts, {
          renderer: canvasRenderer,
          color: style.color,
          weight: style.weight,
          opacity: style.opacity,
          lineCap: 'round',
          lineJoin: 'round',
          interactive: false,
        }).addTo(layerGroup)
      }
    }
  } else {
    const opacity =
      decodedTracks.value.length > 40 ? 0.42 : decodedTracks.value.length > 10 ? 0.6 : 0.82

    for (const { track, points } of decodedTracks.value) {
      L.polyline(points, {
        renderer: canvasRenderer,
        color: trackColorForSport(track.sportCategory),
        weight: 2.6,
        opacity,
        lineCap: 'round',
        lineJoin: 'round',
      })
        .bindTooltip(`${sportLabelForCategory(track.sportCategory)} · ${track.activityDate}`)
        .addTo(layerGroup)
    }
  }

  lastBounds = computeTracksBounds(allPointLists)
  if (options.refit !== false) {
    fitToTracks()
  }
}

function destroyMap(): void {
  if (mapInstance) {
    mapInstance.remove()
    mapInstance = null
    tileLayer = null
    layerGroup = null
    canvasRenderer = null
  }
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

  swapTileLayer()
  layerGroup = L.layerGroup().addTo(mapInstance)
  renderTracks({ refit: true })
}

function clearDates(): void {
  startDate.value = ''
  endDate.value = ''
}

onMounted(() => {
  initMap()
})

watch(containerEl, (el) => {
  if (!el) {
    destroyMap()
  } else {
    initMap()
  }
})

watch(decodedTracks, () => {
  if (!mapInstance) {
    initMap()
  } else {
    renderTracks({ refit: true })
  }
})

watch(resolvedMapStyle, () => {
  if (!mapInstance) return
  swapTileLayer()
  renderTracks({ refit: false })
})

watch([colorMode, sportColors], () => {
  if (!mapInstance) return
  renderTracks({ refit: false })
})

onBeforeUnmount(() => {
  destroyMap()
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
        <Select v-model="sport" class="w-36" :aria-label="t('analytics.common.allSports')">
          <option value="all">{{ t('analytics.common.allSports') }}</option>
          <option value="run">{{ t('analytics.common.run') }}</option>
          <option value="ride">{{ t('analytics.common.ride') }}</option>
          <option value="swim">{{ t('analytics.common.swim') }}</option>
          <option value="walk">{{ t('analytics.common.walk') }}</option>
          <option value="other">{{ t('analytics.common.other') }}</option>
        </Select>

        <Select v-model="mapStyle" class="w-32" :aria-label="t('analytics.heatmap.mapStyleLabel')">
          <option value="auto">{{ t('analytics.heatmap.mapStyleAuto') }}</option>
          <option value="dark">{{ t('analytics.heatmap.mapStyleDark') }}</option>
          <option value="light">{{ t('analytics.heatmap.mapStyleLight') }}</option>
          <option value="osm">{{ t('analytics.heatmap.mapStyleOsm') }}</option>
        </Select>

        <div
          class="inline-flex rounded-input border border-border bg-card p-0.5"
          role="group"
          :aria-label="t('analytics.heatmap.colorModeLabel')"
        >
          <Button
            type="button"
            size="sm"
            :variant="colorMode === 'heat' ? 'default' : 'ghost'"
            class="h-7 px-2.5 text-xs"
            @click="colorMode = 'heat'"
          >
            <Flame class="size-3.5" aria-hidden="true" />
            <span>{{ t('analytics.heatmap.colorModeHeat') }}</span>
          </Button>
          <Button
            type="button"
            size="sm"
            :variant="colorMode === 'sport' ? 'default' : 'ghost'"
            class="h-7 px-2.5 text-xs"
            @click="colorMode = 'sport'"
          >
            <Layers class="size-3.5" aria-hidden="true" />
            <span>{{ t('analytics.heatmap.colorModeSport') }}</span>
          </Button>
        </div>
      </div>
    </div>

    <!-- Date presets + custom date inputs -->
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex flex-wrap items-center gap-1.5">
        <Button
          v-for="preset in datePresets"
          :key="preset.key"
          type="button"
          size="sm"
          :variant="activeDatePreset === preset.key ? 'default' : 'outline'"
          class="h-8 px-2.5 text-xs"
          @click="applyDatePreset(preset.key)"
        >
          {{ t(preset.labelKey) }}
        </Button>
      </div>

      <div class="flex flex-wrap items-center gap-2">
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
          type="button"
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
      <div class="relative isolate h-[540px] w-full bg-muted">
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

      <!-- Legend bar + Info popover -->
      <div
        class="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-card px-4 py-2.5 text-xs"
      >
        <div v-if="colorMode === 'heat'" class="flex flex-wrap items-center gap-x-4 gap-y-1.5">
          <span class="font-medium text-muted-foreground">
            {{ t('analytics.heatmap.legendTitle') }}
          </span>
          <div
            v-for="item in heatLegendItems"
            :key="item.tier"
            class="inline-flex items-center gap-1.5 text-foreground"
          >
            <span
              class="inline-block h-2 w-5 rounded-full"
              :style="{
                backgroundColor: item.style.color,
                boxShadow: item.style.halo ? `0 0 6px ${item.style.halo.color}` : 'none',
              }"
              aria-hidden="true"
            />
            <span>{{ item.label }}</span>
          </div>
        </div>

        <div v-else class="flex flex-wrap items-center gap-x-4 gap-y-1.5">
          <span class="font-medium text-muted-foreground">
            {{ t('analytics.heatmap.legendSportTitle') }}
          </span>
          <div
            v-for="item in sportLegendItems"
            :key="item.key"
            class="inline-flex items-center gap-1.5 text-foreground"
          >
            <span
              class="inline-block h-2 w-5 rounded-full"
              :style="{ backgroundColor: item.color }"
              aria-hidden="true"
            />
            <span>{{ item.label }}</span>
          </div>
        </div>

        <Popover>
          <PopoverTrigger as-child>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              class="text-muted-foreground hover:text-foreground"
              :aria-label="t('analytics.heatmap.infoLabel')"
            >
              <Info class="size-4" aria-hidden="true" />
            </Button>
          </PopoverTrigger>
          <PopoverContent align="end" class="z-[1200] w-80">
            <div class="flex flex-col gap-1.5">
              <p class="text-sm font-semibold text-foreground">
                {{ t('analytics.heatmap.infoTitle') }}
              </p>
              <p class="text-xs leading-relaxed text-muted-foreground">
                {{ t('analytics.heatmap.infoDescription') }}
              </p>
            </div>
          </PopoverContent>
        </Popover>
      </div>
    </Card>
  </div>
</template>
