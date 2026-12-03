import type { RouteRecordRaw } from 'vue-router'

/**
 * Isolated route definitions for the Analytics feature. Spread `analyticsRoutes`
 * into the root router table in `src/router/index.ts`.
 */
export const analyticsRoutes: RouteRecordRaw[] = [
  {
    path: '/analytics',
    component: () => import('@/features/analytics/views/AnalyticsView.vue'),
    meta: { requiresAuth: true, cardless: true },
    children: [
      {
        path: '',
        name: 'analytics',
        redirect: { name: 'analytics-fitness' },
      },
      {
        path: 'fitness',
        name: 'analytics-fitness',
        component: () => import('@/features/analytics/views/FitnessTrendView.vue'),
      },
      {
        path: 'zones',
        name: 'analytics-zones',
        component: () => import('@/features/analytics/views/ZonesView.vue'),
      },
      {
        path: 'progressions',
        name: 'analytics-progressions',
        component: () => import('@/features/analytics/views/ProgressionsView.vue'),
      },
      {
        path: 'heatmap',
        name: 'analytics-heatmap',
        component: () => import('@/features/analytics/views/HeatmapView.vue'),
      },
      {
        path: 'segments',
        name: 'analytics-segments',
        component: () => import('@/features/analytics/views/SegmentsView.vue'),
      },
      {
        path: 'rewind',
        name: 'analytics-rewind',
        component: () => import('@/features/analytics/views/RewindView.vue'),
      },
    ],
  },
]
