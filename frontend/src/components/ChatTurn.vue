<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef } from 'vue'
import { copyCode } from '@/lib/copyCode'
import { renderMarkdown } from '@/lib/markdown'
import { isSourcesPanelOpen } from '@/lib/sourcesPanel'
import { formatStats } from '@/lib/stats'
import type { Turn } from '@/lib/chats'
import { useFlashcardStore } from '@/stores/flashcards'
import SourceChip from './SourceChip.vue'
import ThoroughSteps from './ThoroughSteps.vue'

const props = defineProps<{ turn: Turn; isActive: boolean; isSelected: boolean }>()
const emit = defineEmits<{ retry: []; select: [] }>()

const flashcards = useFlashcardStore()
const openSources = ref<Record<string, boolean>>({})
const sourceList = useTemplateRef<HTMLElement>('sourceList')
const cited = computed(
  () => new Set([...props.turn.answer.matchAll(/\[(\d{1,2})\]/g)].map((match) => Number(match[1]))),
)
const html = computed(() => renderMarkdown(props.turn.answer, props.turn.sources.length))

function handleClick(event: MouseEvent): void {
  void copyCode(event)
  void showCitation(event)
}

function showSources(): void {
  isSourcesPanelOpen.value = true
  emit('select')
}

async function showCitation(event: MouseEvent): Promise<void> {
  const button = (event.target as HTMLElement).closest<HTMLElement>('[data-source]')
  if (!button) return
  const index = Number(button.dataset.source) - 1
  showSources()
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
      <h2
        class="bg-sunken mb-5 ml-auto w-fit max-w-[85%] rounded-2xl px-4 py-2.5 font-normal tracking-normal text-wrap break-words whitespace-pre-wrap"
      >
        {{ turn.question }}
      </h2>
      <p v-if="isActive && turn.position" class="text-muted" role="status">
        Du bist Nummer {{ turn.position }} in der Warteschlange
      </p>
      <ThoroughSteps v-else-if="isActive && !turn.answer && turn.step" :step="turn.step" />
      <p v-else-if="isActive && !turn.answer" class="searching text-muted" role="status">
        {{ turn.sources.length ? 'Schreibt die Antwort' : 'Sucht in den Unterlagen' }}
      </p>
      <!-- eslint-disable-next-line vue/no-v-html -->
      <div v-if="turn.answer" class="prose" @click="handleClick" v-html="html"></div>
      <div class="text-muted mt-3 flex flex-wrap items-center gap-x-4 text-xs tabular-nums">
        <p v-if="turn.check?.total">
          Geprüft: {{ turn.check.supported }} von {{ turn.check.total }} Aussagen belegt
        </p>
        <p v-if="turn.stats" class="sm:hidden">{{ formatStats(turn.stats) }}</p>
        <button
          v-if="turn.sources.length"
          type="button"
          class="hover:text-accent hidden underline-offset-4 hover:underline lg:block"
          :class="{ 'text-accent': isSelected && isSourcesPanelOpen }"
          :aria-pressed="isSelected && isSourcesPanelOpen"
          @click="showSources"
        >
          {{ turn.sources.length === 1 ? '1 Quelle' : `${turn.sources.length} Quellen` }}
        </button>
        <button
          v-if="turn.answer && !isActive"
          type="button"
          class="hover:text-accent min-h-8 underline-offset-4 hover:underline disabled:no-underline"
          :disabled="flashcards.has(turn.id)"
          @click="flashcards.add(turn)"
        >
          {{ flashcards.has(turn.id) ? 'Als Lernkarte gespeichert' : 'Als Lernkarte speichern' }}
        </button>
      </div>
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
      class="mt-5 min-w-0 lg:fixed lg:top-[65px] lg:right-0 lg:bottom-0 lg:mt-0 lg:overflow-y-auto lg:py-7"
      :class="{ 'lg:hidden': !isSelected }"
      aria-label="Quellen"
    >
      <ol ref="sourceList" class="grid gap-2">
        <li
          v-for="(source, index) in turn.sources"
          :key="source.id"
          class="scroll-mt-32 scroll-mb-48 lg:scroll-my-7"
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
