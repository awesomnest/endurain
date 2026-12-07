<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Check, Monitor, Moon, Sun } from '@lucide/vue'

import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { type ThemePreference, useTheme } from '@/composables/useTheme'

const { t } = useI18n()
const { theme, preference, setPreference } = useTheme()

const triggerLabel = computed(() => t('app.theme.label'))
const activeIcon = computed(() => (theme.value === 'dark' ? Moon : Sun))

const options = computed<Array<{ value: ThemePreference; label: string; icon: typeof Sun }>>(() => [
  { value: 'light', label: t('app.theme.light'), icon: Sun },
  { value: 'dark', label: t('app.theme.dark'), icon: Moon },
  { value: 'system', label: t('app.theme.system'), icon: Monitor },
])
</script>

<template>
  <DropdownMenu>
    <DropdownMenuTrigger as-child>
      <Button variant="outline" size="icon-sm" :aria-label="triggerLabel" :title="triggerLabel">
        <component :is="activeIcon" class="size-4" aria-hidden="true" />
      </Button>
    </DropdownMenuTrigger>
    <DropdownMenuContent align="end" class="min-w-36">
      <DropdownMenuItem
        v-for="option in options"
        :key="option.value"
        @select="setPreference(option.value)"
      >
        <component :is="option.icon" class="size-4" aria-hidden="true" />
        <span>{{ option.label }}</span>
        <Check
          v-if="preference === option.value"
          class="ms-auto size-4 text-brand-mid dark:text-brand-dark-foreground"
          aria-hidden="true"
        />
      </DropdownMenuItem>
    </DropdownMenuContent>
  </DropdownMenu>
</template>
