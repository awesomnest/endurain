<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Chart, ChartConfiguration } from 'chart.js'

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

const canvasEl = ref<HTMLCanvasElement | null>(null)
let chartInstance: Chart | null = null
let chartCtor: (typeof import('chart.js/auto'))['default'] | null = null
let isDisposed = false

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
  () => props.config,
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
