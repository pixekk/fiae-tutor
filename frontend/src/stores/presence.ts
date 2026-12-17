import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api/client'
import type { PresenceCount } from '@/api/types'

const INTERVAL = 30_000

export const usePresenceStore = defineStore('presence', () => {
  const count = ref<PresenceCount | null>(null)
  let timer: number | undefined

  async function refresh(): Promise<void> {
    try {
      count.value = await api.presence()
    } catch {
      return
    }
  }

  function ping(): void {
    window.clearInterval(timer)
    if (document.hidden) return
    void refresh()
    timer = window.setInterval(refresh, INTERVAL)
  }

  function start(): void {
    document.addEventListener('visibilitychange', ping)
    ping()
  }

  function stop(): void {
    document.removeEventListener('visibilitychange', ping)
    window.clearInterval(timer)
  }

  return { count, refresh, start, stop }
})
