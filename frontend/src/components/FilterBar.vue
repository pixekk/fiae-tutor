<script setup lang="ts">
import { computed } from 'vue'
import { useSessionStore } from '@/stores/session'

defineProps<{ withTopic?: boolean }>()
const topic = defineModel<string | null>('topic', { default: null })

const ABBREVIATIONS = ['sql', 'oop', 'uml']

const store = useSessionStore()
const hasFilters = computed(() => {
  const { berufe, parts, years } = store.options
  return berufe.length + parts.length + years.length > 0
})

function topicLabel(name: string): string {
  return ABBREVIATIONS.includes(name)
    ? name.toUpperCase()
    : name.charAt(0).toUpperCase() + name.slice(1)
}
</script>

<template>
  <div v-if="hasFilters" class="flex flex-wrap gap-1.5 sm:gap-2">
    <select
      v-if="store.options.berufe.length"
      v-model="store.filters.beruf"
      class="filter"
      aria-label="Beruf"
    >
      <option :value="null">Alle Berufe</option>
      <option v-for="beruf in store.options.berufe" :key="beruf" :value="beruf">
        {{ beruf.toUpperCase() }}
      </option>
    </select>
    <select
      v-if="store.options.parts.length"
      v-model="store.filters.part"
      class="filter"
      aria-label="Prüfungsteil"
    >
      <option :value="null">Alle Teile</option>
      <option v-for="part in store.options.parts" :key="part" :value="part">{{ part }}</option>
    </select>
    <select
      v-if="store.options.years.length"
      v-model="store.filters.year"
      class="filter"
      aria-label="Jahr"
    >
      <option :value="null">Alle Jahre</option>
      <option v-for="year in store.options.years" :key="year" :value="year">{{ year }}</option>
    </select>
    <select
      v-if="withTopic && store.options.topics.length"
      v-model="topic"
      class="filter"
      aria-label="Thema"
    >
      <option :value="null">Alle Themen</option>
      <option v-for="name in store.options.topics" :key="name" :value="name">
        {{ topicLabel(name) }}
      </option>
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
  font-size: 0.875rem;
  transition: border-color 150ms;
}

.filter:hover {
  border-color: var(--accent);
}

/* Nur so lässt sich festlegen, in welche Richtung die Liste aufgeht. Ohne Unterstützung bleibt es
   bei der normalen Auswahlliste des Browsers. */
@supports (appearance: base-select) {
  .filter,
  .filter::picker(select) {
    appearance: base-select;
  }

  .filter {
    align-items: center;
    gap: 0.35rem;
  }

  .filter::picker-icon {
    content: '';
    width: 0.4rem;
    height: 0.4rem;
    margin-inline: 0.1rem;
    border: solid var(--muted);
    border-width: 0 1.5px 1.5px 0;
    transform: translateY(-25%) rotate(45deg);
  }

  .opens-up .filter::picker-icon {
    transform: translateY(25%) rotate(-135deg);
  }

  .filter::picker(select) {
    max-height: 18rem;
    margin-block: 0.375rem;
    padding: 0.25rem;
    border: 1px solid var(--line);
    border-radius: 0.625rem;
    background: var(--raised);
    color: var(--ink);
  }

  .opens-up .filter::picker(select) {
    position-area: block-start span-inline-end;
  }

  .filter option {
    min-height: 2.25rem;
    padding-inline: 0.5rem;
    border-radius: 0.375rem;
  }

  .filter option:is(:hover, :focus-visible) {
    background: var(--accent-soft);
    outline: none;
  }

  .filter option:checked {
    color: var(--accent);
  }
}
</style>
