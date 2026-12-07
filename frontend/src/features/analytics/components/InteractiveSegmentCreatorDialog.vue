<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Flag, RotateCcw } from '@lucide/vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

import type { CreateSegmentInput, PrivateSegment } from '@/features/analytics/types'
import type { LatLngTuple } from '@/features/analytics/utils/polyline'

import { Button } from '@/components/ui/button'
import { EmptyState } from '@/components/ui/empty-state'
import { FormDialog } from '@/components/ui/form-dialog'
import { inputFieldClass } from '@/components/ui/input/fieldClasses'
import { Label } from '@/components/ui/label'
import { LoadingState } from '@/components/ui/loading-state'
import { useToasts } from '@/composables/useToasts'
import { useActivityStreamsQuery } from '@/features/activities/composables/useActivityDetail'
import { useCreateSegmentMutation } from '@/features/analytics/composables/useAnalytics'
import { computeTracksBounds } from '@/features/analytics/utils/polyline'
import {
  buildSubrouteSelection,
  computeSubrouteDistanceM,
  defaultSegmentRange,
  extractIndexedMapPoints,
  formatSegmentDistance,
} from '@/features/analytics/utils/segmentRange'
import { useAppConfig } from '@/features/config/composables/useAppConfig'
import { themeColor } from '@/lib/themeColor'
import { formatFixed, formatNumber } from '@/utils/formatNumber'

const open = defineModel<boolean>('open', { required: true })

const props = defineProps<{
  /** Source activity UUID to carve the private segment from. */
  activityId: string
}>()

const emit = defineEmits<{
  /** Fired once the private segment has been persisted on the server. */
  created: [segment: PrivateSegment]
}>()

const { t } = useI18n()
const toasts = useToasts()
const { config } = useAppConfig()

const streamsQuery = useActivityStreamsQuery(() => props.activityId, open)
const createMutation = useCreateSegmentMutation()

const indexedPoints = computed(() => extractIndexedMapPoints(streamsQuery.data.value ?? []))
const fullRouteCoords = computed<LatLngTuple[]>(() =>
  indexedPoints.value.map((pt) => [pt.lat, pt.lng]),
)
const totalRouteDistanceM = computed(() =>
  computeSubrouteDistanceM(indexedPoints.value, 0, Math.max(0, indexedPoints.value.length - 1)),
)

const segmentName = ref('')
const segmentDescription = ref('')
const startPos = ref(0)
const endPos = ref(1)

const maxStartPos = computed(() => Math.max(0, indexedPoints.value.length - 2))
const maxEndPos = computed(() => Math.max(1, indexedPoints.value.length - 1))

const selection = computed(() =>
  buildSubrouteSelection(
    indexedPoints.value,
    startPos.value,
    endPos.value,
    totalRouteDistanceM.value,
  ),
)

const canSubmit = computed(
  () =>
    segmentName.value.trim().length > 0 &&
    selection.value !== null &&
    selection.value.endIndex > selection.value.startIndex,
)

function resetRange(): void {
  const initial = defaultSegmentRange(indexedPoints.value.length)
  startPos.value = initial.startPos
  endPos.value = initial.endPos
}

function onStartSliderInput(event: Event): void {
  const raw = Number((event.target as HTMLInputElement).value)
  if (!Number.isFinite(raw) || indexedPoints.value.length < 2) return
  const nextStart = Math.max(0, Math.min(maxStartPos.value, Math.round(raw)))
  startPos.value = nextStart
  if (endPos.value <= nextStart) {
    endPos.value = Math.min(maxEndPos.value, nextStart + 1)
  }
}

function onEndSliderInput(event: Event): void {
  const raw = Number((event.target as HTMLInputElement).value)
  if (!Number.isFinite(raw) || indexedPoints.value.length < 2) return
  const nextEnd = Math.max(1, Math.min(maxEndPos.value, Math.round(raw)))
  endPos.value = nextEnd
  if (startPos.value >= nextEnd) {
    startPos.value = Math.max(0, nextEnd - 1)
  }
}

/* Leaflet map management */
const mapContainerEl = ref<HTMLElement | null>(null)
let mapInstance: L.Map | null = null
let baseLayerGroup: L.LayerGroup | null = null
let selectionLayerGroup: L.LayerGroup | null = null
let canvasRenderer: L.Canvas | null = null

function destroyMap(): void {
  if (mapInstance) {
    mapInstance.remove()
    mapInstance = null
    baseLayerGroup = null
    selectionLayerGroup = null
    canvasRenderer = null
  }
}

function drawBaseTrack(): void {
  if (!mapInstance || !baseLayerGroup || !canvasRenderer) return
  baseLayerGroup.clearLayers()

  const coords = fullRouteCoords.value
  if (coords.length < 2) {
    mapInstance.setView([0, 0], 2)
    return
  }

  L.polyline(coords, {
    renderer: canvasRenderer,
    color: '#64748b',
    weight: 3,
    opacity: 0.45,
  }).addTo(baseLayerGroup)

  const bounds = computeTracksBounds([coords])
  if (bounds) {
    mapInstance.invalidateSize()
    mapInstance.fitBounds(bounds, { padding: [24, 24] })
  }
}

function drawSelectionOverlay(): void {
  if (!selectionLayerGroup || !canvasRenderer) return
  selectionLayerGroup.clearLayers()

  const sel = selection.value
  if (!sel || sel.coords.length < 2) return

  L.polyline(sel.coords, {
    renderer: canvasRenderer,
    color: themeColor('--color-brand'),
    weight: 5,
    opacity: 0.95,
  }).addTo(selectionLayerGroup)

  const startCoord = sel.coords[0]
  const endCoord = sel.coords[sel.coords.length - 1]
  if (startCoord) {
    L.circleMarker(startCoord, {
      renderer: canvasRenderer,
      radius: 7,
      color: '#ffffff',
      weight: 2,
      fillColor: themeColor('--color-goal'),
      fillOpacity: 1,
    }).addTo(selectionLayerGroup)
  }
  if (endCoord) {
    L.circleMarker(endCoord, {
      renderer: canvasRenderer,
      radius: 7,
      color: '#ffffff',
      weight: 2,
      fillColor: themeColor('--color-hr'),
      fillOpacity: 1,
    }).addTo(selectionLayerGroup)
  }
}

function initMapIfReady(): void {
  if (!open.value || !mapContainerEl.value || indexedPoints.value.length < 2) {
    return
  }
  if (mapInstance) {
    drawBaseTrack()
    drawSelectionOverlay()
    return
  }

  canvasRenderer = L.canvas({ padding: 0.5 })
  mapInstance = L.map(mapContainerEl.value, {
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

  baseLayerGroup = L.layerGroup().addTo(mapInstance)
  selectionLayerGroup = L.layerGroup().addTo(mapInstance)

  drawBaseTrack()
  drawSelectionOverlay()
}

watch(open, (isOpen) => {
  if (isOpen) {
    segmentName.value = ''
    segmentDescription.value = ''
    resetRange()
    void nextTick(() => {
      initMapIfReady()
    })
  } else {
    destroyMap()
  }
})

watch(
  () => indexedPoints.value.length,
  (count) => {
    if (open.value && count >= 2) {
      resetRange()
      void nextTick(() => {
        initMapIfReady()
      })
    }
  },
)

watch(mapContainerEl, (el) => {
  if (el && open.value && indexedPoints.value.length >= 2) {
    void nextTick(() => {
      initMapIfReady()
    })
  } else if (!el) {
    destroyMap()
  }
})

watch(selection, () => {
  drawSelectionOverlay()
})

onBeforeUnmount(() => {
  destroyMap()
})

function onSubmit(): void {
  const sel = selection.value
  if (!sel || !segmentName.value.trim()) return

  const input: CreateSegmentInput = {
    activityId: props.activityId,
    name: segmentName.value.trim(),
    description: segmentDescription.value.trim() || null,
    startIndex: sel.startIndex,
    endIndex: sel.endIndex,
  }

  createMutation.mutate(input, {
    onSuccess: (created) => {
      open.value = false
      toasts.success(t('analytics.segments.createSuccess'))
      emit('created', created)
    },
    onError: () => {
      toasts.error(t('analytics.segments.createError'))
    },
  })
}
</script>

<template>
  <FormDialog
    v-model:open="open"
    :title="t('analytics.segmentCreator.title')"
    :description="t('analytics.segmentCreator.description')"
    :submit-label="t('analytics.segmentCreator.submitButton')"
    :cancel-label="t('analytics.common.cancel')"
    :close-label="t('analytics.common.close')"
    :submitting="createMutation.isPending.value"
    :can-submit="canSubmit"
    content-class="sm:max-w-2xl"
    @submit="onSubmit"
  >
    <LoadingState
      v-if="streamsQuery.isPending.value"
      :label="t('analytics.segmentCreator.loadingTrack')"
    />

    <EmptyState
      v-else-if="indexedPoints.length < 2"
      :title="t('analytics.segmentCreator.noTrackTitle')"
      :description="t('analytics.segmentCreator.noTrackDescription')"
    >
      <template #icon>
        <Flag class="size-8" aria-hidden="true" />
      </template>
    </EmptyState>

    <div v-else class="flex flex-col gap-4">
      <!-- Interactive Canvas Map -->
      <div
        class="relative isolate h-64 w-full overflow-hidden rounded-input border border-border bg-muted"
      >
        <div
          ref="mapContainerEl"
          class="size-full"
          role="img"
          :aria-label="t('analytics.segmentCreator.mapLabel')"
        />
      </div>

      <!-- Live Segment Selection Stats -->
      <div
        v-if="selection"
        class="grid grid-cols-3 gap-2 rounded-input border border-border bg-muted/40 px-3 py-2 text-sm"
      >
        <div class="flex flex-col">
          <span class="text-caption">{{ t('analytics.segmentCreator.selectedDistance') }}</span>
          <span class="font-semibold text-foreground">
            {{ formatSegmentDistance(selection.distanceM) }}
          </span>
        </div>
        <div class="flex flex-col">
          <span class="text-caption">{{ t('analytics.segmentCreator.routeShare') }}</span>
          <span class="font-semibold text-foreground">
            {{ formatFixed(selection.sharePercent, 0) }}%
          </span>
        </div>
        <div class="flex flex-col">
          <span class="text-caption">{{ t('analytics.segmentCreator.selectedPoints') }}</span>
          <span class="font-semibold text-foreground">
            #{{ formatNumber(selection.startIndex) }} – #{{ formatNumber(selection.endIndex) }}
          </span>
        </div>
      </div>

      <!-- Start / End Range Sliders -->
      <div class="flex flex-col gap-3 rounded-input border border-border p-3">
        <div class="flex items-center justify-between gap-2">
          <Label for="segment-range-start" class="text-xs font-medium">
            {{ t('analytics.segmentCreator.startSlider') }}
            <span v-if="selection" class="ml-1 font-normal text-muted-foreground">
              (#{{ formatNumber(selection.startIndex) }})
            </span>
          </Label>
          <Button type="button" variant="ghost" size="sm" @click="resetRange">
            <RotateCcw class="size-3.5" aria-hidden="true" />
            <span>{{ t('analytics.segmentCreator.resetRange') }}</span>
          </Button>
        </div>
        <input
          id="segment-range-start"
          type="range"
          min="0"
          :max="maxStartPos"
          step="1"
          :value="startPos"
          :disabled="createMutation.isPending.value"
          class="w-full cursor-pointer accent-brand"
          @input="onStartSliderInput"
        />

        <div class="flex items-center justify-between gap-2">
          <Label for="segment-range-end" class="text-xs font-medium">
            {{ t('analytics.segmentCreator.endSlider') }}
            <span v-if="selection" class="ml-1 font-normal text-muted-foreground">
              (#{{ formatNumber(selection.endIndex) }})
            </span>
          </Label>
        </div>
        <input
          id="segment-range-end"
          type="range"
          min="1"
          :max="maxEndPos"
          step="1"
          :value="endPos"
          :disabled="createMutation.isPending.value"
          class="w-full cursor-pointer accent-brand"
          @input="onEndSliderInput"
        />
      </div>

      <!-- Name & Description Fields -->
      <div class="flex flex-col gap-3">
        <div class="flex flex-col gap-1.5">
          <Label for="interactive-segment-name">{{ t('analytics.segments.nameLabel') }}</Label>
          <input
            id="interactive-segment-name"
            v-model="segmentName"
            type="text"
            maxlength="200"
            :placeholder="t('analytics.segments.namePlaceholder')"
            :disabled="createMutation.isPending.value"
            :class="inputFieldClass"
          />
        </div>

        <div class="flex flex-col gap-1.5">
          <Label for="interactive-segment-description">
            {{ t('analytics.segments.descriptionLabel') }}
          </Label>
          <input
            id="interactive-segment-description"
            v-model="segmentDescription"
            type="text"
            maxlength="1000"
            :placeholder="t('analytics.segments.descriptionPlaceholder')"
            :disabled="createMutation.isPending.value"
            :class="inputFieldClass"
          />
        </div>
      </div>
    </div>
  </FormDialog>
</template>
