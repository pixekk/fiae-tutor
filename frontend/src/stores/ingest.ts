import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, toApiError } from '@/api/client'
import type { IngestStatus } from '@/api/types'
import { useSessionStore } from './session'

const POLL_INTERVAL = 1500

export const useIngestStore = defineStore('ingest', () => {
  const status = ref<IngestStatus | null>(null)
  const error = ref<string | null>(null)
  let timer: number | undefined

  async function update(request: () => Promise<IngestStatus>): Promise<void> {
    window.clearTimeout(timer)
    const wasRunning = status.value?.run.running
    try {
      status.value = await request()
      error.value = null
    } catch (cause) {
      error.value = toApiError(cause).message
    }
    if (status.value?.run.running) timer = window.setTimeout(load, POLL_INTERVAL)
    else if (wasRunning) await useSessionStore().load()
  }

  const load = () => update(api.ingestStatus)
  const start = (force: boolean) => update(() => api.startIngest(force))
  const stopPolling = () => window.clearTimeout(timer)

  return { status, error, load, start, stopPolling }
})
