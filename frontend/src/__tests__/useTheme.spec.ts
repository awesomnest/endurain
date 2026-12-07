import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

type ChangeListener = (event: { matches: boolean }) => void

function mockMatchMedia(initialMatches: boolean) {
  let matches = initialMatches
  const listeners = new Set<ChangeListener>()

  const mql = {
    get matches() {
      return matches
    },
    media: '(prefers-color-scheme: dark)',
    addEventListener: vi.fn<(event: string, listener: ChangeListener) => void>(
      (_event, listener) => {
        listeners.add(listener)
      },
    ),
    removeEventListener: vi.fn<(event: string, listener: ChangeListener) => void>(
      (_event, listener) => {
        listeners.delete(listener)
      },
    ),
  }

  vi.stubGlobal(
    'matchMedia',
    vi.fn<() => typeof mql>(() => mql),
  )

  return {
    setMatches(next: boolean) {
      matches = next
      for (const listener of listeners) {
        listener({ matches: next })
      }
    },
  }
}

describe('useTheme', () => {
  beforeEach(() => {
    vi.resetModules()
    localStorage.clear()
    document.documentElement.classList.remove('dark')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('defaults to system preference and follows OS dark mode changes', async () => {
    const media = mockMatchMedia(true)
    const { initTheme, useTheme } = await import('@/composables/useTheme')

    initTheme()
    const { theme, preference } = useTheme()

    expect(preference.value).toBe('system')
    expect(theme.value).toBe('dark')
    expect(document.documentElement.classList.contains('dark')).toBe(true)

    media.setMatches(false)
    expect(theme.value).toBe('light')
    expect(document.documentElement.classList.contains('dark')).toBe(false)
  })

  it('persists explicit light/dark choices and clears override on system', async () => {
    const media = mockMatchMedia(false)
    const { initTheme, useTheme } = await import('@/composables/useTheme')

    initTheme()
    const { theme, preference, setPreference } = useTheme()

    setPreference('dark')
    expect(preference.value).toBe('dark')
    expect(theme.value).toBe('dark')
    expect(localStorage.getItem('endurain:theme')).toBe(JSON.stringify('dark'))
    expect(document.documentElement.classList.contains('dark')).toBe(true)

    // OS change does not override explicit dark choice
    media.setMatches(false)
    expect(theme.value).toBe('dark')

    // Switching back to system clears storage override and follows OS
    setPreference('system')
    expect(preference.value).toBe('system')
    expect(localStorage.getItem('endurain:theme')).toBeNull()
    expect(theme.value).toBe('light')
    expect(document.documentElement.classList.contains('dark')).toBe(false)
  })

  it('restores a persisted dark theme preference on init', async () => {
    mockMatchMedia(false)
    localStorage.setItem('endurain:theme', JSON.stringify('dark'))
    const { initTheme, useTheme } = await import('@/composables/useTheme')

    initTheme()
    const { theme, preference } = useTheme()

    expect(preference.value).toBe('dark')
    expect(theme.value).toBe('dark')
    expect(document.documentElement.classList.contains('dark')).toBe(true)
  })
})
