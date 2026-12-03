<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, Copy } from '@lucide/vue'

import type { WahooClientInput } from '@/features/wahoo/types'

import { Button } from '@/components/ui/button'
import { FormDialog } from '@/components/ui/form-dialog'
import { inputFieldClass } from '@/components/ui/input/fieldClasses'
import { Label } from '@/components/ui/label'
import { useToasts } from '@/composables/useToasts'
import PasswordInput from '@/features/security/components/PasswordInput.vue'
import { getWahooRedirectUri } from '@/features/wahoo/services/wahoo'

const open = defineModel<boolean>('open', { required: true })

const props = defineProps<{
  /** Pre-populated Wahoo client id when already configured. */
  initialClientId?: string | null
  /** Whether saving or launching OAuth is currently in flight. */
  pending: boolean
}>()

const emit = defineEmits<{
  /** Saves client credentials and immediately launches Wahoo OAuth. */
  connect: [input: WahooClientInput]
  /** Saves client credentials without launching OAuth yet. */
  saveOnly: [input: WahooClientInput]
}>()

const { t } = useI18n()
const toasts = useToasts()

const clientId = ref('')
const clientSecret = ref('')
const copied = ref(false)

const redirectUri = computed(() => getWahooRedirectUri())
const canSubmit = computed(
  () => clientId.value.trim().length > 0 && clientSecret.value.trim().length > 0,
)

watch(
  open,
  (isOpen) => {
    if (isOpen) {
      clientId.value = props.initialClientId ?? ''
      clientSecret.value = ''
      copied.value = false
    }
  },
  { immediate: true },
)

async function copyRedirectUri(): Promise<void> {
  try {
    await navigator.clipboard.writeText(redirectUri.value)
    copied.value = true
    toasts.success(t('wahoo.copiedRedirectUri'))
    window.setTimeout(() => {
      copied.value = false
    }, 2000)
  } catch {
    // Clipboard access may be blocked in non-HTTPS contexts; users can still copy manually.
  }
}

function onSubmit(): void {
  if (!canSubmit.value) return
  emit('connect', {
    clientId: clientId.value.trim(),
    clientSecret: clientSecret.value.trim(),
  })
}

function onSaveOnly(): void {
  if (!canSubmit.value) return
  emit('saveOnly', {
    clientId: clientId.value.trim(),
    clientSecret: clientSecret.value.trim(),
  })
}
</script>

<template>
  <FormDialog
    v-model:open="open"
    :title="t('wahoo.connectTitle')"
    :description="t('wahoo.connectDescription')"
    :submit-label="t('wahoo.saveAndConnect')"
    :cancel-label="t('wahoo.cancel')"
    :close-label="t('wahoo.close')"
    :submitting="pending"
    :can-submit="canSubmit"
    @submit="onSubmit"
  >
    <div class="flex flex-col gap-3">
      <!-- Redirect URI helper box -->
      <div class="flex flex-col gap-1.5 rounded-input border border-border bg-muted/50 p-3">
        <p class="text-caption">{{ t('wahoo.redirectUriLabel') }}</p>
        <div class="flex items-center gap-2">
          <code class="min-w-0 flex-1 truncate rounded bg-card px-2 py-1 text-xs text-foreground">
            {{ redirectUri }}
          </code>
          <Button
            type="button"
            variant="outline"
            size="sm"
            :aria-label="t('wahoo.copyRedirectUri')"
            @click="copyRedirectUri"
          >
            <Check v-if="copied" class="size-3.5 text-brand" aria-hidden="true" />
            <Copy v-else class="size-3.5" aria-hidden="true" />
          </Button>
        </div>
      </div>

      <div class="flex flex-col gap-1.5">
        <Label for="wahoo-client-id">{{ t('wahoo.clientId') }}</Label>
        <input
          id="wahoo-client-id"
          v-model="clientId"
          type="text"
          autocomplete="off"
          :placeholder="t('wahoo.clientIdPlaceholder')"
          :disabled="pending"
          :class="inputFieldClass"
        />
      </div>

      <div class="flex flex-col gap-1.5">
        <Label for="wahoo-client-secret">{{ t('wahoo.clientSecret') }}</Label>
        <PasswordInput
          id="wahoo-client-secret"
          v-model="clientSecret"
          name="wahoo-client-secret"
          autocomplete="off"
          :disabled="pending"
          :placeholder="t('wahoo.clientSecretPlaceholder')"
        />
      </div>

      <div class="flex justify-end">
        <Button
          type="button"
          variant="outline"
          size="sm"
          :disabled="pending || !canSubmit"
          @click="onSaveOnly"
        >
          {{ t('wahoo.saveOnly') }}
        </Button>
      </div>
    </div>
  </FormDialog>
</template>
