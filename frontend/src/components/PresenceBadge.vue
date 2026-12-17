<script setup lang="ts">
import { Users } from '@lucide/vue'
import { usePresenceStore } from '@/stores/presence'

const store = usePresenceStore()
</script>

<template>
  <p
    v-if="store.count"
    class="text-muted flex items-center gap-1.5 text-xs whitespace-nowrap tabular-nums sm:text-sm"
  >
    <Users class="size-4 shrink-0" aria-hidden="true" />
    <span>
      {{ store.count.online }}<span class="max-sm:sr-only"> online</span
      ><span v-if="store.count.busy" class="hidden sm:inline lg:hidden xl:inline">
        · {{ store.count.busy }} {{ store.count.busy === 1 ? 'antwortet' : 'antworten' }}</span
      >
    </span>
  </p>
</template>
