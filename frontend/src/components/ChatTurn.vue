<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef } from 'vue'
import { renderMarkdown } from '@/lib/markdown'
import { isSourcesPanelOpen } from '@/lib/sourcesPanel'
import { formatStats } from '@/lib/stats'
import type { Turn } from '@/stores/chat'
import SourceChip from './SourceChip.vue'

const props = defineProps<{ turn: Turn; isActive: boolean }>()
defineEmits<{ retry: [] }>()

const openSources = ref<Record<string, boolean>>({})
const sourceList = useTemplateRef<HTMLElement>('sourceList')
const cited = computed(
  () => new Set([...props.turn.answer.matchAll(/\[(\d{1,2})\]/g)].map((match) => Number(match[1]))),
)
const html = computed(() => renderMarkdown(props.turn.answer, props.turn.sources.length))

async function showCitation(event: MouseEvent): Promise<void> {
  const button = (event.target as HTMLElement).closest<HTMLElement>('[data-source]')
  if (!button) return
  const index = Number(button.dataset.source) - 1
  isSourcesPanelOpen.value = true
  openSources.value[props.turn.sources[index]!.id] = true
  await nextTick()
  const chip = sourceList.value!.children[index] as HTMLElement
  chip.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  chip.querySelector('button')!.focus({ preventScroll: true })
}
</script>

<template>
  <article class="with-margin py-7">
    <div class="min-w-0">
      <h2 class="mb-3 max-w-[52ch] text-xl leading-snug font-bold break-words">
        {{ turn.question }}
      </h2>
      <p v-if="isActive && !turn.answer" class="searching text-muted" role="status">
        {{ turn.sources.length ? 'Schreibt die Antwort' : 'Sucht in deinen Unterlagen' }}
      </p>
      <!-- eslint-disable-next-line vue/no-v-html -->
      <div v-if="turn.answer" class="prose" @click="showCitation" v-html="html"></div>
      <p v-if="turn.stats" class="text-muted mt-3 text-xs tabular-nums">
        {{ formatStats(turn.stats) }}
      </p>
      <div v-if="turn.error" class="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2" role="alert">
        <p class="text-red font-semibold">{{ turn.error }}</p>
        <button type="button" class="btn btn-plain" @click="$emit('retry')">
          Noch einmal fragen
        </button>
      </div>
    </div>
    <aside
      v-if="turn.sources.length"
      v-show="isSourcesPanelOpen"
      class="mt-5 min-w-0 lg:mt-0"
      aria-label="Quellen"
    >
      <ol ref="sourceList" class="grid gap-2">
        <li
          v-for="(source, index) in turn.sources"
          :key="source.id"
          class="scroll-mt-32 scroll-mb-48"
        >
          <SourceChip
            v-model:open="openSources[source.id]"
            :source="source"
            :number="index + 1"
            :is-cited="cited.has(index + 1)"
          />
        </li>
      </ol>
    </aside>
  </article>
</template>

<style scoped>
.searching {
  animation: breathe 1.6s ease-in-out infinite alternate;
}

@keyframes breathe {
  to {
    opacity: 0.55;
  }
}
</style>
