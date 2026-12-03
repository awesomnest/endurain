<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

import { useAppConfig } from '@/features/config/composables/useAppConfig'
import { computeTracksBounds, decodePolyline } from '@/features/analytics/utils/polyline'
import { themeColor } from '@/lib/themeColor'

const props = defineProps<{
  /** Encoded Google polyline for the segment route. */
  encodedPolyline: string
}>()

const { t } = useI18n()
const { config } = useAppConfig()

const containerEl = ref<HTMLElement | null>(null)
let mapInstance: L.Map | null = null
let layerGroup: L.LayerGroup | null = null
let canvasRenderer: L.Canvas | null = null

function drawSegment(): void {
  if (!mapInstance || !layerGroup || !canvasRenderer) {
    return
  }
  layerGroup.clearLayers()

  const points = decodePolyline(props.encodedPolyline)
  if (points.length === 0) {
    mapInstance.setView([0, 0], 2)
    return
  }

  L.polyline(points, {
    renderer: canvasRenderer,
    color: themeColor('--color-brand'),
    weight: 4,
    opacity: 0.9,
  }).addTo(layerGroup)

  const start = points[0]
  const finish = points[points.length - 1]
  if (start) {
    L.circleMarker(start, {
      renderer: canvasRenderer,
      radius: 6,
      color: '#ffffff',
      weight: 2,
      fillColor: themeColor('--color-goal'),
      fillOpacity: 1,
    }).addTo(layerGroup)
  }
  if (finish) {
    L.circleMarker(finish, {
      renderer: canvasRenderer,
      radius: 6,
      color: '#ffffff',
      weight: 2,
      fillColor: themeColor('--color-hr'),
      fillOpacity: 1,
    }).addTo(layerGroup)
  }

  const bounds = computeTracksBounds([points])
  if (bounds) {
    mapInstance.fitBounds(bounds, { padding: [20, 20] })
  }
}

onMounted(() => {
  if (!containerEl.value) return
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
  drawSegment()
})

watch(() => props.encodedPolyline, drawSegment)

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
  <div
    class="relative isolate h-56 w-full overflow-hidden rounded-input border border-border bg-muted"
  >
    <div
      ref="containerEl"
      class="size-full"
      role="img"
      :aria-label="t('analytics.segments.previewTitle')"
    />
  </div>
</template>
