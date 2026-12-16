import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/api/client'
import type { FilterOptions, SearchFilters, Session } from '@/api/types'
import { readStored, writeStored } from '@/lib/storage'

const STORAGE_KEY = 'session'
const RETRY_DELAY = 5000
const REQUEST_TIMEOUT = 10_000

export const useSessionStore = defineStore('session', () => {
  const session = ref<Session>(
    readStored(STORAGE_KEY, { email: null, is_admin: false }, sessionStorage),
  )
  const options = ref<FilterOptions>({ parts: [], years: [], berufe: [], topics: [] })
  const filters = ref<SearchFilters>({ part: null, year: null, beruf: null })
  let pending: Promise<void> | null = null

  async function load(): Promise<void> {
    session.value = await api.session(AbortSignal.timeout(REQUEST_TIMEOUT))
    writeStored(STORAGE_KEY, session.value, sessionStorage)
  }

  function ensureLoaded(): Promise<void> {
    pending ??= load().catch(() => {
      pending = null
      window.setTimeout(ensureLoaded, RETRY_DELAY)
    })
    return pending
  }

  function forget(): void {
    sessionStorage.removeItem(STORAGE_KEY)
  }

  async function loadOptions(): Promise<void> {
    try {
      options.value = await api.filters()
    } catch {
      window.setTimeout(loadOptions, RETRY_DELAY)
    }
  }

  return { session, options, filters, ensureLoaded, forget, loadOptions }
})
