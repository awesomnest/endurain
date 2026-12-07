import { computed, type MaybeRefOrGetter, toValue } from 'vue'
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'

import type { ImmichConfigUpdateInput, ImmichTestRequestInput } from '@/features/immich/types'

import {
  deleteImmichConfig,
  fetchImmichActivityPhotos,
  fetchImmichConfig,
  importImmichActivityPhoto,
  testImmichConnection,
  updateImmichConfig,
} from '@/features/immich/services/immich'
import { queryKeys } from '@/services/queryKeys'

export const immichQueryKeys = {
  all: ['immich'] as const,
  config: () => [...immichQueryKeys.all, 'config'] as const,
  activityPhotos: (activityId: string) =>
    [...immichQueryKeys.all, 'activityPhotos', activityId] as const,
}

export function useImmichConfigQuery() {
  return useQuery({
    queryKey: immichQueryKeys.config(),
    queryFn: ({ signal }) => fetchImmichConfig(signal),
  })
}

export function useUpdateImmichConfigMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: ImmichConfigUpdateInput) => updateImmichConfig(input),
    onSuccess: (updated) => {
      queryClient.setQueryData(immichQueryKeys.config(), updated)
      void queryClient.invalidateQueries({ queryKey: immichQueryKeys.all })
    },
  })
}

export function useDeleteImmichConfigMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => deleteImmichConfig(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: immichQueryKeys.all })
    },
  })
}

export function useTestImmichConnectionMutation() {
  return useMutation({
    mutationFn: (input?: ImmichTestRequestInput) => testImmichConnection(input),
  })
}

export function useImmichActivityPhotosQuery(
  activityId: MaybeRefOrGetter<string | null>,
  enabled: MaybeRefOrGetter<boolean> = true,
) {
  const resolvedId = computed(() => toValue(activityId) ?? '')
  return useQuery({
    queryKey: computed(() => immichQueryKeys.activityPhotos(resolvedId.value)),
    queryFn: ({ signal }) => fetchImmichActivityPhotos(resolvedId.value, signal),
    enabled: computed(() => Boolean(toValue(enabled)) && resolvedId.value !== ''),
    staleTime: 60_000,
    retry: false,
  })
}

export function useImportImmichPhotoMutation(activityId: MaybeRefOrGetter<string>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (assetId: string) => importImmichActivityPhoto(toValue(activityId), assetId),
    onSuccess: () => {
      const id = toValue(activityId)
      void queryClient.invalidateQueries({ queryKey: queryKeys.activities.media(id) })
      void queryClient.invalidateQueries({ queryKey: queryKeys.activities.detail(id) })
    },
  })
}
