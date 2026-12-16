<script setup lang="ts">
import { ChevronDown } from '@lucide/vue'
import { computed, ref, useId, watch } from 'vue'
import { api, toApiError } from '@/api/client'
import type { Source, SourceDetail } from '@/api/types'

const props = withDefaults(defineProps<{ source: Source; number?: number; isCited?: boolean }>(), {
  number: undefined,
  isCited: true,
})
const isOpen = defineModel<boolean>('open', { default: false })

const detail = ref<SourceDetail | null>(null)
const error = ref<string | null>(null)
const previewId = useId()

const fileName = computed(() => props.source.file.split('/').at(-1))
const folder = computed(() => props.source.file.split('/').slice(0, -1).join(', '))

watch(
  isOpen,
  async (open) => {
    if (!open || detail.value) return
    error.value = null
    try {
      detail.value = await api.source(props.source.id)
    } catch (cause) {
      error.value = toApiError(cause).message
    }
  },
  { immediate: true },
)
</script>

<template>
  <div class="text-[0.9rem] leading-snug">
    <button
      type="button"
      class="chip"
      :class="{ 'is-cited': isCited }"
      :aria-expanded="isOpen"
      :aria-controls="previewId"
      @click="isOpen = !isOpen"
    >
      <span v-if="number" class="number">
        {{ number }}<span class="sr-only">{{ isCited ? ', zitiert' : ', nicht zitiert' }}</span>
      </span>
      <span class="min-w-0 flex-1 text-left">
        <span class="block font-semibold break-words">
          {{ fileName }}<template v-if="source.page">, Seite {{ source.page }}</template
          ><template v-if="source.beruf"> ({{ source.beruf.toUpperCase() }})</template>
        </span>
        <span v-if="folder" class="text-muted block">{{ folder }}</span>
      </span>
      <ChevronDown
        class="text-muted size-5 shrink-0 transition-transform duration-200"
        :class="{ 'rotate-180': isOpen }"
      />
    </button>
    <div :id="previewId" class="preview" :class="{ 'is-open': isOpen }" :inert="!isOpen">
      <div class="overflow-hidden">
        <p v-if="error" class="text-red px-3 py-2">{{ error }}</p>
        <p v-else-if="!detail" class="text-muted px-3 py-2">Textstelle wird geladen</p>
        <p
          v-else
          class="max-h-80 overflow-y-auto px-3 py-2 break-words whitespace-pre-wrap"
          v-text="detail.text"
        ></p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.chip {
  display: flex;
  align-items: flex-start;
  gap: 0.6rem;
  width: 100%;
  min-height: 2.75rem;
  padding: 0.6rem 0.75rem;
  border: 1px solid transparent;
  border-radius: 0.625rem;
  color: var(--muted);
  transition:
    background-color 200ms,
    border-color 200ms,
    color 200ms;
}

.chip.is-cited {
  border-color: color-mix(in oklab, var(--accent) 40%, var(--line));
  background: var(--raised);
  color: var(--ink);
}

.number {
  min-width: 1.5rem;
  border-radius: 0.375rem;
  font-family: var(--font-mono);
  font-size: 0.8rem;
  font-weight: 700;
  line-height: 1.3rem;
  text-align: center;
  transition:
    background-color 200ms,
    color 200ms;
}

.is-cited .number {
  background: var(--accent-soft);
  color: var(--accent);
}

.chip:hover,
.chip[aria-expanded='true'] {
  border-color: var(--accent);
}

.preview {
  display: grid;
  grid-template-rows: 0fr;
  transition: grid-template-rows 220ms cubic-bezier(0.16, 1, 0.3, 1);
}

.preview.is-open {
  grid-template-rows: 1fr;
}
</style>
