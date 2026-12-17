<script setup lang="ts">
import { ChevronDown, Plus, Trash2 } from '@lucide/vue'
import { onMounted, onUnmounted, ref, useTemplateRef } from 'vue'
import { chatTitle } from '@/lib/chats'
import { useChatStore } from '@/stores/chat'

const store = useChatStore()
const isOpen = ref(false)
const container = useTemplateRef<HTMLElement>('container')

function pick(id: string): void {
  store.open(id)
  isOpen.value = false
}

function start(): void {
  store.start()
  isOpen.value = false
}

function closeOutside(event: PointerEvent): void {
  if (!container.value!.contains(event.target as Node)) isOpen.value = false
}

onMounted(() => document.addEventListener('pointerdown', closeOutside))
onUnmounted(() => document.removeEventListener('pointerdown', closeOutside))
</script>

<template>
  <div
    v-if="store.savedChats.length"
    ref="container"
    class="bg-bg relative flex gap-2 py-2"
    @keydown.esc="isOpen = false"
  >
    <button type="button" class="chat-button" :disabled="!store.turns.length" @click="start">
      <Plus class="size-4" />
      Neuer Chat
    </button>
    <button
      type="button"
      class="chat-button"
      :aria-expanded="isOpen"
      aria-controls="chat-list"
      @click="isOpen = !isOpen"
    >
      Chats ({{ store.savedChats.length }})
      <ChevronDown class="size-4 transition-transform" :class="{ 'rotate-180': isOpen }" />
    </button>
    <ul v-show="isOpen" id="chat-list" class="chat-list" aria-label="Gespeicherte Chats">
      <li v-for="chat in store.savedChats" :key="chat.id" class="flex items-center">
        <button
          type="button"
          class="hover:text-accent min-h-11 min-w-0 flex-1 truncate px-3 text-left text-sm"
          :class="{ 'text-accent font-semibold': chat.id === store.currentId }"
          :aria-current="chat.id === store.currentId"
          @click="pick(chat.id)"
        >
          {{ chatTitle(chat) }}
        </button>
        <button
          type="button"
          class="text-muted hover:text-red grid size-11 shrink-0 place-items-center"
          :aria-label="`Chat löschen: ${chatTitle(chat)}`"
          title="Chat löschen"
          @click="store.remove(chat.id)"
        >
          <Trash2 class="size-4" />
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.chat-button {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  min-height: 2.75rem;
  padding-inline: 0.75rem;
  border: 1px solid var(--line);
  border-radius: 0.625rem;
  background: var(--raised);
  font-size: 0.875rem;
  transition: border-color 150ms;
}

.chat-button:hover:enabled {
  border-color: var(--accent);
}

.chat-button:disabled {
  opacity: 0.5;
}

.chat-list {
  position: absolute;
  top: calc(100% - 0.25rem);
  width: min(24rem, calc(100vw - 2.25rem));
  max-height: 20rem;
  overflow-y: auto;
  border: 1px solid var(--line);
  border-radius: 0.625rem;
  background: var(--raised);
  box-shadow: 0 8px 24px rgb(0 0 0 / 0.2);
}
</style>
