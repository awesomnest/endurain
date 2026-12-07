<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { CheckCircle2, Images, LoaderCircle, Plug, Trash2, XCircle } from '@lucide/vue'

import type { ImmichTestResult } from '@/features/immich/types'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { useToasts } from '@/composables/useToasts'
import {
  useDeleteImmichConfigMutation,
  useImmichConfigQuery,
  useTestImmichConnectionMutation,
  useUpdateImmichConfigMutation,
} from '@/features/immich/composables/useImmich'

const { t } = useI18n()
const toasts = useToasts()

const configQuery = useImmichConfigQuery()
const updateMutation = useUpdateImmichConfigMutation()
const deleteMutation = useDeleteImmichConfigMutation()
const testMutation = useTestImmichConnectionMutation()

const config = computed(() => configQuery.data.value ?? null)
const isConfigured = computed(() => config.value?.configured ?? false)
const hasApiKey = computed(() => config.value?.hasApiKey ?? false)

const serverUrl = ref('')
const apiKey = ref('')
const timeBufferInput = ref('5')
const enabled = ref(true)
const testResult = ref<ImmichTestResult | null>(null)
const isDisconnectOpen = ref(false)
const formInitialized = ref(false)

watch(
  config,
  (next) => {
    if (!next) {
      return
    }
    if (!formInitialized.value || !updateMutation.isPending.value) {
      serverUrl.value = next.serverUrl ?? ''
      timeBufferInput.value = String(next.timeBufferMinutes ?? 5)
      enabled.value = next.configured ? next.enabled : true
      formInitialized.value = true
    }
  },
  { immediate: true },
)

const parsedTimeBuffer = computed(() => {
  const num = Number.parseInt(timeBufferInput.value, 10)
  if (!Number.isFinite(num)) {
    return 5
  }
  return Math.min(60, Math.max(0, num))
})

const canSave = computed(() => {
  const trimmedUrl = serverUrl.value.trim()
  if (!trimmedUrl) {
    return false
  }
  if (!isConfigured.value && !apiKey.value.trim()) {
    return false
  }
  return !updateMutation.isPending.value
})

const canTest = computed(() => {
  const hasUrl = Boolean(serverUrl.value.trim() || config.value?.serverUrl)
  const hasKey = Boolean(apiKey.value.trim() || hasApiKey.value)
  return hasUrl && hasKey && !testMutation.isPending.value
})

async function onSave(): Promise<void> {
  if (!canSave.value) {
    return
  }
  testResult.value = null
  try {
    await updateMutation.mutateAsync({
      serverUrl: serverUrl.value.trim(),
      apiKey: apiKey.value.trim() || null,
      enabled: enabled.value,
      timeBufferMinutes: parsedTimeBuffer.value,
    })
    apiKey.value = ''
    timeBufferInput.value = String(parsedTimeBuffer.value)
    toasts.success(t('immich.settings.saveSuccess'))
  } catch {
    toasts.error(t('immich.settings.saveError'))
  }
}

async function onTestConnection(): Promise<void> {
  if (!canTest.value) {
    return
  }
  testResult.value = null
  try {
    const result = await testMutation.mutateAsync({
      serverUrl: serverUrl.value.trim() || null,
      apiKey: apiKey.value.trim() || null,
    })
    testResult.value = result
  } catch {
    testResult.value = {
      ok: false,
      immichUserName: null,
      immichEmail: null,
      message: t('immich.settings.testError'),
    }
  }
}

async function confirmDisconnect(): Promise<void> {
  try {
    await deleteMutation.mutateAsync()
    isDisconnectOpen.value = false
    serverUrl.value = ''
    apiKey.value = ''
    timeBufferInput.value = '5'
    enabled.value = true
    testResult.value = null
    toasts.success(t('immich.settings.disconnectSuccess'))
  } catch {
    toasts.error(t('immich.settings.disconnectError'))
  }
}
</script>

<template>
  <Card class="flex flex-col gap-4">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="flex min-w-0 items-center gap-3">
        <div
          class="flex size-10 shrink-0 items-center justify-center rounded bg-info/15 text-info"
          aria-hidden="true"
        >
          <Images class="size-5" />
        </div>
        <div class="min-w-0">
          <div class="flex flex-wrap items-center gap-2">
            <h2 class="text-card-heading">{{ t('immich.settings.title') }}</h2>
            <Badge v-if="isConfigured && config?.enabled" variant="secondary">
              {{ t('immich.settings.connected') }}
            </Badge>
            <Badge v-else-if="isConfigured" variant="info">
              {{ t('immich.settings.paused') }}
            </Badge>
            <Badge v-else variant="outline">
              {{ t('immich.settings.notConnected') }}
            </Badge>
          </div>
          <p class="text-hint">{{ t('immich.settings.subtitle') }}</p>
        </div>
      </div>

      <div v-if="configQuery.isPending.value" class="flex items-center">
        <LoaderCircle class="size-4 animate-spin text-muted-foreground" aria-hidden="true" />
      </div>
    </div>

    <form v-if="!configQuery.isPending.value" class="flex flex-col gap-4" @submit.prevent="onSave">
      <div class="grid gap-3 sm:grid-cols-2">
        <div class="flex flex-col gap-1.5">
          <Label for="immich-server-url">{{ t('immich.settings.serverUrlLabel') }}</Label>
          <Input
            id="immich-server-url"
            v-model="serverUrl"
            type="url"
            autocomplete="url"
            :placeholder="t('immich.settings.serverUrlPlaceholder')"
          />
          <p class="text-hint">{{ t('immich.settings.serverUrlHint') }}</p>
        </div>

        <div class="flex flex-col gap-1.5">
          <Label for="immich-api-key">{{ t('immich.settings.apiKeyLabel') }}</Label>
          <Input
            id="immich-api-key"
            v-model="apiKey"
            type="password"
            autocomplete="off"
            :placeholder="
              hasApiKey
                ? t('immich.settings.apiKeySavedPlaceholder')
                : t('immich.settings.apiKeyPlaceholder')
            "
          />
          <p class="text-hint">{{ t('immich.settings.apiKeyHint') }}</p>
        </div>
      </div>

      <div class="grid gap-3 sm:grid-cols-2 sm:items-end">
        <div class="flex flex-col gap-1.5">
          <Label for="immich-time-buffer">{{ t('immich.settings.timeBufferLabel') }}</Label>
          <Input
            id="immich-time-buffer"
            v-model="timeBufferInput"
            type="number"
            min="0"
            max="60"
            step="1"
          />
          <p class="text-hint">{{ t('immich.settings.timeBufferHint') }}</p>
        </div>

        <div class="flex items-center justify-between rounded-input border border-border px-3 py-2">
          <div class="flex flex-col">
            <span class="text-meta font-medium text-foreground">
              {{ t('immich.settings.enabledLabel') }}
            </span>
            <span class="text-hint">{{ t('immich.settings.enabledHint') }}</span>
          </div>
          <Switch v-model="enabled" :aria-label="t('immich.settings.enabledLabel')" />
        </div>
      </div>

      <div
        v-if="testResult"
        role="status"
        class="flex items-start gap-2 rounded-input border px-3 py-2 text-sm"
        :class="
          testResult.ok
            ? 'border-success/30 bg-success/10 text-foreground'
            : 'border-destructive/30 bg-destructive/10 text-destructive'
        "
      >
        <CheckCircle2 v-if="testResult.ok" class="mt-0.5 size-4 shrink-0 text-success" />
        <XCircle v-else class="mt-0.5 size-4 shrink-0 text-destructive" />
        <div class="min-w-0">
          <p class="font-medium">
            {{
              testResult.ok && testResult.immichUserName
                ? t('immich.settings.testConnectedAs', {
                    name: testResult.immichUserName,
                  })
                : testResult.message
            }}
          </p>
          <p v-if="testResult.ok && testResult.immichEmail" class="text-hint">
            {{ testResult.immichEmail }}
          </p>
        </div>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2 pt-1">
        <div class="flex flex-wrap items-center gap-2">
          <Button type="submit" size="sm" :disabled="!canSave">
            <LoaderCircle
              v-if="updateMutation.isPending.value"
              class="size-4 animate-spin"
              aria-hidden="true"
            />
            <span>{{ t('immich.settings.saveButton') }}</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            :disabled="!canTest"
            @click="onTestConnection"
          >
            <LoaderCircle
              v-if="testMutation.isPending.value"
              class="size-4 animate-spin"
              aria-hidden="true"
            />
            <Plug v-else class="size-4" aria-hidden="true" />
            <span>{{ t('immich.settings.testButton') }}</span>
          </Button>
        </div>

        <Button
          v-if="isConfigured"
          type="button"
          variant="ghost"
          size="sm"
          class="text-destructive hover:bg-destructive/10 hover:text-destructive"
          :disabled="deleteMutation.isPending.value"
          @click="isDisconnectOpen = true"
        >
          <Trash2 class="size-4" aria-hidden="true" />
          <span>{{ t('immich.settings.disconnectButton') }}</span>
        </Button>
      </div>
    </form>

    <ConfirmDialog
      v-model:open="isDisconnectOpen"
      :title="t('immich.settings.disconnectTitle')"
      :description="t('immich.settings.disconnectDescription')"
      :confirm-label="t('immich.settings.disconnectButton')"
      :cancel-label="t('immich.settings.cancel')"
      :close-label="t('immich.settings.close')"
      :pending="deleteMutation.isPending.value"
      @confirm="confirmDisconnect"
    />
  </Card>
</template>
