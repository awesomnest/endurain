import { readonly, ref } from 'vue'

import { getStorageItem, removeStorageItem, setStorageItem } from '@/lib/storage'

const STORAGE_KEY = 'theme'

export type Theme = 'light' | 'dark'
export type ThemePreference = Theme | 'system'

const theme = ref<Theme>('light')
const preference = ref<ThemePreference>('system')
let initialized = false

function systemPrefersDark(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-color-scheme: dark)').matches
  )
}

/**
 * Applies the resolved theme to the document root.
 *
 * @param value - The resolved theme to apply.
 */
function applyTheme(value: Theme): void {
  theme.value = value
  if (typeof document !== 'undefined') {
    document.documentElement.classList.toggle('dark', value === 'dark')
  }
}

/**
 * Resolves and applies the initial theme synchronously. Call once, as early
 * as possible during bootstrap, so the correct theme is set before first
 * paint (paired with `/theme-init.js` in `index.html` to eliminate any flash).
 */
export function initTheme(): void {
  if (initialized) {
    return
  }
  initialized = true

  const stored = getStorageItem<ThemePreference>(STORAGE_KEY)
  const resolvedPref: ThemePreference = stored === 'light' || stored === 'dark' ? stored : 'system'
  preference.value = resolvedPref

  const media =
    typeof window !== 'undefined' && typeof window.matchMedia === 'function'
      ? window.matchMedia('(prefers-color-scheme: dark)')
      : null

  applyTheme(resolvedPref === 'system' ? (media?.matches ? 'dark' : 'light') : resolvedPref)

  // Follow OS changes while the user has chosen System (or no explicit override).
  media?.addEventListener('change', (event) => {
    if (preference.value === 'system') {
      applyTheme(event.matches ? 'dark' : 'light')
    }
  })
}

/**
 * Dark-mode controller backed by the `dark` class on `<html>`.
 *
 * Supports explicit `light` / `dark` overrides as well as `system` (follows
 * `prefers-color-scheme`), persisted in `localStorage`.
 *
 * @returns Reactive `theme` (resolved), `preference`, `setPreference`, `setTheme`, and `toggle`.
 */
export function useTheme() {
  /**
   * Sets and persists a theme preference (`light`, `dark`, or `system`).
   *
   * @param value - The preference to activate.
   */
  function setPreference(value: ThemePreference): void {
    preference.value = value
    if (value === 'system') {
      removeStorageItem(STORAGE_KEY)
      applyTheme(systemPrefersDark() ? 'dark' : 'light')
    } else {
      setStorageItem(STORAGE_KEY, value)
      applyTheme(value)
    }
  }

  /**
   * Sets and persists an explicit light or dark theme preference.
   *
   * @param value - The theme to activate.
   */
  function setTheme(value: Theme): void {
    setPreference(value)
  }

  /**
   * Toggles between light and dark themes, persisting the choice.
   */
  function toggle(): void {
    setPreference(theme.value === 'dark' ? 'light' : 'dark')
  }

  return {
    theme: readonly(theme),
    preference: readonly(preference),
    toggle,
    setTheme,
    setPreference,
  }
}
