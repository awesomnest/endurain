<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQueryClient } from '@tanstack/vue-query'
import { Pencil, Plus, SlidersHorizontal, Trash2 } from '@lucide/vue'

import type { AthleteSetting, AthleteSettingInput } from '@/features/analytics/types'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { EmptyState } from '@/components/ui/empty-state'
import { FormDialog } from '@/components/ui/form-dialog'
import { inputFieldClass } from '@/components/ui/input/fieldClasses'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { useToasts } from '@/composables/useToasts'
import {
  analyticsQueryKeys,
  useAthleteSettingsQuery,
  useCreateAthleteSettingMutation,
  useDeleteAthleteSettingMutation,
  useUpdateAthleteSettingMutation,
} from '@/features/analytics/composables/useAnalytics'
import { formatPaceMinSec, parsePaceToSecPerKm } from '@/features/analytics/utils/formatters'
import { isStaleWrite } from '@/services/ifMatch'
import { formatMediumDate, todayIsoDate } from '@/utils/datetime'
import { formatFixed, formatNumber } from '@/utils/formatNumber'
import { toNumberOrNull } from '@/utils/number'

const { t, locale } = useI18n()
const toasts = useToasts()
const queryClient = useQueryClient()

const settingsQuery = useAthleteSettingsQuery()
const createMutation = useCreateAthleteSettingMutation()
const updateMutation = useUpdateAthleteSettingMutation()
const deleteMutation = useDeleteAthleteSettingMutation()

const settings = computed(() => settingsQuery.data.value ?? [])

const isFormOpen = ref(false)
const editingSetting = ref<AthleteSetting | null>(null)
const deletingSetting = ref<AthleteSetting | null>(null)
const isDeleteOpen = computed({
  get: () => deletingSetting.value !== null,
  set: (value: boolean) => {
    if (!value) {
      deletingSetting.value = null
    }
  },
})

const effectiveFrom = ref(todayIsoDate())
const maxHr = ref<string | number>('190')
const restingHr = ref<string | number>('60')
const lthr = ref<string | number>('')
const ftpWatts = ref<string | number>('')
const runningThresholdPace = ref('')
const weightKg = ref<string | number>('')

const isSubmitting = computed(
  () => createMutation.isPending.value || updateMutation.isPending.value,
)

const canSubmit = computed(() => {
  if (effectiveFrom.value.trim().length === 0) return false
  const parsedMaxHr = toNumberOrNull(maxHr.value)
  const parsedRestingHr = toNumberOrNull(restingHr.value)
  if (
    parsedMaxHr === null ||
    parsedRestingHr === null ||
    !Number.isInteger(parsedMaxHr) ||
    !Number.isInteger(parsedRestingHr) ||
    parsedMaxHr < 100 ||
    parsedMaxHr > 250 ||
    parsedRestingHr < 25 ||
    parsedRestingHr > 150 ||
    parsedRestingHr >= parsedMaxHr
  ) {
    return false
  }
  const parsedLthr = toNumberOrNull(lthr.value)
  if (
    parsedLthr !== null &&
    (!Number.isInteger(parsedLthr) ||
      parsedLthr < 80 ||
      parsedLthr > 240 ||
      parsedLthr <= parsedRestingHr ||
      parsedLthr > parsedMaxHr)
  ) {
    return false
  }
  return true
})

function openAddDialog(): void {
  editingSetting.value = null
  effectiveFrom.value = todayIsoDate()
  maxHr.value = '190'
  restingHr.value = '60'
  lthr.value = ''
  ftpWatts.value = ''
  runningThresholdPace.value = ''
  weightKg.value = ''
  isFormOpen.value = true
}

function openEditDialog(item: AthleteSetting): void {
  editingSetting.value = item
  effectiveFrom.value = item.effectiveFrom
  maxHr.value = item.maxHr
  restingHr.value = item.restingHr
  lthr.value = item.lthr ?? ''
  ftpWatts.value = item.ftpWatts ?? ''
  runningThresholdPace.value =
    item.runningThresholdPaceSecKm !== null ? formatPaceMinSec(item.runningThresholdPaceSecKm) : ''
  weightKg.value = item.weightKg ?? ''
  isFormOpen.value = true
}

function buildInput(target: AthleteSetting | null): AthleteSettingInput | null {
  const parsedMaxHr = toNumberOrNull(maxHr.value)
  const parsedRestingHr = toNumberOrNull(restingHr.value)
  if (parsedMaxHr === null || parsedRestingHr === null) {
    return null
  }
  return {
    effectiveFrom: effectiveFrom.value,
    maxHr: Math.round(parsedMaxHr),
    restingHr: Math.round(parsedRestingHr),
    lthr: toNumberOrNull(lthr.value),
    ftpWatts: toNumberOrNull(ftpWatts.value),
    runningThresholdPaceSecKm: parsePaceToSecPerKm(runningThresholdPace.value),
    weightKg: toNumberOrNull(weightKg.value),
    hrZonesJson: target?.hrZonesJson ?? null,
    powerZonesJson: target?.powerZonesJson ?? null,
    paceZonesJson: target?.paceZonesJson ?? null,
  }
}

function onSubmit(): void {
  const target = editingSetting.value
  const input = buildInput(target)
  if (!input) return

  if (target) {
    updateMutation.mutate(
      { id: target.id, input, version: target.version },
      {
        onSuccess: () => {
          isFormOpen.value = false
          toasts.success(t('analytics.athleteSettings.updateSuccess'))
        },
        onError: (error) => {
          if (isStaleWrite(error)) {
            void queryClient.invalidateQueries({ queryKey: analyticsQueryKeys.athleteSettings() })
          }
          toasts.error(t('analytics.athleteSettings.saveError'))
        },
      },
    )
  } else {
    createMutation.mutate(input, {
      onSuccess: () => {
        isFormOpen.value = false
        toasts.success(t('analytics.athleteSettings.createSuccess'))
      },
      onError: () => {
        toasts.error(t('analytics.athleteSettings.saveError'))
      },
    })
  }
}

function confirmDelete(): void {
  const target = deletingSetting.value
  if (!target) return
  deleteMutation.mutate(target.id, {
    onSuccess: () => {
      deletingSetting.value = null
      toasts.success(t('analytics.athleteSettings.deleteSuccess'))
    },
    onError: () => {
      toasts.error(t('analytics.athleteSettings.deleteError'))
    },
  })
}
</script>

<template>
  <Card class="flex flex-col gap-4">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="flex flex-col gap-0.5">
        <h2 class="text-section-heading">{{ t('analytics.athleteSettings.title') }}</h2>
        <p class="text-hint">{{ t('analytics.athleteSettings.subtitle') }}</p>
      </div>
      <Button size="sm" @click="openAddDialog">
        <Plus class="size-4" aria-hidden="true" />
        <span>{{ t('analytics.athleteSettings.addButton') }}</span>
      </Button>
    </div>

    <div v-if="settingsQuery.isPending.value" class="flex flex-col gap-2" aria-busy="true">
      <Skeleton v-for="n in 3" :key="n" class="h-10 w-full" />
    </div>

    <EmptyState
      v-else-if="settings.length === 0"
      :title="t('analytics.athleteSettings.emptyTitle')"
      :description="t('analytics.athleteSettings.emptyDescription')"
    >
      <template #icon>
        <SlidersHorizontal class="size-8" aria-hidden="true" />
      </template>
      <template #action>
        <Button size="sm" variant="outline" @click="openAddDialog">
          <Plus class="size-4" aria-hidden="true" />
          <span>{{ t('analytics.athleteSettings.addButton') }}</span>
        </Button>
      </template>
    </EmptyState>

    <div v-else class="overflow-x-auto">
      <table class="w-full border-collapse text-left text-sm">
        <thead>
          <tr class="border-b border-border text-caption">
            <th class="py-2 pr-3 font-medium">
              {{ t('analytics.athleteSettings.effectiveDate') }}
            </th>
            <th class="px-3 py-2 font-medium">{{ t('analytics.athleteSettings.maxHr') }}</th>
            <th class="px-3 py-2 font-medium">{{ t('analytics.athleteSettings.restingHr') }}</th>
            <th class="px-3 py-2 font-medium">{{ t('analytics.athleteSettings.lthr') }}</th>
            <th class="px-3 py-2 font-medium">{{ t('analytics.athleteSettings.ftp') }}</th>
            <th class="px-3 py-2 font-medium">
              {{ t('analytics.athleteSettings.runThresholdPace') }}
            </th>
            <th class="px-3 py-2 font-medium">{{ t('analytics.athleteSettings.weight') }}</th>
            <th class="py-2 pl-3 text-right font-medium">
              {{ t('analytics.athleteSettings.actions') }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="item in settings"
            :key="item.id"
            class="border-b border-border/60 last:border-b-0"
          >
            <td class="py-2.5 pr-3 font-medium text-foreground">
              {{ formatMediumDate(item.effectiveFrom, locale, 'UTC') || item.effectiveFrom }}
            </td>
            <td class="px-3 py-2.5 text-foreground">
              {{ `${formatNumber(item.maxHr)} ${t('analytics.athleteSettings.bpmUnit')}` }}
            </td>
            <td class="px-3 py-2.5 text-foreground">
              {{ `${formatNumber(item.restingHr)} ${t('analytics.athleteSettings.bpmUnit')}` }}
            </td>
            <td class="px-3 py-2.5 text-foreground">
              {{
                item.lthr !== null
                  ? `${formatNumber(item.lthr)} ${t('analytics.athleteSettings.bpmUnit')}`
                  : '—'
              }}
            </td>
            <td class="px-3 py-2.5 text-foreground">
              {{
                item.ftpWatts !== null
                  ? `${formatNumber(item.ftpWatts)} ${t('analytics.athleteSettings.wattsUnit')}`
                  : '—'
              }}
            </td>
            <td class="px-3 py-2.5 text-foreground">
              {{
                item.runningThresholdPaceSecKm !== null
                  ? `${formatPaceMinSec(item.runningThresholdPaceSecKm)} ${t('analytics.athleteSettings.paceUnit')}`
                  : '—'
              }}
            </td>
            <td class="px-3 py-2.5 text-foreground">
              {{
                item.weightKg !== null
                  ? `${formatFixed(item.weightKg, 1)} ${t('analytics.athleteSettings.kgUnit')}`
                  : '—'
              }}
            </td>
            <td class="py-2.5 pl-3 text-right">
              <div class="inline-flex items-center gap-1">
                <Button
                  variant="ghost"
                  size="sm"
                  :aria-label="t('analytics.common.edit')"
                  @click="openEditDialog(item)"
                >
                  <Pencil class="size-4" aria-hidden="true" />
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  class="text-destructive hover:bg-destructive/10 hover:text-destructive"
                  :aria-label="t('analytics.common.delete')"
                  @click="deletingSetting = item"
                >
                  <Trash2 class="size-4" aria-hidden="true" />
                </Button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <FormDialog
      v-model:open="isFormOpen"
      :title="
        editingSetting
          ? t('analytics.athleteSettings.editTitle')
          : t('analytics.athleteSettings.addTitle')
      "
      :description="t('analytics.athleteSettings.dialogDescription')"
      :submit-label="t('analytics.common.save')"
      :cancel-label="t('analytics.common.cancel')"
      :close-label="t('analytics.common.close')"
      :submitting="isSubmitting"
      :can-submit="canSubmit"
      @submit="onSubmit"
    >
      <div class="flex flex-col gap-3">
        <div class="flex flex-col gap-1.5">
          <Label for="athlete-effective-date">
            {{ t('analytics.athleteSettings.effectiveDate') }}
          </Label>
          <input
            id="athlete-effective-date"
            v-model="effectiveFrom"
            type="date"
            required
            :disabled="isSubmitting"
            :class="inputFieldClass"
          />
        </div>

        <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div class="flex flex-col gap-1.5">
            <Label for="athlete-max-hr">
              {{ t('analytics.athleteSettings.maxHr') }} ({{
                t('analytics.athleteSettings.bpmUnit')
              }})
            </Label>
            <input
              id="athlete-max-hr"
              v-model="maxHr"
              type="number"
              required
              min="100"
              max="250"
              step="1"
              :disabled="isSubmitting"
              :class="inputFieldClass"
            />
          </div>
          <div class="flex flex-col gap-1.5">
            <Label for="athlete-resting-hr">
              {{ t('analytics.athleteSettings.restingHr') }} ({{
                t('analytics.athleteSettings.bpmUnit')
              }})
            </Label>
            <input
              id="athlete-resting-hr"
              v-model="restingHr"
              type="number"
              required
              min="25"
              max="150"
              step="1"
              :disabled="isSubmitting"
              :class="inputFieldClass"
            />
          </div>
          <div class="flex flex-col gap-1.5">
            <Label for="athlete-lthr">
              {{ t('analytics.athleteSettings.lthr') }} ({{
                t('analytics.athleteSettings.bpmUnit')
              }})
            </Label>
            <input
              id="athlete-lthr"
              v-model="lthr"
              type="number"
              min="80"
              max="240"
              step="1"
              :disabled="isSubmitting"
              :class="inputFieldClass"
            />
          </div>
        </div>

        <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div class="flex flex-col gap-1.5">
            <Label for="athlete-ftp">
              {{ t('analytics.athleteSettings.ftp') }} ({{
                t('analytics.athleteSettings.wattsUnit')
              }})
            </Label>
            <input
              id="athlete-ftp"
              v-model="ftpWatts"
              type="number"
              min="50"
              max="1000"
              step="1"
              :disabled="isSubmitting"
              :class="inputFieldClass"
            />
          </div>
          <div class="flex flex-col gap-1.5">
            <Label for="athlete-pace">
              {{ t('analytics.athleteSettings.runThresholdPace') }}
              ({{ t('analytics.athleteSettings.paceUnit') }})
            </Label>
            <input
              id="athlete-pace"
              v-model="runningThresholdPace"
              type="text"
              :placeholder="t('analytics.athleteSettings.pacePlaceholder')"
              :disabled="isSubmitting"
              :class="inputFieldClass"
            />
          </div>
          <div class="flex flex-col gap-1.5">
            <Label for="athlete-weight">
              {{ t('analytics.athleteSettings.weight') }} ({{
                t('analytics.athleteSettings.kgUnit')
              }})
            </Label>
            <input
              id="athlete-weight"
              v-model="weightKg"
              type="number"
              step="0.1"
              min="20"
              max="300"
              :disabled="isSubmitting"
              :class="inputFieldClass"
            />
          </div>
        </div>
      </div>
    </FormDialog>

    <ConfirmDialog
      v-model:open="isDeleteOpen"
      :title="t('analytics.athleteSettings.deleteTitle')"
      :description="
        t('analytics.athleteSettings.deleteDescription', {
          date: deletingSetting
            ? formatMediumDate(deletingSetting.effectiveFrom, locale, 'UTC') ||
              deletingSetting.effectiveFrom
            : '',
        })
      "
      :confirm-label="t('analytics.common.delete')"
      :cancel-label="t('analytics.common.cancel')"
      :close-label="t('analytics.common.close')"
      :pending="deleteMutation.isPending.value"
      @confirm="confirmDelete"
    />
  </Card>
</template>
