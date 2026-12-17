import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api/client'
import type { PresenceCount } from '@/api/types'
import { pollWhileVisible } from '@/lib/poll'

const INTERVAL = 30_000

export const usePresenceStore = defineStore('presence', () => {
  const count = ref<PresenceCount | null>(null)

  async function refresh(): Promise<void> {
    try {
      count.value = await api.presence()
    } catch {
      return
    }
  }

  return { count, refresh, ...pollWhileVisible(refresh, INTERVAL) }
})
