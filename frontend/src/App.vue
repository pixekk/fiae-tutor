<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import AppHeader from './components/AppHeader.vue'
import { useHealthStore } from './stores/health'
import { usePresenceStore } from './stores/presence'
import { useSessionStore } from './stores/session'

const health = useHealthStore()
const presence = usePresenceStore()
const session = useSessionStore()

onMounted(() => {
  health.start()
  void session.ensureLoaded()
  void session.loadOptions()
  presence.start()
})

onUnmounted(() => {
  health.stop()
  presence.stop()
})
</script>

<template>
  <div class="flex min-h-dvh flex-col">
    <AppHeader />
    <RouterView />
  </div>
</template>
