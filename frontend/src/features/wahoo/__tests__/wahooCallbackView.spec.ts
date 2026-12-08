import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import WahooCallbackView from '@/features/wahoo/views/WahooCallbackView.vue'
import i18n from '@/i18n'

const { completeWahooLink, toastError, toastSuccess, routerReplace, route } = vi.hoisted(() => ({
  route: { query: {} as Record<string, unknown> },
  routerReplace: vi.fn<(to: unknown) => Promise<void>>(() => Promise.resolve()),
  completeWahooLink: vi.fn<(code: string, state: string) => Promise<void>>(),
  toastError: vi.fn<(message: string) => void>(),
  toastSuccess: vi.fn<(message: string) => void>(),
}))

vi.mock('vue-router', () => ({
  useRoute: () => route,
  useRouter: () => ({ replace: routerReplace }),
}))
vi.mock('@tanstack/vue-query', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@tanstack/vue-query')>()),
  useQueryClient: () => ({ invalidateQueries: vi.fn<() => Promise<void>>() }),
}))
vi.mock('@/composables/useToasts', () => ({
  useToasts: () => ({ success: toastSuccess, error: toastError }),
}))
vi.mock('@/features/wahoo/services/wahoo', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/features/wahoo/services/wahoo')>()),
  completeWahooLink,
}))

describe('WahooCallbackView', () => {
  beforeEach(() => {
    route.query = { code: 'wahoo-code', state: 'web-state' }
    completeWahooLink.mockReset()
    toastError.mockReset()
    toastSuccess.mockReset()
    routerReplace.mockClear()
  })

  it('completes web OAuth link normally when state does not start with mob.', async () => {
    completeWahooLink.mockResolvedValue(undefined)

    mount(WahooCallbackView, { global: { plugins: [i18n] } })
    await flushPromises()

    expect(completeWahooLink).toHaveBeenCalledWith('wahoo-code', 'web-state')
    expect(toastSuccess).toHaveBeenCalledOnce()
    expect(routerReplace).toHaveBeenCalledWith({ name: 'settings-integrations' })
  })

  it('hands off mob.-prefixed state to the mobile app deep link with a fallback button', async () => {
    route.query = { code: 'wahoo-mob-code', state: 'mob.xyz789' }

    const wrapper = mount(WahooCallbackView, { global: { plugins: [i18n] } })
    await flushPromises()

    expect(completeWahooLink).not.toHaveBeenCalled()
    expect(routerReplace).not.toHaveBeenCalled()
    const link = wrapper.find('a')
    expect(link.exists()).toBe(true)
    const href = link.attributes('href') ?? ''
    expect(href).toContain('com.endurain.endurain:/integrations/wahoo/callback?')
    expect(href).toContain('code=wahoo-mob-code')
    expect(href).toContain('state=mob.xyz789')
    expect(link.text()).toContain(i18n.global.t('wahoo.returnToApp'))
  })

  it('preserves OAuth error parameter during mobile handoff', async () => {
    route.query = { state: 'mob.xyz789', error: 'access_denied' }

    const wrapper = mount(WahooCallbackView, { global: { plugins: [i18n] } })
    await flushPromises()

    expect(completeWahooLink).not.toHaveBeenCalled()
    const href = wrapper.find('a').attributes('href') ?? ''
    expect(href).toContain('state=mob.xyz789')
    expect(href).toContain('error=access_denied')
  })
})
