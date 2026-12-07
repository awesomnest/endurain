/* Apply persisted or OS-preferred theme synchronously before first paint (CSP-safe external script). */
;(function () {
  try {
    var raw = window.localStorage.getItem('endurain:theme')
    var pref = raw ? JSON.parse(raw) : null
    var isDark =
      pref === 'dark' ||
      (pref !== 'light' &&
        window.matchMedia &&
        window.matchMedia('(prefers-color-scheme: dark)').matches)
    if (isDark) {
      document.documentElement.classList.add('dark')
    }
  } catch {
    // Ignore storage access failures (private browsing / blocked storage).
  }
})()
