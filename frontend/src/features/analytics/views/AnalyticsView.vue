<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { RouterView } from 'vue-router'

import AnalyticsNav from '@/features/analytics/components/AnalyticsNav.vue'

/**
 * Analytics shell mirroring HealthView. Renders the section heading and
 * two-column layout with the sticky AnalyticsNav sidebar beside the active view.
 */
const { t } = useI18n()
</script>

<template>
  <section class="flex flex-col gap-3">
    <div class="grid gap-3 lg:grid-cols-[16rem_minmax(0,1fr)] lg:items-start">
      <aside class="flex flex-col gap-3 lg:sticky lg:top-6">
        <header class="flex flex-col gap-1">
          <h1 class="text-page-title">{{ t('analytics.title') }}</h1>
          <p class="text-body">{{ t('analytics.subtitle') }}</p>
        </header>

        <AnalyticsNav />
      </aside>

      <RouterView />
    </div>
  </section>
</template>
