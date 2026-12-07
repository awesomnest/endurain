import type { ActivityMedia, ActivityMediaDto } from '@/features/activities/types'
import type {
  ImmichActivityPhotoItem,
  ImmichActivityPhotoItemDto,
  ImmichActivityPhotos,
  ImmichActivityPhotosResponseDto,
  ImmichConfig,
  ImmichConfigDto,
  ImmichConfigUpdateDto,
  ImmichConfigUpdateInput,
  ImmichTestRequestDto,
  ImmichTestRequestInput,
  ImmichTestResult,
  ImmichTestResultDto,
} from '@/features/immich/types'

import { mapActivityMedia } from '@/features/activities/services/activityMedia'
import { apiFetch } from '@/services/http'
import { getBackendAssetUrl } from '@/services/runtime'

/* -------------------------------------------------------------------------- */
/* Pure DTO Mappers                                                           */
/* -------------------------------------------------------------------------- */

export function mapImmichConfig(dto: ImmichConfigDto): ImmichConfig {
  return {
    configured: Boolean(dto.configured),
    enabled: Boolean(dto.enabled),
    serverUrl: dto.server_url ?? null,
    timeBufferMinutes: Number.isFinite(dto.time_buffer_minutes) ? dto.time_buffer_minutes : 5,
    hasApiKey: Boolean(dto.has_api_key),
  }
}

export function mapImmichTestResult(dto: ImmichTestResultDto): ImmichTestResult {
  return {
    ok: Boolean(dto.ok),
    immichUserName: dto.immich_user_name ?? null,
    immichEmail: dto.immich_email ?? null,
    message: dto.message,
  }
}

export function mapImmichActivityPhoto(dto: ImmichActivityPhotoItemDto): ImmichActivityPhotoItem {
  return {
    assetId: dto.asset_id,
    originalFilename: dto.original_filename ?? null,
    takenAt: dto.taken_at ?? null,
    latitude: dto.latitude ?? null,
    longitude: dto.longitude ?? null,
    width: dto.width ?? null,
    height: dto.height ?? null,
    thumbnailUrl: getBackendAssetUrl(dto.thumbnail_url),
    originalUrl: getBackendAssetUrl(dto.original_url),
  }
}

export function mapImmichActivityPhotos(
  dto: ImmichActivityPhotosResponseDto,
): ImmichActivityPhotos {
  return {
    configured: Boolean(dto.configured),
    enabled: Boolean(dto.enabled),
    items: (dto.items ?? []).map(mapImmichActivityPhoto),
    error: dto.error ?? null,
  }
}

/* -------------------------------------------------------------------------- */
/* API Calls                                                                  */
/* -------------------------------------------------------------------------- */

/** Reads the current user's Immich integration configuration (without API key). */
export async function fetchImmichConfig(signal?: AbortSignal): Promise<ImmichConfig> {
  const dto = await apiFetch<ImmichConfigDto>('/immich/config', { signal })
  return mapImmichConfig(dto)
}

/** Creates or updates the current user's Immich configuration. */
export async function updateImmichConfig(input: ImmichConfigUpdateInput): Promise<ImmichConfig> {
  const trimmedKey = input.apiKey?.trim()
  const payload: ImmichConfigUpdateDto = {
    server_url: input.serverUrl.trim(),
    ...(trimmedKey ? { api_key: trimmedKey } : {}),
    enabled: input.enabled,
    time_buffer_minutes: input.timeBufferMinutes,
  }
  const dto = await apiFetch<ImmichConfigDto>('/immich/config', {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
  return mapImmichConfig(dto)
}

/** Disconnects Immich by deleting the current user's configuration row. */
export async function deleteImmichConfig(): Promise<void> {
  await apiFetch('/immich/config', {
    method: 'DELETE',
    responseType: 'void',
  })
}

/** Tests connectivity and API key authentication against the Immich server. */
export async function testImmichConnection(
  input?: ImmichTestRequestInput,
): Promise<ImmichTestResult> {
  const payload: ImmichTestRequestDto = {}
  const trimmedUrl = input?.serverUrl?.trim()
  const trimmedKey = input?.apiKey?.trim()
  if (trimmedUrl) {
    payload.server_url = trimmedUrl
  }
  if (trimmedKey) {
    payload.api_key = trimmedKey
  }
  const dto = await apiFetch<ImmichTestResultDto>('/immich/test', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return mapImmichTestResult(dto)
}

/** Fetches Immich photos matching an owned activity's time window. */
export async function fetchImmichActivityPhotos(
  activityId: string,
  signal?: AbortSignal,
): Promise<ImmichActivityPhotos> {
  const dto = await apiFetch<ImmichActivityPhotosResponseDto>(
    `/immich/activities/${activityId}/photos`,
    { signal },
  )
  return mapImmichActivityPhotos(dto)
}

/** Copies an Immich photo into the activity's native Endurain media storage. */
export async function importImmichActivityPhoto(
  activityId: string,
  assetId: string,
): Promise<ActivityMedia> {
  const dto = await apiFetch<ActivityMediaDto>(
    `/immich/activities/${activityId}/photos/${encodeURIComponent(assetId)}/import`,
    {
      method: 'POST',
      timeoutMs: 0,
    },
  )
  return mapActivityMedia(dto)
}
