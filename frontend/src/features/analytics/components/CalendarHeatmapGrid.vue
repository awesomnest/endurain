<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { CalendarDay } from '@/features/analytics/types'

import { formatDistanceKm, formatDurationCompact } from '@/features/analytics/utils/formatters'

const props = defineProps<{
  year: number
  days: readonly CalendarDay[]
}>()

const { t } = useI18n()

interface GridCell {
  date: string
  level: 0 | 1 | 2 | 3 | 4
  activityCount: number
  distanceM: number
  movingTimeS: number
  inYear: boolean
}

const LEVEL_CLASSES: Record<0 | 1 | 2 | 3 | 4, string> = {
  0: 'bg-muted',
  1: 'bg-brand-light dark:bg-brand-dark-surface',
  2: 'bg-brand/45 dark:bg-brand/40',
  3: 'bg-brand/75 dark:bg-brand/70',
  4: 'bg-brand dark:bg-brand-dark-foreground',
}

/** Builds Sunday-aligned weeks spanning the target calendar year. */
const weeks = computed<GridCell[][]>(() => {
  const byDate = new Map<string, CalendarDay>()
  for (const day of props.days) {
    byDate.set(day.date, day)
  }

  const start = new Date(Date.UTC(props.year, 0, 1))
  const startOffset = start.getUTCDay()
  const cursor = new Date(start.getTime() - startOffset * 86_400_000)

  const end = new Date(Date.UTC(props.year, 11, 31))
  const endOffset = 6 - end.getUTCDay()
  const last = new Date(end.getTime() + endOffset * 86_400_000)

  const columns: GridCell[][] = []
  let currentWeek: GridCell[] = []

  while (cursor <= last) {
    const iso = cursor.toISOString().slice(0, 10)
    const inYear = cursor.getUTCFullYear() === props.year
    const entry = byDate.get(iso)
    currentWeek.push({
      date: iso,
      level: inYear && entry ? entry.level : 0,
      activityCount: entry?.activityCount ?? 0,
      distanceM: entry?.distanceM ?? 0,
      movingTimeS: entry?.movingTimeS ?? 0,
      inYear,
    })

    if (currentWeek.length === 7) {
      columns.push(currentWeek)
      currentWeek = []
    }
    cursor.setUTCDate(cursor.getUTCDate() + 1)
  }

  if (currentWeek.length > 0) {
    columns.push(currentWeek)
  }

  return columns
})

function cellTooltip(cell: GridCell): string {
  if (!cell.inYear) return ''
  if (cell.activityCount === 0) return `${cell.date}: 0`
  return `${cell.date}: ${cell.activityCount} · ${formatDistanceKm(cell.distanceM)} km · ${formatDurationCompact(cell.movingTimeS)}`
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="overflow-x-auto pb-1">
      <div class="inline-flex gap-1">
        <div v-for="(week, weekIndex) in weeks" :key="weekIndex" class="flex flex-col gap-1">
          <div
            v-for="cell in week"
            :key="cell.date"
            class="size-3 rounded-[2px] transition-colors"
            :class="cell.inYear ? LEVEL_CLASSES[cell.level] : 'opacity-0'"
            :title="cellTooltip(cell)"
          />
        </div>
      </div>
    </div>

    <div class="flex items-center justify-end gap-1.5 text-hint">
      <span>{{ t('analytics.rewind.less') }}</span>
      <span
        v-for="lvl in [0, 1, 2, 3, 4] as const"
        :key="lvl"
        class="inline-block size-3 rounded-[2px]"
        :class="LEVEL_CLASSES[lvl]"
      />
      <span>{{ t('analytics.rewind.more') }}</span>
    </div>
  </div>
</template>
