<script setup lang="ts">
import type { Step } from '@/api/types'

defineProps<{ step: Step }>()

const STEPS: { name: Step; label: string }[] = [
  { name: 'subquestions', label: 'Teilfragen' },
  { name: 'sources', label: 'Quellen sammeln' },
  { name: 'check', label: 'Antwort prüfen' },
]
</script>

<template>
  <ol class="text-muted flex flex-wrap gap-x-5 gap-y-1 text-sm" role="status">
    <li
      v-for="({ name, label }, index) in STEPS"
      :key="name"
      :class="name === step ? 'text-accent font-semibold' : ''"
      :aria-current="name === step ? 'step' : undefined"
    >
      {{ index + 1 }}. {{ label }}
    </li>
  </ol>
</template>
