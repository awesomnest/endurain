<script setup lang="ts">
import { onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { useQueryClient } from '@tanstack/vue-query'
import { LoaderCircle } from '@lucide/vue'

import { useToasts } from '@/composables/useToasts'
import { wahooQueryKeys } from '@/features/wahoo/composables/useWahoo'
import { completeWahooLink } from '@/features/wahoo/services/wahoo'
import { queryKeys } from '@/services/queryKeys'

/**
 * Handles the Wahoo Cloud OAuth redirect (`/wahoo/callback`).
 * Reads `code` and `state` from query parameters, calls `POST /wahoo/link`,
 * invalidates Wahoo status + profile queries, shows feedback toast, and
 * returns the user to `settings-integrations`.
 */
const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const toasts = useToasts()
const queryClient = useQueryClient()

onMounted(async () => {
  const code = typeof route.query.code === 'string' ? route.query.code : ''
  const state = typeof route.query.state === 'string' ? route.query.state : ''
  const oauthError = typeof route.query.error === 'string' ? route.query.error : ''

  if (oauthError || !code || !state) {
    toasts.error(t('wahoo.linkError'))
    await router.replace({ name: 'settings-integrations' })
    return
  }

  try {
    await completeWahooLink(code, state)
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: wahooQueryKeys.all() }),
      queryClient.invalidateQueries({ queryKey: queryKeys.profile.all() }),
    ])
    toasts.success(t('wahoo.linkSuccess'))
  } catch {
    toasts.error(t('wahoo.linkError'))
  } finally {
    await router.replace({ name: 'settings-integrations' })
  }
})
</script>

<template>
  <div class="flex min-h-[50vh] flex-col items-center justify-center gap-3">
    <LoaderCircle class="size-8 animate-spin text-muted-foreground" aria-hidden="true" />
    <p class="text-body">{{ t('wahoo.completing') }}</p>
  </div>
</template>
