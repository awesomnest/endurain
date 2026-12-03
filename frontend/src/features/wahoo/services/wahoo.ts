import type { ActivityRefreshJob } from '@/features/integrations/types'
import type {
  WahooClientDto,
  WahooClientInput,
  WahooLinkDto,
  WahooStateDto,
  WahooStateRequestDto,
  WahooStateResult,
  WahooStatus,
  WahooStatusDto,
  WahooSyncRange,
} from '@/features/wahoo/types'

import { apiFetch } from '@/services/http'
import { ifMatchHeaders, rowVersion } from '@/services/ifMatch'

/**
 * Returns the exact OAuth Redirect URI users must register in the Wahoo Developer Portal.
 */
export function getWahooRedirectUri(): string {
  return `${window.location.origin}/wahoo/callback`
}

/* -------------------------------------------------------------------------- */
/* Pure DTO Mappers                                                           */
/* -------------------------------------------------------------------------- */

export function mapWahooStatus(dto: WahooStatusDto): WahooStatus {
  return {
    clientConfigured: Boolean(dto.client_configured),
    linked: Boolean(dto.linked),
    wahooUserId: dto.wahoo_user_id ?? null,
    lastSyncedAt: dto.last_synced_at ?? null,
    version: rowVersion(dto.version),
  }
}

/* -------------------------------------------------------------------------- */
/* API Calls                                                                  */
/* -------------------------------------------------------------------------- */

/** Reads the current user's Wahoo Cloud connection & client configuration status. */
export async function fetchWahooStatus(): Promise<WahooStatus> {
  const dto = await apiFetch<WahooStatusDto>('/wahoo/status')
  return mapWahooStatus(dto)
}

/**
 * Saves the user's Wahoo API Client ID & Client Secret, guarded by `If-Match`.
 *
 * @param input - Wahoo application credentials.
 * @param version - Current Wahoo status version (`0` before first setup), sent in `If-Match`.
 * @returns The updated Wahoo status.
 */
export async function setWahooClient(
  input: WahooClientInput,
  version: number,
): Promise<WahooStatus> {
  const payload: WahooClientDto = {
    client_id: input.clientId.trim(),
    client_secret: input.clientSecret.trim(),
  }
  const dto = await apiFetch<WahooStatusDto>('/wahoo/client', {
    method: 'PUT',
    headers: ifMatchHeaders(version),
    body: JSON.stringify(payload),
  })
  return mapWahooStatus(dto)
}

/** Requests a one-time CSRF state and authorize URL for starting the Wahoo OAuth flow. */
export async function beginWahooState(
  redirectUri: string = getWahooRedirectUri(),
): Promise<WahooStateResult> {
  const payload: WahooStateRequestDto = {
    redirect_uri: redirectUri,
  }
  const dto = await apiFetch<WahooStateDto>('/wahoo/state', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return {
    state: dto.state,
    authorizeUrl: dto.authorize_url,
  }
}

/** Exchanges the Wahoo OAuth authorization `code` and `state` for access tokens. */
export async function completeWahooLink(
  code: string,
  state: string,
  redirectUri: string = getWahooRedirectUri(),
): Promise<WahooStatus> {
  const payload: WahooLinkDto = {
    code,
    state,
    redirect_uri: redirectUri,
  }
  const dto = await apiFetch<WahooStatusDto>('/wahoo/link', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return mapWahooStatus(dto)
}

/** Queues a Wahoo activity import for the specified inclusive date window (202 Accepted). */
export async function syncWahooActivities(range: WahooSyncRange): Promise<ActivityRefreshJob> {
  const qs = `start_date=${encodeURIComponent(range.startDate)}&end_date=${encodeURIComponent(range.endDate)}`
  return apiFetch<ActivityRefreshJob>(`/wahoo/activities?${qs}`, {
    method: 'POST',
  })
}

/** Unlinks the current user's Wahoo Cloud account. */
export async function unlinkWahoo(): Promise<void> {
  await apiFetch('/wahoo/unlink', {
    method: 'POST',
    responseType: 'void',
  })
}
