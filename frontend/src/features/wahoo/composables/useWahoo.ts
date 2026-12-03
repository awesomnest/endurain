import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'

import type { WahooClientInput, WahooSyncRange } from '@/features/wahoo/types'

import {
  fetchWahooStatus,
  setWahooClient,
  syncWahooActivities,
  unlinkWahoo,
} from '@/features/wahoo/services/wahoo'

/** Local TanStack Query key factory for the Wahoo Cloud integration. */
export const wahooQueryKeys = {
  all: () => ['wahoo'] as const,
  status: () => ['wahoo', 'status'] as const,
}

export function useWahooStatusQuery() {
  return useQuery({
    queryKey: wahooQueryKeys.status(),
    queryFn: fetchWahooStatus,
  })
}

export function useSetWahooClientMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ input, version }: { input: WahooClientInput; version: number }) =>
      setWahooClient(input, version),
    onSuccess: (updated) => {
      queryClient.setQueryData(wahooQueryKeys.status(), updated)
      void queryClient.invalidateQueries({ queryKey: wahooQueryKeys.status() })
    },
  })
}

export function useSyncWahooActivitiesMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (range: WahooSyncRange) => syncWahooActivities(range),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: wahooQueryKeys.status() })
    },
  })
}

export function useUnlinkWahooMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => unlinkWahoo(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: wahooQueryKeys.status() })
    },
  })
}
