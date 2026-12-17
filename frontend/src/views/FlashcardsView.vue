<script setup lang="ts">
import { ChevronLeft, ChevronRight, Download, Trash2 } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { copyCode } from '@/lib/copyCode'
import { downloadText, flashcardsToMarkdown } from '@/lib/flashcards'
import { renderMarkdown } from '@/lib/markdown'
import { useFlashcardStore } from '@/stores/flashcards'

const store = useFlashcardStore()
const index = ref(0)
const isAnswerOpen = ref(false)
const card = computed(() => store.cards[index.value])
const html = computed(() => renderMarkdown(card.value?.answer ?? ''))

function move(step: number): void {
  index.value = (index.value + step + store.cards.length) % store.cards.length
}

function remove(): void {
  store.remove(card.value!.id)
  index.value = Math.max(0, Math.min(index.value, store.cards.length - 1))
}

function download(): void {
  downloadText('lernkarten.md', flashcardsToMarkdown(store.cards))
}

watch(card, () => (isAnswerOpen.value = false))
</script>

<template>
  <main class="page is-margin-closed">
    <div class="with-margin flex-1 pt-8 pb-12 lg:pt-12">
      <section class="min-w-0">
        <div class="mb-6 flex flex-wrap items-center justify-between gap-3">
          <h1 class="text-3xl leading-tight font-bold">Lernkarten</h1>
          <button v-if="card" type="button" class="btn btn-plain gap-2" @click="download">
            <Download class="size-4" />
            Als Markdown exportieren
          </button>
        </div>
        <p v-if="!card" class="max-w-[60ch]">
          Noch keine Lernkarten. Unter jeder Antwort im Chat gibt es „Als Lernkarte speichern“.
        </p>
        <template v-else>
          <article class="border-line bg-raised rounded-[0.625rem] border p-5">
            <h2 class="text-xl font-bold break-words whitespace-pre-wrap">{{ card.question }}</h2>
            <button
              type="button"
              class="btn btn-plain mt-5"
              :aria-expanded="isAnswerOpen"
              @click="isAnswerOpen = !isAnswerOpen"
            >
              {{ isAnswerOpen ? 'Antwort verbergen' : 'Antwort zeigen' }}
            </button>
            <div v-if="isAnswerOpen" class="mt-5">
              <!-- eslint-disable-next-line vue/no-v-html -->
              <div class="prose" @click="copyCode" v-html="html"></div>
              <ol
                v-if="card.sources.length"
                class="text-muted border-line mt-5 list-decimal border-t pt-3 pl-5 text-sm"
                aria-label="Quellen"
              >
                <li v-for="source in card.sources" :key="source.id" class="break-words">
                  {{ source.label }}
                </li>
              </ol>
            </div>
          </article>
          <div class="mt-4 flex flex-wrap items-center gap-2">
            <button type="button" class="btn btn-plain" aria-label="Vorige Karte" @click="move(-1)">
              <ChevronLeft class="size-5" />
            </button>
            <p class="text-muted min-w-20 text-center tabular-nums" aria-live="polite">
              {{ index + 1 }} von {{ store.cards.length }}
            </p>
            <button type="button" class="btn btn-plain" aria-label="Nächste Karte" @click="move(1)">
              <ChevronRight class="size-5" />
            </button>
            <button type="button" class="btn btn-plain ml-auto gap-2" @click="remove">
              <Trash2 class="size-4" />
              Löschen
            </button>
          </div>
        </template>
      </section>
    </div>
  </main>
</template>
