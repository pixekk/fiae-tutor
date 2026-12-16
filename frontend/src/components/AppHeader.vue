<script setup lang="ts">
import { isDark, toggleTheme } from '@/lib/theme'
import { useSessionStore } from '@/stores/session'
import AppIcon from './AppIcon.vue'

const store = useSessionStore()
</script>

<template>
  <header class="border-line bg-bg/85 sticky top-0 z-10 border-b backdrop-blur-md">
    <div
      class="mx-auto flex w-full max-w-[72rem] flex-wrap items-center gap-x-8 px-[1.125rem] pt-2 sm:py-2.5 lg:px-12"
    >
      <p class="font-mono font-bold">fiae.tutor</p>
      <nav
        class="order-last -ml-3 flex w-full sm:order-none sm:w-auto"
        aria-label="Hauptnavigation"
      >
        <RouterLink class="tab" to="/">Fragen</RouterLink>
        <RouterLink class="tab" to="/lernmodus">Lernmodus</RouterLink>
        <RouterLink v-if="store.session.is_admin" class="tab" to="/dokumente">Dokumente</RouterLink>
      </nav>
      <div class="ml-auto flex min-w-0 items-center gap-3">
        <span v-if="store.session.email" class="text-muted hidden truncate text-sm md:block">
          {{ store.session.email }}
        </span>
        <button
          type="button"
          class="hover:text-accent hover:border-accent border-line bg-raised grid size-11 place-items-center rounded-[0.625rem] border transition-colors"
          :aria-label="isDark ? 'Helles Design' : 'Dunkles Design'"
          @click="toggleTheme"
        >
          <AppIcon :name="isDark ? 'sun' : 'moon'" />
        </button>
      </div>
    </div>
  </header>
</template>

<style scoped>
.tab {
  padding: 0.6rem 0.75rem;
  color: var(--muted);
  font-size: 0.95rem;
  font-weight: 500;
  transition: color 150ms;
}

.tab:hover {
  color: var(--accent);
}

.tab.router-link-exact-active {
  color: var(--accent);
}
</style>
