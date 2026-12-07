<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Chart, ChartConfiguration } from 'chart.js'

import { useTheme } from '@/composables/useTheme'

const props = withDefaults(
  defineProps<{
    /** Chart.js configuration to render. */
    config: ChartConfiguration
    /** Accessible label describing the chart canvas. */
    label: string
    /** Tailwind height class applied to the chart wrapper. */
    heightClass?: string
  }>(),
  { heightClass: 'h-72' },
)

const { theme } = useTheme()
const canvasEl = ref<HTMLCanvasElement | null>(null)
let chartInstance: Chart | null = null
let chartCtor: (typeof import('chart.js/auto'))['default'] | null = null
let isDisposed = false

function applyChartThemeDefaults(ctor: (typeof import('chart.js/auto'))['default']): void {
  const isDark = theme.value === 'dark'
  ctor.defaults.color = isDark ? '#9ca3af' : '#4b5563'
  ctor.defaults.borderColor = isDark ? 'rgba(55, 65, 81, 0.55)' : 'rgba(229, 231, 235, 0.85)'
}

async function renderChart(): Promise<void> {
  if (isDisposed || !canvasEl.value) {
    return
  }

  if (!chartCtor) {
    const mod = await import('chart.js/auto')
    chartCtor = mod.default
  }

  if (isDisposed || !canvasEl.value) {
    return
  }

  applyChartThemeDefaults(chartCtor)

  if (chartInstance) {
    chartInstance.destroy()
    chartInstance = null
  }

  chartInstance = new chartCtor(canvasEl.value, props.config)
}

onMounted(() => {
  void renderChart()
})

watch(
  [() => props.config, theme],
  () => {
    void renderChart()
  },
  { deep: false },
)

onBeforeUnmount(() => {
  isDisposed = true
  if (chartInstance) {
    chartInstance.destroy()
    chartInstance = null
  }
})
</script>

<template>
  <div class="relative w-full" :class="props.heightClass">
    <canvas ref="canvasEl" role="img" :aria-label="props.label" />
  </div>
</template>
