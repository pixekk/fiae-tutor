<script setup lang="ts">
import { computed } from 'vue'
import { useHealthStore } from '@/stores/health'

const STATUS = {
  ready: { color: 'bg-green', label: 'Modell bereit' },
  slow: { color: 'bg-yellow', label: 'Modell antwortet gerade langsam' },
  waiting: { color: 'bg-yellow', label: 'Modell ausgelastet, Anfragen warten' },
  offline: { color: 'bg-red', label: 'Modell offline' },
}
const UNKNOWN = { color: 'bg-muted', label: 'Modellstatus wird geprüft' }

const store = useHealthStore()
const current = computed(() => (store.status ? STATUS[store.status] : UNKNOWN))
const label = computed(() =>
  store.problem ? `${current.value.label}: ${store.problem}` : current.value.label,
)
</script>

<template>
  <span
    class="grid size-6 shrink-0 place-items-center"
    role="img"
    :aria-label="label"
    :title="label"
  >
    <span class="size-2.5 rounded-full" :class="current.color"></span>
  </span>
</template>
