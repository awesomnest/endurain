import type { RouteRecordRaw } from 'vue-router'

/**
 * Isolated route definitions for Wahoo Cloud OAuth callback. Spread `wahooRoutes`
 * into `src/router/index.ts`.
 */
export const wahooRoutes: RouteRecordRaw[] = [
  {
    path: '/wahoo/callback',
    name: 'wahoo-callback',
    component: () => import('@/features/wahoo/views/WahooCallbackView.vue'),
    meta: { requiresAuth: true, bare: true },
  },
]
