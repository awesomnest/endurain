import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  deleteImmichConfig,
  fetchImmichActivityPhotos,
  fetchImmichConfig,
  importImmichActivityPhoto,
  mapImmichActivityPhotos,
  mapImmichConfig,
  testImmichConnection,
  updateImmichConfig,
} from '@/features/immich/services/immich'
import * as http from '@/services/http'

describe('immich service', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('maps ImmichConfigDto to camelCase ImmichConfig', () => {
    const mapped = mapImmichConfig({
      configured: true,
      enabled: true,
      server_url: 'http://192.168.1.50:2283',
      time_buffer_minutes: 10,
      has_api_key: true,
    })
    expect(mapped).toEqual({
      configured: true,
      enabled: true,
      serverUrl: 'http://192.168.1.50:2283',
      timeBufferMinutes: 10,
      hasApiKey: true,
    })
  })

  it('fetches, updates, tests, and deletes Immich config', async () => {
    const fetchSpy = vi.spyOn(http, 'apiFetch')

    fetchSpy.mockResolvedValueOnce({
      configured: false,
      enabled: false,
      server_url: null,
      time_buffer_minutes: 5,
      has_api_key: false,
    })
    const initial = await fetchImmichConfig()
    expect(initial.configured).toBe(false)
    expect(fetchSpy).toHaveBeenCalledWith('/immich/config', { signal: undefined })

    fetchSpy.mockResolvedValueOnce({
      configured: true,
      enabled: true,
      server_url: 'http://192.168.1.50:2283',
      time_buffer_minutes: 10,
      has_api_key: true,
    })
    const updated = await updateImmichConfig({
      serverUrl: ' http://192.168.1.50:2283 ',
      apiKey: ' secret-key ',
      enabled: true,
      timeBufferMinutes: 10,
    })
    expect(updated.hasApiKey).toBe(true)
    expect(fetchSpy).toHaveBeenLastCalledWith('/immich/config', {
      method: 'PUT',
      body: JSON.stringify({
        server_url: 'http://192.168.1.50:2283',
        api_key: 'secret-key',
        enabled: true,
        time_buffer_minutes: 10,
      }),
    })

    fetchSpy.mockResolvedValueOnce({
      ok: true,
      immich_user_name: 'Tadej',
      immich_email: 'tadej@example.com',
      message: 'Connected to Immich',
    })
    const testResult = await testImmichConnection({ serverUrl: 'http://192.168.1.50:2283' })
    expect(testResult).toEqual({
      ok: true,
      immichUserName: 'Tadej',
      immichEmail: 'tadej@example.com',
      message: 'Connected to Immich',
    })

    fetchSpy.mockResolvedValueOnce(undefined)
    await deleteImmichConfig()
    expect(fetchSpy).toHaveBeenLastCalledWith('/immich/config', {
      method: 'DELETE',
      responseType: 'void',
    })
  })

  it('fetches activity photos and imports a photo copy', async () => {
    const fetchSpy = vi.spyOn(http, 'apiFetch')

    fetchSpy.mockResolvedValueOnce({
      configured: true,
      enabled: true,
      items: [
        {
          asset_id: 'asset-1',
          original_filename: 'IMG_1.jpg',
          taken_at: '2026-07-14T09:12:00Z',
          latitude: 46.0569,
          longitude: 14.5058,
          width: 4032,
          height: 3024,
          thumbnail_url: '/api/v1/immich/assets/asset-1/thumbnail?t=tok1',
          original_url: '/api/v1/immich/assets/asset-1/original?t=tok2',
        },
      ],
      error: null,
    })
    const photos = await fetchImmichActivityPhotos('act-123')
    expect(photos.items).toHaveLength(1)
    expect(photos.items[0]?.assetId).toBe('asset-1')
    expect(photos.items[0]?.thumbnailUrl).toContain(
      '/api/v1/immich/assets/asset-1/thumbnail?t=tok1',
    )

    fetchSpy.mockResolvedValueOnce({
      id: 'media-1',
      activity_id: 'act-123',
      media_type: 'photo',
      url: '/api/v1/activities/act-123/media/media-1/file?t=xyz',
    })
    const imported = await importImmichActivityPhoto('act-123', 'asset-1')
    expect(imported.id).toBe('media-1')
    expect(imported.activityId).toBe('act-123')
    expect(
      mapImmichActivityPhotos({ configured: false, enabled: false, items: [], error: null }).items,
    ).toEqual([])
  })
})
