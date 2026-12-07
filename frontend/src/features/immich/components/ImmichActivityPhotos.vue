<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  AlertTriangle,
  BookmarkPlus,
  Check,
  ChevronLeft,
  ChevronRight,
  Images,
  LoaderCircle,
  RefreshCw,
  X,
} from '@lucide/vue'

import type { ImmichActivityPhotoItem } from '@/features/immich/types'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Image } from '@/components/ui/image'
import { useToasts } from '@/composables/useToasts'
import {
  useImmichActivityPhotosQuery,
  useImportImmichPhotoMutation,
} from '@/features/immich/composables/useImmich'
import { formatMediumDateTime } from '@/utils/datetime'

const props = defineProps<{
  /** Activity UUID to discover matching Immich photos for. */
  activityId: string
  /** Only the activity owner sees automatic Immich photos. */
  isOwner: boolean
}>()

const { t, locale } = useI18n()
const toasts = useToasts()

const photosQuery = useImmichActivityPhotosQuery(
  () => props.activityId,
  () => props.isOwner,
)
const importMutation = useImportImmichPhotoMutation(() => props.activityId)

const response = computed(() => photosQuery.data.value ?? null)
const photos = computed<ImmichActivityPhotoItem[]>(() => response.value?.items ?? [])
const immichError = computed(() => response.value?.error ?? null)

const isVisible = computed(
  () =>
    props.isOwner &&
    Boolean(response.value?.configured) &&
    Boolean(response.value?.enabled) &&
    (photos.value.length > 0 || Boolean(immichError.value)),
)

const importingAssetId = ref<string | null>(null)
const savedAssetIds = ref<Set<string>>(new Set())

async function onSaveCopy(photo: ImmichActivityPhotoItem): Promise<void> {
  if (importingAssetId.value || savedAssetIds.value.has(photo.assetId)) {
    return
  }
  importingAssetId.value = photo.assetId
  try {
    await importMutation.mutateAsync(photo.assetId)
    savedAssetIds.value = new Set([...savedAssetIds.value, photo.assetId])
    toasts.success(t('immich.activity.importSuccess'))
  } catch {
    toasts.error(t('immich.activity.importError'))
  } finally {
    importingAssetId.value = null
  }
}

// ── Lightbox ──────────────────────────────────────────────────────────────────
const lightboxOpen = ref(false)
const lightboxIndex = ref(0)

const activeLightboxPhoto = computed<ImmichActivityPhotoItem | null>(
  () => photos.value[lightboxIndex.value] ?? null,
)

function openLightbox(index: number): void {
  lightboxIndex.value = index
  lightboxOpen.value = true
}

function closeLightbox(): void {
  lightboxOpen.value = false
}

function lightboxGo(index: number): void {
  lightboxIndex.value = Math.min(Math.max(index, 0), photos.value.length - 1)
}

function onKeydown(e: KeyboardEvent): void {
  if (!lightboxOpen.value) {
    return
  }
  if (e.key === 'Escape') {
    closeLightbox()
  } else if (e.key === 'ArrowLeft') {
    lightboxGo(lightboxIndex.value - 1)
  } else if (e.key === 'ArrowRight') {
    lightboxGo(lightboxIndex.value + 1)
  }
}

onMounted(() => document.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Card v-if="isVisible" class="flex flex-col gap-3">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="flex items-center gap-2">
        <Images class="size-4 text-info" aria-hidden="true" />
        <h2 class="text-card-heading">{{ t('immich.activity.title') }}</h2>
        <Badge v-if="photos.length > 0" variant="secondary">
          {{ photos.length }}
        </Badge>
      </div>
      <p v-if="photos.length > 0" class="text-hint">
        {{ t('immich.activity.subtitle') }}
      </p>
    </div>

    <!-- Temporary Immich connectivity error -->
    <div
      v-if="immichError && photos.length === 0"
      class="flex flex-wrap items-center justify-between gap-3 rounded-input border border-border bg-muted/40 px-3 py-2.5 text-sm"
    >
      <div class="flex min-w-0 items-center gap-2 text-muted-foreground">
        <AlertTriangle class="size-4 shrink-0 text-warning" aria-hidden="true" />
        <span class="truncate">{{ immichError }}</span>
      </div>
      <Button
        variant="outline"
        size="sm"
        :disabled="photosQuery.isFetching.value"
        @click="() => photosQuery.refetch()"
      >
        <RefreshCw
          class="size-3.5"
          :class="{ 'animate-spin': photosQuery.isFetching.value }"
          aria-hidden="true"
        />
        <span>{{ t('immich.activity.retry') }}</span>
      </Button>
    </div>

    <!-- Responsive photo grid -->
    <div v-if="photos.length > 0" class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
      <div
        v-for="(photo, index) in photos"
        :key="photo.assetId"
        class="group relative flex flex-col overflow-hidden rounded-input border border-border bg-muted/30"
      >
        <button
          type="button"
          class="relative aspect-square w-full cursor-zoom-in overflow-hidden bg-muted focus-visible:outline-none"
          :aria-label="photo.originalFilename || t('immich.activity.openPhoto')"
          @click="openLightbox(index)"
        >
          <Image
            :src="photo.thumbnailUrl"
            :alt="photo.originalFilename || t('immich.activity.photoAlt')"
            class="size-full object-cover transition-transform duration-200 group-hover:scale-105"
          />
        </button>

        <div class="flex items-center justify-between gap-1.5 px-2.5 py-2">
          <span class="truncate text-xs text-muted-foreground">
            {{
              photo.takenAt
                ? formatMediumDateTime(photo.takenAt, locale)
                : (photo.originalFilename ?? '')
            }}
          </span>

          <Button
            type="button"
            :variant="savedAssetIds.has(photo.assetId) ? 'secondary' : 'outline'"
            size="sm"
            class="h-7 shrink-0 px-2 text-xs"
            :disabled="importingAssetId === photo.assetId || savedAssetIds.has(photo.assetId)"
            :title="t('immich.activity.saveCopy')"
            @click="onSaveCopy(photo)"
          >
            <LoaderCircle
              v-if="importingAssetId === photo.assetId"
              class="size-3.5 animate-spin"
              aria-hidden="true"
            />
            <Check
              v-else-if="savedAssetIds.has(photo.assetId)"
              class="size-3.5 text-success"
              aria-hidden="true"
            />
            <BookmarkPlus v-else class="size-3.5" aria-hidden="true" />
            <span class="hidden sm:inline">
              {{
                savedAssetIds.has(photo.assetId)
                  ? t('immich.activity.saved')
                  : t('immich.activity.saveCopyShort')
              }}
            </span>
          </Button>
        </div>
      </div>
    </div>
  </Card>

  <!-- Full-screen lightbox -->
  <Teleport to="body">
    <Transition name="immich-lightbox">
      <div
        v-if="lightboxOpen && activeLightboxPhoto"
        role="dialog"
        aria-modal="true"
        :aria-label="t('immich.activity.lightbox')"
        class="fixed inset-0 z-[2000] flex flex-col items-center justify-center bg-black/90 p-4"
        @click.self="closeLightbox"
      >
        <Image
          :src="activeLightboxPhoto.originalUrl"
          :alt="activeLightboxPhoto.originalFilename || t('immich.activity.photoAlt')"
          class="max-h-[82vh] max-w-full object-contain"
        />

        <!-- Bottom bar: metadata + Save copy to Activity -->
        <div
          class="mt-4 flex flex-wrap items-center justify-center gap-3 rounded-full bg-black/60 px-4 py-2 text-sm text-white/90 backdrop-blur"
        >
          <span v-if="activeLightboxPhoto.takenAt" class="text-white/80">
            {{ formatMediumDateTime(activeLightboxPhoto.takenAt, locale) }}
          </span>
          <span v-if="photos.length > 1" class="text-white/60">
            {{ lightboxIndex + 1 }} / {{ photos.length }}
          </span>
          <Button
            type="button"
            size="sm"
            variant="secondary"
            :disabled="
              importingAssetId === activeLightboxPhoto.assetId ||
              savedAssetIds.has(activeLightboxPhoto.assetId)
            "
            @click="onSaveCopy(activeLightboxPhoto)"
          >
            <LoaderCircle
              v-if="importingAssetId === activeLightboxPhoto.assetId"
              class="size-4 animate-spin"
              aria-hidden="true"
            />
            <Check
              v-else-if="savedAssetIds.has(activeLightboxPhoto.assetId)"
              class="size-4 text-success"
              aria-hidden="true"
            />
            <BookmarkPlus v-else class="size-4" aria-hidden="true" />
            <span>
              {{
                savedAssetIds.has(activeLightboxPhoto.assetId)
                  ? t('immich.activity.saved')
                  : t('immich.activity.saveCopy')
              }}
            </span>
          </Button>
        </div>

        <!-- Close button -->
        <button
          type="button"
          class="absolute top-4 right-4 flex size-10 items-center justify-center rounded-full bg-white/10 text-white transition-colors hover:bg-white/20"
          :aria-label="t('immich.activity.close')"
          @click="closeLightbox"
        >
          <X class="size-5" />
        </button>

        <!-- Prev / Next -->
        <template v-if="photos.length > 1">
          <button
            type="button"
            class="absolute left-4 top-1/2 flex size-10 -translate-y-1/2 items-center justify-center rounded-full bg-white/10 text-white transition-colors hover:bg-white/20 disabled:opacity-30"
            :disabled="lightboxIndex === 0"
            :aria-label="t('immich.activity.previous')"
            @click="lightboxGo(lightboxIndex - 1)"
          >
            <ChevronLeft class="size-6" />
          </button>
          <button
            type="button"
            class="absolute right-4 top-1/2 flex size-10 -translate-y-1/2 items-center justify-center rounded-full bg-white/10 text-white transition-colors hover:bg-white/20 disabled:opacity-30"
            :disabled="lightboxIndex === photos.length - 1"
            :aria-label="t('immich.activity.next')"
            @click="lightboxGo(lightboxIndex + 1)"
          >
            <ChevronRight class="size-6" />
          </button>
        </template>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.immich-lightbox-enter-active,
.immich-lightbox-leave-active {
  transition: opacity 0.18s ease;
}
.immich-lightbox-enter-from,
.immich-lightbox-leave-to {
  opacity: 0;
}
</style>
