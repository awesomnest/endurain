/**
 * Resolves a tadej design-token colour (declared in `src/assets/main.css`) to
 * a concrete colour string for canvas/JS contexts — Chart.js and similar render
 * to a `<canvas>` and cannot consume `var(--…)`.
 *
 * Reading the live computed value keeps `main.css` the single source of truth,
 * so charts stay in sync with the design tokens and active light/dark theme
 * instead of duplicating their hex values. A bundled fallback is returned when
 * no document/stylesheet is available (SSR, unit tests).
 */

/** Design-token colours that may be resolved for canvas/JS rendering. */
export type ThemeColorToken =
  | '--color-brand'
  | '--color-brand-mid'
  | '--color-brand-pink'
  | '--color-effort'
  | '--color-hr'
  | '--color-info'
  | '--color-goal'
  | '--color-hr-zone-4'
  | '--color-cadence'
  | '--color-temperature'

/**
 * Bundled fallbacks mirroring `main.css`, used when the live stylesheet is not
 * available (SSR, unit tests). The single place these hex values are repeated.
 */
const TOKEN_FALLBACKS: Record<ThemeColorToken, string> = {
  '--color-brand': '#ca8a04',
  '--color-brand-mid': '#a16207',
  '--color-brand-pink': '#ec4899',
  '--color-effort': '#f59e0b',
  '--color-hr': '#ef4444',
  '--color-info': '#3b82f6',
  '--color-goal': '#10b981',
  '--color-hr-zone-4': '#f97316',
  '--color-cadence': '#a855f7',
  '--color-temperature': '#f97316',
}

/**
 * Resolves a design-token colour to its concrete value.
 *
 * @param token - The CSS custom property name, e.g. `--color-brand-mid`.
 * @returns The live computed token value, or the bundled fallback when no
 *   document/stylesheet is available.
 */
export function themeColor(token: ThemeColorToken): string {
  if (typeof document !== 'undefined') {
    const resolved = getComputedStyle(document.documentElement).getPropertyValue(token).trim()
    if (resolved) {
      return resolved
    }
  }
  return TOKEN_FALLBACKS[token]
}
