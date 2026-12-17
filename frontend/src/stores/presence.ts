import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api } from '@/api/client'
import type { PresenceCount } from '@/api/types'
import { useChatStore } from './chat'
import { useExamStore } from './exam'

const INTERVAL = 30_000

export const usePresenceStore = defineStore('presence', () => {
  const count = ref<PresenceCount | null>(null)
  const othersBusy = ref(0)
  const isOthersTurn = computed(() => othersBusy.value > 0)
  let timer: number | undefined

  function ownRequests(): number {
    const isExamBusy = ['drawing', 'grading'].includes(useExamStore().status)
    return Number(useChatStore().isStreaming) + Number(isExamBusy)
  }

  async function refresh(): Promise<void> {
    const own = ownRequests()
    try {
      count.value = await api.presence()
      othersBusy.value = Math.max(0, count.value.busy - own)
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

  return { count, isOthersTurn, refresh, start, stop }
})
