/**
 * Analytics sidebar zone config — mirrors `healthNav.ts` so the analytics
 * sub-navigation stays in sync with `routes.ts`.
 */
import { BarChart3, Flag, Map, Sparkles, TrendingUp, Trophy, type LucideIcon } from '@lucide/vue'

export interface AnalyticsZone {
  /** Target child route name. */
  name: string
  /** i18n key for the sidebar label. */
  labelKey: string
  /** Lucide icon component. */
  icon: LucideIcon
}

export const ANALYTICS_ZONES: readonly AnalyticsZone[] = [
  { name: 'analytics-fitness', labelKey: 'analytics.nav.fitness', icon: TrendingUp },
  { name: 'analytics-zones', labelKey: 'analytics.nav.zones', icon: BarChart3 },
  { name: 'analytics-progressions', labelKey: 'analytics.nav.progressions', icon: Trophy },
  { name: 'analytics-heatmap', labelKey: 'analytics.nav.heatmap', icon: Map },
  { name: 'analytics-segments', labelKey: 'analytics.nav.segments', icon: Flag },
  { name: 'analytics-rewind', labelKey: 'analytics.nav.rewind', icon: Sparkles },
]
