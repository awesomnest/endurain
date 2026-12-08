<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { useQueryClient } from '@tanstack/vue-query'
import { ExternalLink, LoaderCircle } from '@lucide/vue'

import { buttonVariants } from '@/components/ui/button'
import { useToasts } from '@/composables/useToasts'
import { queryKeys } from '@/services/queryKeys'
import { HttpError } from '@/services/http'
import {
  completeStravaLink,
  STRAVA_SCOPE_INSUFFICIENT_TYPE,
} from '@/features/integrations/services/strava'

/**
 * Handles the Strava OAuth redirect. When `state` starts with `mob.`, hands off the
 * callback parameters directly to the mobile app deep link
 * (`com.endurain.endurain:/integrations/strava/callback?...`). Otherwise Strava sends
 * the browser back here with `state` + `code` + `scope`; we exchange them server-side,
 * refresh the profile so the integrations zone reflects the new link, then return to settings.
 */
const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const toasts = useToasts()
const client = useQueryClient()

const mobileDeepLink = computed<string | null>(() => {
  const state = typeof route.query.state === 'string' ? route.query.state : ''
  if (!state.startsWith('mob.')) {
    return null
  }
  const params = new URLSearchParams()
  const code = typeof route.query.code === 'string' ? route.query.code : ''
  const scope = typeof route.query.scope === 'string' ? route.query.scope : ''
  const oauthError = typeof route.query.error === 'string' ? route.query.error : ''
  if (code) params.set('code', code)
  params.set('state', state)
  if (scope) params.set('scope', scope)
  if (oauthError) params.set('error', oauthError)
  return `com.endurain.endurain:/integrations/strava/callback?${params.toString()}`
})

onMounted(async () => {
  if (mobileDeepLink.value) {
    window.location.href = mobileDeepLink.value
    return
  }

  const state = typeof route.query.state === 'string' ? route.query.state : ''
  const code = typeof route.query.code === 'string' ? route.query.code : ''
  const scope = typeof route.query.scope === 'string' ? route.query.scope : ''

  if (!state || !code || !scope) {
    toasts.error(t('settings.integrations.strava.connectError'))
    await router.replace({ name: 'settings-integrations' })
    return
  }

  try {
    await completeStravaLink(state, code, scope)
    await client.invalidateQueries({ queryKey: queryKeys.profile.all() })
    toasts.success(t('settings.integrations.strava.linkSuccess'))
  } catch (error) {
    const insufficientScope =
      error instanceof HttpError && error.type === STRAVA_SCOPE_INSUFFICIENT_TYPE
    toasts.error(
      t(
        insufficientScope
          ? 'settings.integrations.strava.scopeError'
          : 'settings.integrations.strava.connectError',
      ),
    )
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
        <p class="text-body font-medium text-foreground">
          {{ t('settings.integrations.strava.returningToApp') }}
        </p>
        <p class="text-caption text-muted-foreground">
          {{ t('settings.integrations.strava.returnToAppHint') }}
        </p>
      </div>
      <a :href="mobileDeepLink" :class="buttonVariants({ variant: 'default' })">
        <span>{{ t('settings.integrations.strava.returnToApp') }}</span>
        <ExternalLink class="size-4" aria-hidden="true" />
      </a>
    </template>
    <template v-else>
      <LoaderCircle class="size-8 animate-spin text-muted-foreground" aria-hidden="true" />
      <p class="text-body">{{ t('settings.integrations.strava.completing') }}</p>
    </template>
  </div>
</template>
