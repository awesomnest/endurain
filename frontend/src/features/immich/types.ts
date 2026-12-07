/**
 * Wire DTOs (snake_case) and frontend domain models (camelCase) for the
 * Immich zero-duplication photo integration.
 */

export interface ImmichConfigDto {
  configured: boolean
  enabled: boolean
  server_url: string | null
  time_buffer_minutes: number
  has_api_key: boolean
}

export interface ImmichConfig {
  configured: boolean
  enabled: boolean
  serverUrl: string | null
  timeBufferMinutes: number
  hasApiKey: boolean
}

export interface ImmichConfigUpdateDto {
  server_url: string
  api_key?: string | null
  enabled: boolean
  time_buffer_minutes: number
}

export interface ImmichConfigUpdateInput {
  serverUrl: string
  apiKey?: string | null
  enabled: boolean
  timeBufferMinutes: number
}

export interface ImmichTestRequestDto {
  server_url?: string | null
  api_key?: string | null
}

export interface ImmichTestRequestInput {
  serverUrl?: string | null
  apiKey?: string | null
}

export interface ImmichTestResultDto {
  ok: boolean
  immich_user_name: string | null
  immich_email: string | null
  message: string
}

export interface ImmichTestResult {
  ok: boolean
  immichUserName: string | null
  immichEmail: string | null
  message: string
}

export interface ImmichActivityPhotoItemDto {
  asset_id: string
  original_filename: string | null
  taken_at: string | null
  latitude: number | null
  longitude: number | null
  width: number | null
  height: number | null
  thumbnail_url: string
  original_url: string
}

export interface ImmichActivityPhotoItem {
  assetId: string
  originalFilename: string | null
  takenAt: string | null
  latitude: number | null
  longitude: number | null
  width: number | null
  height: number | null
  thumbnailUrl: string
  originalUrl: string
}

export interface ImmichActivityPhotosResponseDto {
  configured: boolean
  enabled: boolean
  items: ImmichActivityPhotoItemDto[]
  error: string | null
}

export interface ImmichActivityPhotos {
  configured: boolean
  enabled: boolean
  items: ImmichActivityPhotoItem[]
  error: string | null
}
