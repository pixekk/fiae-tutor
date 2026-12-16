<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'

const props = defineProps<{ startedAt: number; finishedAt: number | null }>()

const now = ref(Date.now())
const interval = window.setInterval(() => (now.value = Date.now()), 1000)
onBeforeUnmount(() => window.clearInterval(interval))

const time = computed(() => {
  const end = props.finishedAt ?? now.value
  const seconds = Math.max(0, Math.floor((end - props.startedAt) / 1000))
  const rest = String(seconds % 60).padStart(2, '0')
  return `${Math.floor(seconds / 60)}:${rest}`
})
</script>

<template>
  <span class="text-muted font-mono tabular-nums" role="timer" aria-label="Bearbeitungszeit">
    {{ time }}
  </span>
</template>
