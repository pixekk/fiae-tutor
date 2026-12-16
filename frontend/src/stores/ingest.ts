import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, toApiError } from '@/api/client'
import type { IngestStatus } from '@/api/types'

export const useIngestStore = defineStore('ingest', () => {
  const status = ref<IngestStatus | null>(null)
  const error = ref<string | null>(null)

  async function load(): Promise<void> {
    try {
      status.value = await api.ingestStatus()
      error.value = null
    } catch (cause) {
      error.value = toApiError(cause).message
    }
  }

  return { status, error, load }
})
