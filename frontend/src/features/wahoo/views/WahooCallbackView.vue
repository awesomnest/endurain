<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { useQueryClient } from '@tanstack/vue-query'
import { ExternalLink, LoaderCircle } from '@lucide/vue'

import { buttonVariants } from '@/components/ui/button'
import { useToasts } from '@/composables/useToasts'
import { wahooQueryKeys } from '@/features/wahoo/composables/useWahoo'
import { completeWahooLink } from '@/features/wahoo/services/wahoo'
import { queryKeys } from '@/services/queryKeys'

/**
 * Handles the Wahoo Cloud OAuth redirect (`/wahoo/callback`).
 * When `state` starts with `mob.`, hands off the callback parameters directly to the
 * mobile app deep link (`com.endurain.endurain:/integrations/wahoo/callback?...`).
 * Otherwise reads `code` and `state`, calls `POST /wahoo/link`, invalidates Wahoo
 * status + profile queries, shows a feedback toast, and returns to `settings-integrations`.
 */
const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const toasts = useToasts()
const queryClient = useQueryClient()

const mobileDeepLink = computed<string | null>(() => {
  const state = typeof route.query.state === 'string' ? route.query.state : ''
  if (!state.startsWith('mob.')) {
    return null
  }
  const params = new URLSearchParams()
  const code = typeof route.query.code === 'string' ? route.query.code : ''
  const oauthError = typeof route.query.error === 'string' ? route.query.error : ''
  if (code) params.set('code', code)
  params.set('state', state)
  if (oauthError) params.set('error', oauthError)
  return `com.endurain.endurain:/integrations/wahoo/callback?${params.toString()}`
})

onMounted(async () => {
  if (mobileDeepLink.value) {
    window.location.href = mobileDeepLink.value
    return
  }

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
  <div class="flex min-h-[50vh] flex-col items-center justify-center gap-4 px-4 text-center">
    <template v-if="mobileDeepLink">
      <LoaderCircle class="size-8 animate-spin text-muted-foreground" aria-hidden="true" />
      <div class="flex flex-col gap-1">
        <p class="text-body font-medium text-foreground">{{ t('wahoo.returningToApp') }}</p>
        <p class="text-caption text-muted-foreground">{{ t('wahoo.returnToAppHint') }}</p>
      </div>
      <a :href="mobileDeepLink" :class="buttonVariants({ variant: 'default' })">
        <span>{{ t('wahoo.returnToApp') }}</span>
        <ExternalLink class="size-4" aria-hidden="true" />
      </a>
    </template>
    <template v-else>
      <LoaderCircle class="size-8 animate-spin text-muted-foreground" aria-hidden="true" />
      <p class="text-body">{{ t('wahoo.completing') }}</p>
    </template>
  </div>
</template>
