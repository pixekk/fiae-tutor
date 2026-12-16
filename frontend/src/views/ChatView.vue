<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import ChatComposer from '@/components/ChatComposer.vue'
import ChatTurn from '@/components/ChatTurn.vue'
import { isSourcesPanelOpen } from '@/lib/sourcesPanel'
import { useChatStore } from '@/stores/chat'
import { useSessionStore } from '@/stores/session'

const FOLLOW_DISTANCE = 160

const chat = useChatStore()
const session = useSessionStore()

const pickedTurnId = ref<string | null>(null)
const selectedTurnId = computed(() => pickedTurnId.value ?? chat.turns.at(-1)?.id)

function scrollToEnd(): void {
  window.scrollTo({ top: document.documentElement.scrollHeight })
}

async function ask(question: string): Promise<void> {
  pickedTurnId.value = null
  const finished = chat.ask(question, session.filters)
  await nextTick()
  scrollToEnd()
  await finished
}

function retry(id: string): void {
  pickedTurnId.value = null
  void chat.retry(id, session.filters)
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
  <main class="page" :class="{ 'is-margin-closed': !isSourcesPanelOpen }">
    <h1 class="sr-only">Fragen an deine Unterlagen</h1>
    <div class="flex-1">
      <div v-if="!chat.turns.length" class="with-margin pt-10 pb-8 lg:pt-16">
        <div>
          <p class="text-3xl leading-tight font-bold text-balance">Was willst du nachschlagen?</p>
          <p class="text-muted mt-3 max-w-[52ch]">
            Die Antwort kommt nur aus deinen Unterlagen. Steht dort nichts dazu, erfährst du das
            auch.
          </p>
        </div>
        <p
          v-if="isSourcesPanelOpen"
          class="text-muted hidden pt-2 text-[0.9rem] leading-snug lg:block"
        >
          Hier am Rand stehen die Quellen zu jeder Antwort.
        </p>
      </div>
      <ChatTurn
        v-for="turn in chat.turns"
        :key="turn.id"
        :turn="turn"
        :is-active="turn.id === chat.activeId"
        :is-selected="turn.id === selectedTurnId"
        @select="pickedTurnId = turn.id"
        @retry="retry(turn.id)"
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
