<script setup lang="ts">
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
  field.style.height = `${field.scrollHeight + 2}px`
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
  <form class="bg-sheet pt-3 pb-[max(1rem,env(safe-area-inset-bottom))]" @submit.prevent="submit">
    <HealthNotice />
    <textarea
      ref="input"
      v-model="question"
      class="field squared block max-h-56 min-h-[44px] sm:min-h-[72px] resize-none px-[14px] py-[7px]"
      rows="1"
      maxlength="4000"
      aria-label="Deine Frage"
      placeholder="Deine Frage"
      @keydown.enter="submitOnEnter"
    ></textarea>
    <div class="mt-2.5 flex items-center gap-2">
      <FilterBar />
      <button
        v-if="chat.isStreaming"
        type="button"
        class="btn btn-plain ml-auto"
        @click="chat.stop"
      >
        Anhalten
      </button>
      <button
        v-else
        type="submit"
        class="btn btn-primary ml-auto"
        :disabled="!question.trim() || !health.isOnline"
      >
        Fragen
      </button>
    </div>
  </form>
</template>
