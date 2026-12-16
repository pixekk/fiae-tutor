import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api, toApiError } from '@/api/client'
import type { ChatRequest, ChatStats, SearchFilters, Source } from '@/api/types'
import { readStored, writeStored } from '@/lib/storage'
import { useHealthStore } from './health'

const STORAGE_KEY = 'chat'
const HISTORY_TURNS = 3
const STORED_TURNS = 50

export interface Turn {
  id: string
  question: string
  answer: string
  sources: Source[]
  error: string | null
  stats?: ChatStats | null
}

export const useChatStore = defineStore('chat', () => {
  const turns = ref<Turn[]>(readStored<Turn[]>(STORAGE_KEY, []))
  const activeId = ref<string | null>(null)
  const isStreaming = computed(() => activeId.value !== null)
  let controller = new AbortController()

  function history(): ChatRequest['history'] {
    return turns.value
      .filter((turn) => turn.answer && !turn.error)
      .slice(-HISTORY_TURNS)
      .flatMap((turn) => [
        { role: 'user' as const, content: turn.question },
        { role: 'assistant' as const, content: turn.answer },
      ])
  }

  function save(): void {
    writeStored(STORAGE_KEY, turns.value.slice(-STORED_TURNS))
  }

  async function ask(question: string, filters: SearchFilters): Promise<void> {
    if (isStreaming.value) return
    const body = { question, history: history(), filters }
    const id = `${Date.now()}-${turns.value.length}`
    turns.value.push({ id, question, answer: '', sources: [], error: null })
    const turn = turns.value.at(-1)!
    activeId.value = id
    controller = new AbortController()
    const { signal } = controller

    try {
      for await (const event of api.chat(body, signal)) {
        if (event.type === 'sources') turn.sources = event.sources
        if (event.type === 'token') turn.answer += event.text
        if (event.type === 'done') turn.stats = event.stats
      }
    } catch (error) {
      if (!signal.aborted) {
        turn.error = toApiError(error).message
        void useHealthStore().check()
      } else if (!turn.answer) {
        turn.error = 'Abgebrochen.'
      }
    } finally {
      activeId.value = null
      save()
    }
  }

  function retry(id: string, filters: SearchFilters): Promise<void> {
    const turn = turns.value.find((candidate) => candidate.id === id)!
    turns.value = turns.value.filter((candidate) => candidate.id !== id)
    return ask(turn.question, filters)
  }

  function stop(): void {
    controller.abort()
  }

  function clear(): void {
    stop()
    turns.value = []
    save()
  }

  return { turns, activeId, isStreaming, ask, retry, stop, clear }
})
