<script setup lang="ts">
import { CornerDownLeft, Square, Trash2 } from '@lucide/vue'
import { computed, nextTick, ref, useTemplateRef, watch } from 'vue'
import { formatStats } from '@/lib/stats'
import { useChatStore } from '@/stores/chat'
import { useHealthStore } from '@/stores/health'
import { usePresenceStore } from '@/stores/presence'
import { useSessionStore } from '@/stores/session'
import FilterBar from './FilterBar.vue'
import HealthNotice from './HealthNotice.vue'

const emit = defineEmits<{ ask: [question: string] }>()

const chat = useChatStore()
const health = useHealthStore()
const presence = usePresenceStore()
const session = useSessionStore()
const canAsk = computed(() => health.isOnline && session.userKey !== null)
const question = ref('')
const isWaitingForOthers = computed(() => {
  const turn = chat.turns.at(-1)
  const isOwnTurn = turn?.answer || turn?.position === 0
  return chat.isStreaming && !isOwnTurn && presence.isOthersTurn
})
const latestStats = computed(() => {
  const stats = chat.turns.at(-1)?.stats
  return stats ? formatStats(stats) : null
})
const input = useTemplateRef<HTMLTextAreaElement>('input')

watch(question, async () => {
  await nextTick()
  const field = input.value!
  field.style.height = 'auto'
  field.style.height = `${field.scrollHeight}px`
})

function submit(): void {
  const text = question.value.trim()
  if (!text || chat.isStreaming || !canAsk.value) return
  question.value = ''
  void presence.refresh()
  emit('ask', text)
}

function submitOnEnter(event: KeyboardEvent): void {
  const isTouch = window.matchMedia('(pointer: coarse)').matches
  if (event.shiftKey || event.isComposing || isTouch) return
  event.preventDefault()
  submit()
}
</script>

<template>
  <form class="bg-bg pt-3 pb-[max(2rem,env(safe-area-inset-bottom))]" @submit.prevent="submit">
    <HealthNotice />
    <p v-if="isWaitingForOthers" class="text-muted mb-2.5 text-sm" role="status">
      Anderer Nutzer wird gerade bedient, deine Antwort kann etwas dauern
    </p>
    <div class="mb-2.5 flex flex-wrap items-center gap-x-4 gap-y-1.5">
      <FilterBar class="opens-up" />
      <label
        class="flex min-h-11 cursor-pointer items-center gap-2 text-sm"
        title="Sucht in Teilfragen und prüft die Antwort. Dauert länger."
      >
        <input v-model="chat.isThorough" type="checkbox" role="switch" class="switch" />
        Gründlich
      </label>
      <p
        v-if="latestStats"
        class="text-muted ml-auto hidden text-xs whitespace-nowrap tabular-nums sm:block"
      >
        {{ latestStats }}
      </p>
    </div>
    <div class="flex items-center gap-2">
      <div class="field squared min-w-0">
        <textarea
          ref="input"
          v-model="question"
          class="max-h-56 min-h-[84px] resize-none px-5 py-7"
          rows="1"
          maxlength="4000"
          aria-label="Deine Frage"
          placeholder="Deine Frage"
          @keydown.enter="submitOnEnter"
        ></textarea>
        <button
          v-if="chat.isStreaming"
          type="button"
          class="btn-send m-[22px] size-10"
          aria-label="Antwort anhalten"
          title="Antwort anhalten"
          @click="chat.stop"
        >
          <Square class="size-4 fill-current" />
        </button>
        <button
          v-else
          type="submit"
          class="btn-send m-[22px] size-10"
          aria-label="Frage senden"
          title="Frage senden"
          :disabled="!question.trim() || !canAsk"
        >
          <CornerDownLeft class="size-[18px]" />
        </button>
      </div>
      <button
        v-if="chat.turns.length"
        type="button"
        class="text-muted hover:text-accent grid size-11 shrink-0 place-items-center rounded-[0.625rem] disabled:opacity-40"
        aria-label="Chat löschen"
        title="Chat löschen"
        :disabled="chat.isStreaming"
        @click="chat.remove(chat.currentId)"
      >
        <Trash2 class="size-5" />
      </button>
    </div>
  </form>
</template>

<style scoped>
.switch {
  position: relative;
  flex-shrink: 0;
  width: 2.25rem;
  height: 1.25rem;
  border: 1px solid var(--muted);
  border-radius: 1rem;
  background: var(--sunken);
  appearance: none;
  cursor: pointer;
  transition:
    background-color 150ms,
    border-color 150ms;
}

.switch::after {
  content: '';
  position: absolute;
  inset: 0.125rem auto 0.125rem 0.125rem;
  aspect-ratio: 1;
  border-radius: 50%;
  background: var(--muted);
  transition:
    translate 150ms,
    background-color 150ms;
}

.switch:checked {
  border-color: var(--accent);
  background: var(--accent);
}

.switch:checked::after {
  background: var(--on-accent);
  translate: 1rem;
}
</style>
