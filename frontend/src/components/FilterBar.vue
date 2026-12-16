<script setup lang="ts">
import { useSessionStore } from '@/stores/session'

const store = useSessionStore()
</script>

<template>
  <div v-if="store.session.parts.length || store.session.years.length" class="flex gap-2">
    <select
      v-if="store.session.parts.length"
      v-model="store.filters.part"
      class="filter"
      aria-label="Prüfungsteil"
    >
      <option :value="null">Alle Teile</option>
      <option v-for="part in store.session.parts" :key="part" :value="part">{{ part }}</option>
    </select>
    <select
      v-if="store.session.years.length"
      v-model="store.filters.year"
      class="filter"
      aria-label="Jahr"
    >
      <option :value="null">Alle Jahre</option>
      <option v-for="year in store.session.years" :key="year" :value="year">{{ year }}</option>
    </select>
  </div>
</template>

<style scoped>
.filter {
  min-height: 2.75rem;
  min-width: 0;
  padding-inline: 0.4rem;
  border: 1px solid var(--line);
  border-radius: 0.625rem;
  background: var(--raised);
  transition: border-color 150ms;
}

.filter:hover {
  border-color: var(--accent);
}
</style>
