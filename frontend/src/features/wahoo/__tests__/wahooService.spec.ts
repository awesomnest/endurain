import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  beginWahooState,
  completeWahooLink,
  fetchWahooStatus,
  getWahooRedirectUri,
  mapWahooStatus,
  setWahooClient,
  syncWahooActivities,
  unlinkWahoo,
} from '@/features/wahoo/services/wahoo'

const apiFetchMock = vi.fn<(...args: unknown[]) => Promise<unknown>>()

vi.mock('@/services/http', () => ({
  apiFetch: (...args: unknown[]) => apiFetchMock(...args),
}))

afterEach(() => {
  apiFetchMock.mockReset()
})

describe('wahoo service and mappers', () => {
  it('maps WahooStatusRead DTOs with exact snake_case fields', () => {
    const status = mapWahooStatus({
      client_configured: true,
      linked: true,
      wahoo_user_id: '98765',
      last_synced_at: '2026-05-01T08:15:00Z',
      version: 3,
    })

    expect(status).toEqual({
      clientConfigured: true,
      linked: true,
      wahooUserId: '98765',
      lastSyncedAt: '2026-05-01T08:15:00Z',
      version: 3,
    })
  })

  it('calls Wahoo API endpoints with exact FastAPI methods, headers, and payloads', async () => {
    const redirectUri = getWahooRedirectUri()

    apiFetchMock.mockResolvedValueOnce({
      client_configured: true,
      linked: false,
      wahoo_user_id: null,
      last_synced_at: null,
      version: 0,
    })
    const status = await fetchWahooStatus()
    expect(apiFetchMock).toHaveBeenCalledWith('/wahoo/status')
    expect(status).toEqual({
      clientConfigured: true,
      linked: false,
      wahooUserId: null,
      lastSyncedAt: null,
      version: 0,
    })

    apiFetchMock.mockResolvedValueOnce({
      client_configured: true,
      linked: false,
      wahoo_user_id: null,
      last_synced_at: null,
      version: 1,
    })
    const saved = await setWahooClient({ clientId: 'cid-1', clientSecret: 'sec-1' }, 0)
    expect(apiFetchMock).toHaveBeenCalledWith('/wahoo/client', {
      method: 'PUT',
      headers: { 'If-Match': '"0"' },
      body: JSON.stringify({ client_id: 'cid-1', client_secret: 'sec-1' }),
    })
    expect(saved.version).toBe(1)

    apiFetchMock.mockResolvedValueOnce({
      state: 'st-9',
      authorize_url: 'https://api.wahooligan.com/oauth/authorize?state=st-9',
    })
    const stateRes = await beginWahooState()
    expect(apiFetchMock).toHaveBeenCalledWith('/wahoo/state', {
      method: 'POST',
      body: JSON.stringify({ redirect_uri: redirectUri }),
    })
    expect(stateRes).toEqual({
      state: 'st-9',
      authorizeUrl: 'https://api.wahooligan.com/oauth/authorize?state=st-9',
    })

    apiFetchMock.mockResolvedValueOnce({
      client_configured: true,
      linked: true,
      wahoo_user_id: 'athlete-42',
      last_synced_at: null,
      version: 2,
    })
    const linked = await completeWahooLink('code-1', 'st-9')
    expect(apiFetchMock).toHaveBeenCalledWith('/wahoo/link', {
      method: 'POST',
      body: JSON.stringify({ code: 'code-1', state: 'st-9', redirect_uri: redirectUri }),
    })
    expect(linked.linked).toBe(true)
    expect(linked.version).toBe(2)

    apiFetchMock.mockResolvedValueOnce({
      id: 'job-uuid-42',
      kind: 'activity_refresh',
      status: 'queued',
    })
    const syncJob = await syncWahooActivities({ startDate: '2026-04-01', endDate: '2026-04-30' })
    expect(apiFetchMock).toHaveBeenCalledWith(
      '/wahoo/activities?start_date=2026-04-01&end_date=2026-04-30',
      { method: 'POST' },
    )
    expect(syncJob.id).toBe('job-uuid-42')

    apiFetchMock.mockResolvedValueOnce(undefined)
    await unlinkWahoo()
    expect(apiFetchMock).toHaveBeenCalledWith('/wahoo/unlink', {
      method: 'POST',
      responseType: 'void',
    })
  })
})
