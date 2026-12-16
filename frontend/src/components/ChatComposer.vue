<script setup lang="ts">
import { CornerDownLeft, Square, Trash2 } from '@lucide/vue'
import { nextTick, ref, useTemplateRef, watch } from 'vue'
import { useChatStore } from '@/stores/chat'
import { useHealthStore } from '@/stores/health'
import FilterBar from './FilterBar.vue'
import HealthNotice from './HealthNotice.vue'

const emit = defineEmits<{ ask: [question: string] }>()

const chat = useChatStore()
const health = useHealthStore()
const question = ref('')
const input = useTemplateRef<HTMLTextAreaElement>('input')

watch(question, async () => {
  await nextTick()
  const field = input.value!
  field.style.height = 'auto'
  field.style.height = `${field.scrollHeight}px`
})

function submit(): void {
  const text = question.value.trim()
  if (!text || chat.isStreaming || !health.isOnline) return
  question.value = ''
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
    <div class="mb-2.5 flex items-center">
      <FilterBar class="opens-up" />
      <button
        v-if="chat.turns.length"
        type="button"
        class="text-muted hover:text-accent -mr-2 ml-auto flex min-h-11 shrink-0 items-center gap-1.5 px-2 text-sm sm:mr-0 sm:px-0"
        :class="{ invisible: chat.isStreaming }"
        aria-label="Verlauf löschen"
        title="Verlauf löschen"
        @click="chat.clear"
      >
        <Trash2 class="size-4" />
        <span class="hidden sm:inline">Verlauf löschen</span>
      </button>
    </div>
    <div class="field squared">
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
        :disabled="!question.trim() || !health.isOnline"
      >
        <CornerDownLeft class="size-[18px]" />
      </button>
    </div>
  </form>
</template>
