<script setup lang="ts">
import { useHealthStore } from '@/stores/health'

const store = useHealthStore()
</script>

<template>
  <div role="status">
    <p
      v-if="store.problem"
      class="bg-red-soft mb-3 rounded-[0.625rem] px-4 py-2.5 text-[0.95rem] leading-snug"
    >
      <strong class="text-red">{{ store.problem }}</strong>
      Sobald alles wieder läuft, geht es hier weiter.
    </p>
  </div>
</template>
