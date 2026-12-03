/**
 * Domain types and wire DTOs for the Wahoo Cloud API integration
 * (ELEMNT BOLT v2 / Wahoo Developer Sandbox).
 * Wire DTOs match `backend/app/modules/wahoo/schema.py` 1:1.
 */

export interface WahooStatusDto {
  client_configured: boolean
  linked: boolean
  wahoo_user_id?: string | null
  last_synced_at?: string | null
  version: number
}

export interface WahooStatus {
  clientConfigured: boolean
  linked: boolean
  wahooUserId: string | null
  lastSyncedAt: string | null
  version: number
}

export interface WahooClientInput {
  clientId: string
  clientSecret: string
}

export interface WahooClientDto {
  client_id: string
  client_secret: string
}

export interface WahooStateRequestDto {
  redirect_uri: string
}

export interface WahooStateDto {
  state: string
  authorize_url: string
}

export interface WahooStateResult {
  state: string
  authorizeUrl: string
}

export interface WahooLinkDto {
  code: string
  state: string
  redirect_uri: string
}

export interface WahooSyncRange {
  startDate: string
  endDate: string
}
