<script setup lang="ts">
import { CircleUser, LogOut, Moon, PanelRightClose, PanelRightOpen, Sun } from '@lucide/vue'
import { useRoute } from 'vue-router'
import { isSourcesPanelOpen } from '@/lib/sourcesPanel'
import { isDark, toggleTheme } from '@/lib/theme'
import { useSessionStore } from '@/stores/session'
import ModelStatus from './ModelStatus.vue'
import PresenceBadge from './PresenceBadge.vue'

const store = useSessionStore()
const route = useRoute()

// Diese Adresse beantwortet Cloudflare Access, nicht die App. Lokal gibt es sie deshalb nicht.
const LOGOUT_URL = '/cdn-cgi/access/logout'
</script>

<template>
  <header class="border-line bg-bg/85 sticky top-0 z-10 border-b backdrop-blur-md">
    <div
      class="mx-auto flex w-full max-w-[72rem] flex-wrap items-center gap-x-2 px-[1.125rem] pt-2 lg:min-h-16 lg:max-w-none lg:flex-nowrap lg:gap-x-4 lg:px-5 lg:py-2.5 2xl:max-w-[72rem] 2xl:gap-x-8 2xl:px-12"
    >
      <p class="font-mono font-bold">fiae.tutor</p>
      <nav
        class="order-last -mx-3 flex w-[calc(100%+1.5rem)] [scrollbar-width:none] overflow-x-auto lg:order-none lg:mx-0 lg:w-auto lg:min-w-0"
        aria-label="Hauptnavigation"
      >
        <RouterLink class="tab" to="/">Fragen</RouterLink>
        <RouterLink class="tab" to="/pruefungsmodus">Prüfungsmodus</RouterLink>
        <RouterLink class="tab" to="/lernstand">Lernstand</RouterLink>
        <RouterLink class="tab" to="/lernkarten">Lernkarten</RouterLink>
        <RouterLink v-if="store.session.is_admin" class="tab" to="/dokumente">Dokumente</RouterLink>
      </nav>
      <div
        class="ml-auto flex shrink-0 items-center gap-1.5 sm:gap-2 2xl:absolute 2xl:top-2.5 2xl:right-5"
      >
        <ModelStatus />
        <PresenceBadge class="mr-1" />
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
          :title="isDark ? 'Helles Design' : 'Dunkles Design'"
          @click="toggleTheme"
        >
          <component :is="isDark ? Sun : Moon" class="size-5" />
        </button>
        <button
          type="button"
          class="icon-button"
          aria-label="Account"
          :title="store.session.email ? 'Account' : 'Anmeldung wird geladen'"
          :disabled="!store.session.email"
          popovertarget="account-menu"
        >
          <CircleUser class="size-5" />
        </button>
        <div v-if="store.session.email" id="account-menu" popover class="account-menu">
          <p class="text-muted text-sm">Angemeldet als</p>
          <p class="font-medium break-all">{{ store.session.email }}</p>
          <a
            :href="LOGOUT_URL"
            class="border-line hover:text-accent mt-3 flex min-h-11 items-center gap-2 border-t pt-2"
            @click="store.forget"
          >
            <LogOut class="size-4" />
            Abmelden
          </a>
        </div>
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

.icon-button:hover:enabled {
  border-color: var(--accent);
  color: var(--accent);
}

.icon-button:disabled {
  opacity: 0.5;
}

.account-menu {
  inset: 3.875rem 1.125rem auto auto;
  width: 16rem;
  padding: 0.875rem 1rem 0.5rem;
  border: 1px solid var(--line);
  border-radius: 0.625rem;
  background: var(--raised);
  color: var(--ink);
  box-shadow: 0 8px 24px rgb(0 0 0 / 0.2);
}

@media (width >= 64rem) {
  .account-menu {
    right: 1.25rem;
  }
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
