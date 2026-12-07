import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { createPinia } from 'pinia'

import ActivityAnalyticsCard from '@/features/analytics/components/ActivityAnalyticsCard.vue'
import { useAuthStore } from '@/features/auth/stores/auth'
import i18n from '@/i18n'
import { apiFetch, HttpError } from '@/services/http'

const mocks = vi.hoisted(() => ({
  toastSuccess: vi.fn<(message: string) => void>(),
  toastError: vi.fn<(message: string) => void>(),
}))

vi.mock('@/services/http', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/http')>()),
  apiFetch: vi.fn<typeof apiFetch>(),
}))

vi.mock('@/composables/useToasts', () => ({
  useToasts: () => ({ success: mocks.toastSuccess, error: mocks.toastError }),
}))

const ACTIVITY_ID = '11111111-1111-4111-8111-111111111111'

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  })
}

async function mountCard(options: { authenticated?: boolean; isOwner?: boolean } = {}) {
  const pinia = createPinia()
  useAuthStore(pinia).isAuthenticated = options.authenticated ?? true
  const wrapper = mount(ActivityAnalyticsCard, {
    props: {
      activityId: ACTIVITY_ID,
      isOwner: options.isOwner ?? true,
    },
    global: {
      plugins: [pinia, i18n, [VueQueryPlugin, { queryClient: createQueryClient() }]],
      stubs: {
        InteractiveSegmentCreatorDialog: {
          template: '<div data-testid="segment-creator-stub" />',
        },
      },
    },
  })
  await flushPromises()
  return wrapper
}

describe('ActivityAnalyticsCard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders Elevate stress score, intensity factor, zone bars, and Create Private Segment button', async () => {
    vi.mocked(apiFetch).mockResolvedValueOnce({
      id: '22222222-2222-4222-8222-222222222222',
      activity_id: ACTIVITY_ID,
      activity_date: '2026-05-01',
      activity_type: 'ride',
      sport_category: 'ride',
      distance_m: 42_000,
      moving_time_s: 4500,
      elevation_gain_m: 580,
      trimp: 118.4,
      hrss: 91.2,
      pss: 102.5,
      rtss: null,
      stress_score: 102.5,
      stress_source: 'power',
      intensity_factor: 0.91,
      hr_zones_seconds: [300, 1200, 1500, 1000, 500],
      power_zones_seconds: [400, 1000, 1200, 900, 500, 300, 200],
      pace_zones_seconds: null,
      simplified_polyline: '_p~iF~ps|U_ulLnnqC',
      computed_at: '2026-05-01T12:00:00Z',
    })

    const wrapper = await mountCard()

    expect(wrapper.text()).toContain('Elevate Analytics')
    expect(wrapper.text()).toContain('102.5')
    expect(wrapper.text()).toContain('0.91')
    expect(wrapper.text()).toContain('118.4')
    expect(wrapper.text()).toContain('Create Private Segment')
    expect(wrapper.text()).toContain('Z1 Recovery')

    // Switch zone metric tab to Power
    const powerBtn = wrapper.findAll('button').find((btn) => btn.text().trim() === 'Power')
    expect(powerBtn).toBeDefined()
    await powerBtn!.trigger('click')
    expect(wrapper.text()).toContain('Z4 Lactate Threshold')
  })

  it('shows compact Compute Analytics CTA on 404 for owner and triggers recompute', async () => {
    vi.mocked(apiFetch)
      .mockRejectedValueOnce(new HttpError(404, 'Not Found', null, 'urn:endurain:error:not-found'))
      .mockResolvedValueOnce({ activities_processed: 1, segments_matched: 0 })
      .mockResolvedValueOnce({
        id: '22222222-2222-4222-8222-222222222222',
        activity_id: ACTIVITY_ID,
        activity_date: '2026-05-01',
        activity_type: 'run',
        sport_category: 'run',
        distance_m: 10_000,
        moving_time_s: 2700,
        elevation_gain_m: 80,
        trimp: 75,
        hrss: 68.5,
        pss: null,
        rtss: 64.0,
        stress_score: 68.5,
        stress_source: 'hr',
        intensity_factor: 0.85,
        hr_zones_seconds: [100, 900, 1200, 500, 0],
        power_zones_seconds: null,
        pace_zones_seconds: null,
        simplified_polyline: null,
        computed_at: '2026-05-01T12:00:00Z',
      })

    const wrapper = await mountCard({ isOwner: true })
    expect(wrapper.text()).toContain('Compute Analytics')

    const computeBtn = wrapper
      .findAll('button')
      .find((btn) => btn.text().includes('Compute Analytics'))
    expect(computeBtn).toBeDefined()
    await computeBtn!.trigger('click')
    await flushPromises()

    expect(apiFetch).toHaveBeenCalledWith('/analytics/recompute', {
      method: 'POST',
      timeoutMs: 120_000,
    })
    expect(mocks.toastSuccess).toHaveBeenCalled()
    expect(wrapper.text()).toContain('68.5')
  })

  it('hides gracefully when unauthenticated', async () => {
    const wrapper = await mountCard({ authenticated: false })
    expect(wrapper.text().trim()).toBe('')
    expect(apiFetch).not.toHaveBeenCalled()
  })
})
