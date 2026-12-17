<script setup lang="ts">
import { X } from '@lucide/vue'
import { computed, onMounted, useTemplateRef } from 'vue'

const props = defineProps<{ src: string; width: number; height: number }>()
defineEmits<{ close: [] }>()

const MAX_SCALE = 3
const VIEWPORT_SHARE = 0.85

const dialog = useTemplateRef<HTMLDialogElement>('dialog')
const enlargedWidth = computed(() => {
  const fitting = Math.min(
    (window.innerWidth * VIEWPORT_SHARE) / props.width,
    (window.innerHeight * VIEWPORT_SHARE) / props.height,
  )
  return Math.round(props.width * Math.min(MAX_SCALE, Math.max(1, fitting)))
})

onMounted(() => dialog.value!.showModal())
</script>

<template>
  <dialog
    ref="dialog"
    class="diagram-dialog"
    aria-label="Diagramm vergrößert"
    @close="$emit('close')"
    @click.self="dialog!.close()"
  >
    <button
      type="button"
      class="close"
      aria-label="Schließen"
      title="Schließen"
      @click="dialog!.close()"
    >
      <X class="size-5" />
    </button>
    <div class="content">
      <img :src="src" :width="enlargedWidth" alt="Diagramm" />
    </div>
  </dialog>
</template>

<style scoped>
.diagram-dialog {
  max-width: 95vw;
  max-height: 95dvh;
  margin: auto;
  border: 1px solid var(--line);
  border-radius: 0.875rem;
  background: var(--raised);
  color: var(--ink);
  box-shadow: 0 16px 48px rgb(0 0 0 / 0.4);
}

.diagram-dialog::backdrop {
  background: rgb(0 0 0 / 0.5);
  backdrop-filter: blur(8px);
}

.content {
  max-height: calc(95dvh - 2px);
  overflow: auto;
  padding: 3.25rem 1.25rem 1.25rem;
}

.content img {
  max-width: none;
  height: auto;
  margin-inline: auto;
}

.close {
  position: absolute;
  top: 0.25rem;
  right: 0.25rem;
  display: grid;
  place-items: center;
  width: 2.75rem;
  height: 2.75rem;
  border-radius: 0.625rem;
  background: var(--raised);
}

.close:hover {
  color: var(--accent);
}
</style>
