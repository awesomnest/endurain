<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink } from 'vue-router'
import { ExternalLink, Flag, Plus, RefreshCw, Trash2 } from '@lucide/vue'

import type { CreateSegmentInput, PrivateSegment } from '@/features/analytics/types'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { FormDialog } from '@/components/ui/form-dialog'
import { inputFieldClass } from '@/components/ui/input/fieldClasses'
import { Label } from '@/components/ui/label'
import { LoadingState } from '@/components/ui/loading-state'
import { useToasts } from '@/composables/useToasts'
import SegmentMapPreview from '@/features/analytics/components/SegmentMapPreview.vue'
import {
  useCreateSegmentMutation,
  useDeleteSegmentMutation,
  useRematchSegmentMutation,
  useSegmentEffortsQuery,
  useSegmentsQuery,
} from '@/features/analytics/composables/useAnalytics'
import { formatDistanceKm, formatDurationClock } from '@/features/analytics/utils/formatters'
import { formatMediumDate } from '@/utils/datetime'
import { formatNumber } from '@/utils/formatNumber'
import { toNumberOrNull } from '@/utils/number'

const { t, locale } = useI18n()
const toasts = useToasts()

const segmentsQuery = useSegmentsQuery()
const createMutation = useCreateSegmentMutation()
const deleteMutation = useDeleteSegmentMutation()
const rematchMutation = useRematchSegmentMutation()

const segments = computed(() => segmentsQuery.data.value ?? [])
const selectedSegmentId = ref<string | null>(null)

watch(
  segments,
  (list) => {
    if (list.length === 0) {
      selectedSegmentId.value = null
      return
    }
    const stillExists = list.some((seg) => seg.id === selectedSegmentId.value)
    if (!stillExists) {
      selectedSegmentId.value = list[0]?.id ?? null
    }
  },
  { immediate: true },
)

const selectedSegment = computed(
  () => segments.value.find((seg) => seg.id === selectedSegmentId.value) ?? null,
)

const effortsQuery = useSegmentEffortsQuery(selectedSegmentId)
const efforts = computed(() => effortsQuery.data.value ?? [])

/* Create Segment Dialog */
const isCreateOpen = ref(false)
const segmentName = ref('')
const segmentDescription = ref('')
const activityId = ref('')
const startIndex = ref<string | number>('0')
const endIndex = ref<string | number>('100')

const canCreate = computed(() => {
  if (!segmentName.value.trim() || !activityId.value.trim()) {
    return false
  }
  const start = toNumberOrNull(startIndex.value)
  const end = toNumberOrNull(endIndex.value)
  return (
    start !== null &&
    end !== null &&
    Number.isInteger(start) &&
    Number.isInteger(end) &&
    start >= 0 &&
    end > start
  )
})

function openCreateDialog(): void {
  segmentName.value = ''
  segmentDescription.value = ''
  activityId.value = ''
  startIndex.value = '0'
  endIndex.value = '100'
  isCreateOpen.value = true
}

function onCreateSubmit(): void {
  const start = toNumberOrNull(startIndex.value)
  const end = toNumberOrNull(endIndex.value)
  if (start === null || end === null || !activityId.value.trim()) return

  const input: CreateSegmentInput = {
    activityId: activityId.value.trim(),
    name: segmentName.value.trim(),
    description: segmentDescription.value.trim() || null,
    startIndex: Math.round(start),
    endIndex: Math.round(end),
  }

  createMutation.mutate(input, {
    onSuccess: (created) => {
      isCreateOpen.value = false
      selectedSegmentId.value = created.id
      toasts.success(t('analytics.segments.createSuccess'))
    },
    onError: () => {
      toasts.error(t('analytics.segments.createError'))
    },
  })
}

/* Delete Segment Dialog */
const deletingSegment = ref<PrivateSegment | null>(null)
const isDeleteOpen = computed({
  get: () => deletingSegment.value !== null,
  set: (value: boolean) => {
    if (!value) {
      deletingSegment.value = null
    }
  },
})

function confirmDelete(): void {
  const target = deletingSegment.value
  if (!target) return
  deleteMutation.mutate(target.id, {
    onSuccess: () => {
      deletingSegment.value = null
      toasts.success(t('analytics.segments.deleteSuccess'))
    },
    onError: () => {
      toasts.error(t('analytics.segments.deleteError'))
    },
  })
}

/* Rematch */
const rematchingId = ref<string | null>(null)

function onRematch(segment: PrivateSegment): void {
  rematchingId.value = segment.id
  rematchMutation.mutate(segment.id, {
    onSuccess: (result) => {
      rematchingId.value = null
      toasts.success(t('analytics.segments.rematchSuccess', { count: result.effortsMatched }))
    },
    onError: () => {
      rematchingId.value = null
      toasts.error(t('analytics.segments.rematchError'))
    },
  })
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- Header -->
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="flex flex-col gap-0.5">
        <h2 class="text-card-heading">{{ t('analytics.segments.title') }}</h2>
        <p class="text-body">{{ t('analytics.segments.subtitle') }}</p>
      </div>
      <Button size="sm" @click="openCreateDialog">
        <Plus class="size-4" aria-hidden="true" />
        <span>{{ t('analytics.segments.createButton') }}</span>
      </Button>
    </div>

    <Card v-if="segmentsQuery.isPending.value">
      <LoadingState :label="t('analytics.common.loading')" />
    </Card>

    <Card v-else-if="segmentsQuery.isError.value">
      <ErrorState
        :title="t('analytics.common.loadErrorTitle')"
        :description="t('analytics.common.loadErrorDescription')"
      >
        <template #action>
          <Button variant="outline" @click="() => segmentsQuery.refetch()">
            {{ t('analytics.common.retry') }}
          </Button>
        </template>
      </ErrorState>
    </Card>

    <Card v-else-if="segments.length === 0">
      <EmptyState
        :title="t('analytics.segments.emptyTitle')"
        :description="t('analytics.segments.emptyDescription')"
      >
        <template #icon>
          <Flag class="size-8" aria-hidden="true" />
        </template>
        <template #action>
          <Button size="sm" @click="openCreateDialog">
            <Plus class="size-4" aria-hidden="true" />
            <span>{{ t('analytics.segments.createButton') }}</span>
          </Button>
        </template>
      </EmptyState>
    </Card>

    <div v-else class="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,22rem)_minmax(0,1fr)]">
      <!-- Segment list -->
      <div class="flex flex-col gap-2">
        <Card
          v-for="seg in segments"
          :key="seg.id"
          padding="none"
          class="cursor-pointer transition-colors"
          :class="
            selectedSegmentId === seg.id
              ? 'border-brand ring-1 ring-brand/40'
              : 'hover:bg-accent/30'
          "
          @click="selectedSegmentId = seg.id"
        >
          <div class="flex flex-col gap-2 p-3.5">
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <p class="truncate text-item-title">{{ seg.name }}</p>
                <p class="text-hint">
                  {{ formatDistanceKm(seg.distanceM, 2) }} km ·
                  {{ formatNumber(Math.round(seg.elevationGainM)) }} m
                </p>
                <p v-if="seg.description" class="mt-0.5 truncate text-xs text-muted-foreground">
                  {{ seg.description }}
                </p>
              </div>
              <Badge variant="secondary">{{ seg.sportCategory }}</Badge>
            </div>

            <div class="flex items-center justify-end gap-1 pt-1" @click.stop>
              <Button
                variant="outline"
                size="sm"
                :disabled="rematchingId === seg.id"
                @click="onRematch(seg)"
              >
                <RefreshCw
                  class="size-3.5"
                  :class="rematchingId === seg.id ? 'animate-spin' : ''"
                  aria-hidden="true"
                />
                <span>
                  {{
                    rematchingId === seg.id
                      ? t('analytics.segments.rematching')
                      : t('analytics.segments.rematch')
                  }}
                </span>
              </Button>
              <Button
                variant="ghost"
                size="sm"
                class="text-destructive hover:bg-destructive/10 hover:text-destructive"
                :aria-label="t('analytics.common.delete')"
                @click="deletingSegment = seg"
              >
                <Trash2 class="size-4" aria-hidden="true" />
              </Button>
            </div>
          </div>
        </Card>
      </div>

      <!-- Selected segment details + map + effort history -->
      <Card v-if="selectedSegment" class="flex flex-col gap-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 class="text-section-heading">{{ selectedSegment.name }}</h3>
            <p class="text-hint">
              {{ formatDistanceKm(selectedSegment.distanceM, 2) }} km ·
              {{ formatNumber(Math.round(selectedSegment.elevationGainM)) }} m ·
              {{ t('analytics.segments.effortsCount', efforts.length) }}
            </p>
            <p v-if="selectedSegment.description" class="mt-1 text-body">
              {{ selectedSegment.description }}
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            :disabled="rematchingId === selectedSegment.id"
            @click="onRematch(selectedSegment)"
          >
            <RefreshCw
              class="size-4"
              :class="rematchingId === selectedSegment.id ? 'animate-spin' : ''"
              aria-hidden="true"
            />
            <span>{{ t('analytics.segments.rematch') }}</span>
          </Button>
        </div>

        <SegmentMapPreview
          v-if="selectedSegment.polyline"
          :encoded-polyline="selectedSegment.polyline"
        />

        <div class="flex flex-col gap-2">
          <h4 class="text-item-title">{{ t('analytics.segments.effortsTitle') }}</h4>

          <LoadingState
            v-if="effortsQuery.isPending.value"
            :label="t('analytics.common.loading')"
          />

          <EmptyState
            v-else-if="efforts.length === 0"
            variant="filtered"
            :title="t('analytics.segments.emptyEfforts')"
          />

          <div v-else class="overflow-x-auto">
            <table class="w-full border-collapse text-left text-sm">
              <thead>
                <tr class="border-b border-border text-caption">
                  <th class="py-2 pr-3 font-medium">{{ t('analytics.segments.rankColumn') }}</th>
                  <th class="px-3 py-2 font-medium">{{ t('analytics.segments.dateColumn') }}</th>
                  <th class="px-3 py-2 font-medium">
                    {{ t('analytics.segments.activityColumn') }}
                  </th>
                  <th class="px-3 py-2 font-medium">{{ t('analytics.segments.timeColumn') }}</th>
                  <th class="px-3 py-2 font-medium">{{ t('analytics.segments.avgHrColumn') }}</th>
                  <th class="py-2 pl-3 text-right font-medium">
                    {{ t('analytics.segments.avgPowerColumn') }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="effort in efforts"
                  :key="effort.id"
                  class="border-b border-border/60 last:border-b-0"
                >
                  <td class="py-2.5 pr-3">
                    <div class="flex items-center gap-1.5">
                      <span class="font-medium text-foreground">#{{ effort.rank }}</span>
                      <Badge v-if="effort.isPr" variant="default">
                        {{ t('analytics.segments.prBadge') }}
                      </Badge>
                    </div>
                  </td>
                  <td class="px-3 py-2.5 text-hint">
                    {{ formatMediumDate(effort.achievedAt, locale) || effort.achievedAt }}
                  </td>
                  <td class="px-3 py-2.5">
                    <RouterLink
                      :to="{ name: 'activity', params: { id: effort.activityId } }"
                      class="inline-flex items-center gap-1 text-foreground underline-offset-4 hover:text-brand-mid hover:underline dark:hover:text-brand-dark-foreground"
                    >
                      <span>{{ t('analytics.common.viewActivity') }}</span>
                      <ExternalLink class="size-3.5 shrink-0 opacity-70" aria-hidden="true" />
                    </RouterLink>
                  </td>
                  <td class="px-3 py-2.5 font-semibold text-foreground">
                    {{ formatDurationClock(effort.elapsedSeconds) }}
                  </td>
                  <td class="px-3 py-2.5 text-foreground">
                    {{ effort.averageHr !== null ? `${Math.round(effort.averageHr)} bpm` : '—' }}
                  </td>
                  <td class="py-2.5 pl-3 text-right text-foreground">
                    {{
                      effort.averagePower !== null ? `${Math.round(effort.averagePower)} W` : '—'
                    }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </Card>

      <Card v-else>
        <EmptyState variant="filtered" :title="t('analytics.segments.selectPrompt')" />
      </Card>
    </div>

    <!-- Create Segment Dialog -->
    <FormDialog
      v-model:open="isCreateOpen"
      :title="t('analytics.segments.createTitle')"
      :description="t('analytics.segments.createDescription')"
      :submit-label="t('analytics.segments.createButton')"
      :cancel-label="t('analytics.common.cancel')"
      :close-label="t('analytics.common.close')"
      :submitting="createMutation.isPending.value"
      :can-submit="canCreate"
      @submit="onCreateSubmit"
    >
      <div class="flex flex-col gap-3">
        <div class="flex flex-col gap-1.5">
          <Label for="segment-name">{{ t('analytics.segments.nameLabel') }}</Label>
          <input
            id="segment-name"
            v-model="segmentName"
            type="text"
            maxlength="200"
            :placeholder="t('analytics.segments.namePlaceholder')"
            :disabled="createMutation.isPending.value"
            :class="inputFieldClass"
          />
        </div>

        <div class="flex flex-col gap-1.5">
          <Label for="segment-activity-id">{{ t('analytics.segments.activityIdLabel') }}</Label>
          <input
            id="segment-activity-id"
            v-model="activityId"
            type="text"
            autocomplete="off"
            :placeholder="t('analytics.segments.activityIdPlaceholder')"
            :disabled="createMutation.isPending.value"
            :class="inputFieldClass"
          />
        </div>

        <div class="flex flex-col gap-1.5">
          <Label for="segment-description">{{ t('analytics.segments.descriptionLabel') }}</Label>
          <input
            id="segment-description"
            v-model="segmentDescription"
            type="text"
            maxlength="1000"
            :placeholder="t('analytics.segments.descriptionPlaceholder')"
            :disabled="createMutation.isPending.value"
            :class="inputFieldClass"
          />
        </div>

        <div class="grid grid-cols-2 gap-3">
          <div class="flex flex-col gap-1.5">
            <Label for="segment-start-idx">{{ t('analytics.segments.startIndexLabel') }}</Label>
            <input
              id="segment-start-idx"
              v-model="startIndex"
              type="number"
              min="0"
              step="1"
              :disabled="createMutation.isPending.value"
              :class="inputFieldClass"
            />
          </div>
          <div class="flex flex-col gap-1.5">
            <Label for="segment-end-idx">{{ t('analytics.segments.endIndexLabel') }}</Label>
            <input
              id="segment-end-idx"
              v-model="endIndex"
              type="number"
              min="1"
              step="1"
              :disabled="createMutation.isPending.value"
              :class="inputFieldClass"
            />
          </div>
        </div>
      </div>
    </FormDialog>

    <!-- Delete Segment Dialog -->
    <ConfirmDialog
      v-model:open="isDeleteOpen"
      :title="t('analytics.segments.deleteTitle')"
      :description="
        t('analytics.segments.deleteDescription', { name: deletingSegment?.name ?? '' })
      "
      :confirm-label="t('analytics.common.delete')"
      :cancel-label="t('analytics.common.cancel')"
      :close-label="t('analytics.common.close')"
      :pending="deleteMutation.isPending.value"
      @confirm="confirmDelete"
    />
  </div>
</template>
