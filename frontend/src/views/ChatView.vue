<script setup lang="ts">
import { nextTick, onMounted, watch } from 'vue'
import ChatComposer from '@/components/ChatComposer.vue'
import ChatTurn from '@/components/ChatTurn.vue'
import { useChatStore } from '@/stores/chat'
import { useHealthStore } from '@/stores/health'
import { useSessionStore } from '@/stores/session'

const FOLLOW_DISTANCE = 160
const examples = [
  'Was ist der Unterschied zwischen einem Router und einem Switch?',
  'Wie bringe ich eine Tabelle in die dritte Normalform?',
  'Welche Phasen hat ein Projekt nach dem Wasserfallmodell?',
]

const chat = useChatStore()
const health = useHealthStore()
const session = useSessionStore()

function scrollToEnd(): void {
  window.scrollTo({ top: document.documentElement.scrollHeight })
}

async function ask(question: string): Promise<void> {
  const finished = chat.ask(question, session.filters)
  await nextTick()
  scrollToEnd()
  await finished
}

watch(
  () => chat.turns.at(-1)?.answer,
  async () => {
    const { scrollHeight } = document.documentElement
    const isFollowing = scrollHeight - window.scrollY - window.innerHeight < FOLLOW_DISTANCE
    await nextTick()
    if (isFollowing) scrollToEnd()
  },
)

onMounted(scrollToEnd)
</script>

<template>
  <main class="page">
    <h1 class="sr-only">Fragen an deine Unterlagen</h1>
    <div class="flex-1">
      <div v-if="!chat.turns.length" class="with-margin pt-10 pb-8 lg:pt-16">
        <div>
          <p class="text-3xl leading-tight font-bold text-balance">Was willst du nachschlagen?</p>
          <p class="text-muted mt-3 max-w-[52ch]">
            Die Antwort kommt nur aus deinen Unterlagen. Steht dort nichts dazu, erfährst du das
            auch.
          </p>
          <ul class="mt-7 max-w-[60ch]">
            <li
              v-for="example in examples"
              :key="example"
              class="border-line border-t last:border-b"
            >
              <button
                type="button"
                class="text-accent w-full py-3 text-left leading-snug font-semibold enabled:hover:underline disabled:opacity-60"
                :disabled="!health.isOnline"
                @click="ask(example)"
              >
                {{ example }}
              </button>
            </li>
          </ul>
        </div>
        <p class="text-muted hidden pt-2 text-[0.9rem] leading-snug lg:block">
          Hier am Rand stehen die Quellen zu jeder Antwort.
        </p>
      </div>
      <ChatTurn
        v-for="turn in chat.turns"
        :key="turn.id"
        :turn="turn"
        :is-active="turn.id === chat.activeId"
        @retry="chat.retry(turn.id, session.filters)"
      />
      <div v-if="chat.turns.length && !chat.isStreaming" class="with-margin pb-4">
        <div>
          <button
            type="button"
            class="text-muted hover:text-accent min-h-11 text-[0.95rem] underline underline-offset-4"
            @click="chat.clear"
          >
            Verlauf löschen
          </button>
        </div>
      </div>
    </div>
    <div class="with-margin sticky bottom-0 lg:pointer-events-none">
      <ChatComposer class="lg:pointer-events-auto" @ask="ask" />
    </div>
  </main>
</template>
