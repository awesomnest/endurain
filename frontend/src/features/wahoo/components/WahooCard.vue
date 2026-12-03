<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQueryClient } from '@tanstack/vue-query'
import { Bike, ChevronDown, LoaderCircle } from '@lucide/vue'

import type { DateRange } from '@/features/integrations/types'
import type { WahooClientInput } from '@/features/wahoo/types'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useToasts } from '@/composables/useToasts'
import RetrieveRangeDialog from '@/features/integrations/components/RetrieveRangeDialog.vue'
import { useRetrievalOutcome } from '@/features/integrations/composables/useIntegrations'
import WahooConnectDialog from '@/features/wahoo/components/WahooConnectDialog.vue'
import {
  useSetWahooClientMutation,
  useSyncWahooActivitiesMutation,
  useUnlinkWahooMutation,
  useWahooStatusQuery,
  wahooQueryKeys,
} from '@/features/wahoo/composables/useWahoo'
import { beginWahooState } from '@/features/wahoo/services/wahoo'
import { isStaleWrite } from '@/services/ifMatch'
import { formatMediumDateTime } from '@/utils/datetime'

const { t, locale } = useI18n()
const toasts = useToasts()
const queryClient = useQueryClient()
const retrieval = useRetrievalOutcome('Wahoo')

const statusQuery = useWahooStatusQuery()
const setClientMutation = useSetWahooClientMutation()
const syncMutation = useSyncWahooActivitiesMutation()
const unlinkMutation = useUnlinkWahooMutation()

const status = computed(() => statusQuery.data.value ?? null)
const isLinked = computed(() => status.value?.linked ?? false)
const isConfigured = computed(() => status.value?.clientConfigured ?? false)
const statusVersion = computed(() => status.value?.version ?? 0)

const isConnectOpen = ref(false)
const isSyncOpen = ref(false)
const isUnlinkOpen = ref(false)
const isConnecting = ref(false)

async function redirectToWahooOAuth(): Promise<void> {
  isConnecting.value = true
  try {
    const { authorizeUrl } = await beginWahooState()
    window.location.assign(authorizeUrl)
  } catch {
    isConnecting.value = false
    toasts.error(t('wahoo.connectError'))
  }
}

async function onSaveAndConnect(input: WahooClientInput): Promise<void> {
  isConnecting.value = true
  try {
    await setClientMutation.mutateAsync({ input, version: statusVersion.value })
    const { authorizeUrl } = await beginWahooState()
    window.location.assign(authorizeUrl)
  } catch (error) {
    isConnecting.value = false
    if (isStaleWrite(error)) {
      void queryClient.invalidateQueries({ queryKey: wahooQueryKeys.status() })
    }
    toasts.error(t('wahoo.connectError'))
  }
}

async function onSaveOnly(input: WahooClientInput): Promise<void> {
  try {
    await setClientMutation.mutateAsync({ input, version: statusVersion.value })
    isConnectOpen.value = false
    toasts.success(t('wahoo.credentialsSaved'))
  } catch (error) {
    if (isStaleWrite(error)) {
      void queryClient.invalidateQueries({ queryKey: wahooQueryKeys.status() })
    }
    toasts.error(t('wahoo.connectError'))
  }
}

function onLaunchOAuth(): void {
  if (!isConfigured.value) {
    isConnectOpen.value = true
    return
  }
  void redirectToWahooOAuth()
}

function onSyncActivities(range: DateRange): void {
  syncMutation.mutate(range, {
    onSuccess: (job) => {
      isSyncOpen.value = false
      toasts.info(t('wahoo.syncStarted'))
      void retrieval.follow(job.id)
    },
    onError: (error) => {
      if (!retrieval.resumeOnConflict(error)) {
        toasts.error(t('wahoo.syncError'))
      }
    },
  })
}

function confirmUnlink(): void {
  unlinkMutation.mutate(undefined, {
    onSuccess: () => {
      isUnlinkOpen.value = false
      toasts.success(t('wahoo.unlinkSuccess'))
    },
    onError: () => {
      toasts.error(t('wahoo.unlinkError'))
    },
  })
}
</script>

<template>
  <Card class="flex flex-wrap items-center justify-between gap-3">
    <div class="flex min-w-0 items-center gap-3">
      <div
        class="flex size-10 shrink-0 items-center justify-center rounded bg-info/15 text-info"
        aria-hidden="true"
      >
        <Bike class="size-5" />
      </div>
      <div class="min-w-0">
        <div class="flex flex-wrap items-center gap-2">
          <h2 class="text-card-heading">{{ t('wahoo.title') }}</h2>
          <Badge v-if="isLinked" variant="secondary">
            {{ t('wahoo.connected') }}
          </Badge>
          <Badge v-else-if="isConfigured" variant="info">
            {{ t('wahoo.configured') }}
          </Badge>
          <Badge v-else variant="outline">
            {{ t('wahoo.notConnected') }}
          </Badge>
        </div>
        <p class="text-hint">{{ t('wahoo.subtitle') }}</p>
        <p v-if="isLinked && status?.lastSyncedAt" class="text-hint">
          {{ t('wahoo.lastSync', { date: formatMediumDateTime(status.lastSyncedAt, locale) }) }}
        </p>
      </div>
    </div>

    <div v-if="statusQuery.isPending.value" class="flex items-center">
      <LoaderCircle class="size-4 animate-spin text-muted-foreground" aria-hidden="true" />
    </div>

    <div v-else-if="!isLinked" class="flex flex-wrap items-center gap-2">
      <Button variant="outline" size="sm" :disabled="isConnecting" @click="isConnectOpen = true">
        {{ t('wahoo.setupButton') }}
      </Button>
      <Button v-if="isConfigured" size="sm" :disabled="isConnecting" @click="onLaunchOAuth">
        <LoaderCircle v-if="isConnecting" class="size-4 animate-spin" aria-hidden="true" />
        <span>{{ t('wahoo.connectButton') }}</span>
      </Button>
    </div>

    <DropdownMenu v-else>
      <DropdownMenuTrigger as-child>
        <Button variant="outline" size="sm">
          {{ t('wahoo.options') }}
          <ChevronDown class="size-4" aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" class="w-56">
        <DropdownMenuItem @select="isSyncOpen = true">
          {{ t('wahoo.syncActivities') }}
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem @select="isConnectOpen = true">
          {{ t('wahoo.reconnectButton') }}
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          class="text-destructive hover:bg-destructive/10 hover:text-destructive focus:bg-destructive/10 focus:text-destructive data-[highlighted]:bg-destructive/10 data-[highlighted]:text-destructive"
          @select="isUnlinkOpen = true"
        >
          {{ t('wahoo.unlink') }}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>

    <WahooConnectDialog
      v-model:open="isConnectOpen"
      :pending="isConnecting || setClientMutation.isPending.value"
      @connect="onSaveAndConnect"
      @save-only="onSaveOnly"
    />

    <RetrieveRangeDialog
      v-model:open="isSyncOpen"
      :title="t('wahoo.syncDialogTitle')"
      :pending="syncMutation.isPending.value"
      @submit="onSyncActivities"
    />

    <ConfirmDialog
      v-model:open="isUnlinkOpen"
      :title="t('wahoo.unlinkTitle')"
      :description="t('wahoo.unlinkDescription')"
      :confirm-label="t('wahoo.unlink')"
      :cancel-label="t('wahoo.cancel')"
      :close-label="t('wahoo.close')"
      :pending="unlinkMutation.isPending.value"
      @confirm="confirmUnlink"
    />
  </Card>
</template>
