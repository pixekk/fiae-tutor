<script setup lang="ts">
import { Moon, PanelRightClose, PanelRightOpen, Sun } from '@lucide/vue'
import { useRoute } from 'vue-router'
import { isSourcesPanelOpen } from '@/lib/sourcesPanel'
import { isDark, toggleTheme } from '@/lib/theme'
import { useSessionStore } from '@/stores/session'

const store = useSessionStore()
const route = useRoute()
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
          v-if="route.path === '/'"
          type="button"
          class="icon-button"
          :aria-label="isSourcesPanelOpen ? 'Quellen ausblenden' : 'Quellen einblenden'"
          :title="isSourcesPanelOpen ? 'Quellen ausblenden' : 'Quellen einblenden'"
          @click="isSourcesPanelOpen = !isSourcesPanelOpen"
        >
          <component :is="isSourcesPanelOpen ? PanelRightClose : PanelRightOpen" class="size-5" />
        </button>
        <button
          type="button"
          class="icon-button"
          :aria-label="isDark ? 'Helles Design' : 'Dunkles Design'"
          @click="toggleTheme"
        >
          <component :is="isDark ? Sun : Moon" class="size-5" />
        </button>
      </div>
    </div>
  </header>
</template>

<style scoped>
.icon-button {
  display: grid;
  flex-shrink: 0;
  place-items: center;
  width: 2.75rem;
  height: 2.75rem;
  border: 1px solid var(--line);
  border-radius: 0.625rem;
  background: var(--raised);
  transition:
    border-color 150ms,
    color 150ms;
}

.icon-button:hover {
  border-color: var(--accent);
  color: var(--accent);
}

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
