<script setup lang="ts">
import { CornerDownLeft, Square } from '@lucide/vue'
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
  <form class="bg-bg pt-3 pb-[max(1rem,env(safe-area-inset-bottom))]" @submit.prevent="submit">
    <HealthNotice />
    <button
      v-if="chat.turns.length"
      type="button"
      class="text-muted hover:text-accent mb-1 block min-h-8 text-sm underline-offset-4 hover:underline"
      :class="{ invisible: chat.isStreaming }"
      @click="chat.clear"
    >
      Verlauf löschen
    </button>
    <div class="field squared">
      <textarea
        ref="input"
        v-model="question"
        class="max-h-56 min-h-[42px] resize-none"
        rows="1"
        maxlength="4000"
        aria-label="Deine Frage"
        placeholder="Deine Frage"
        @keydown.enter="submitOnEnter"
      ></textarea>
      <button
        v-if="chat.isStreaming"
        type="button"
        class="btn-send"
        aria-label="Antwort anhalten"
        title="Antwort anhalten"
        @click="chat.stop"
      >
        <Square class="size-4 fill-current" />
      </button>
      <button
        v-else
        type="submit"
        class="btn-send"
        aria-label="Frage senden"
        title="Frage senden"
        :disabled="!question.trim() || !health.isOnline"
      >
        <CornerDownLeft class="size-[18px]" />
      </button>
    </div>
    <FilterBar class="mt-2.5" />
  </form>
</template>
