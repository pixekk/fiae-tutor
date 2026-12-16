<script setup lang="ts">
import { computed } from 'vue'
import { useSessionStore } from '@/stores/session'

const store = useSessionStore()
const hasFilters = computed(() => {
  const { berufe, parts, years } = store.session
  return berufe.length + parts.length + years.length > 0
})
</script>

<template>
  <div v-if="hasFilters" class="flex flex-wrap gap-2">
    <select
      v-if="store.session.berufe.length"
      v-model="store.filters.beruf"
      class="filter"
      aria-label="Beruf"
    >
      <option :value="null">Alle Berufe</option>
      <option v-for="beruf in store.session.berufe" :key="beruf" :value="beruf">
        {{ beruf.toUpperCase() }}
      </option>
    </select>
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
