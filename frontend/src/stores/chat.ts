import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { api, toApiError } from '@/api/client'
import type { ChatRequest, SearchFilters } from '@/api/types'
import { createId, deleteStoredChat, loadChats, newChat, storeChat, type Chat } from '@/lib/chats'
import { repairDiagrams } from '@/lib/diagrams'
import { readStored, userStorageKey, writeStored } from '@/lib/storage'
import { useHealthStore } from './health'
import { useSessionStore } from './session'

const HISTORY_TURNS = 3
const OUTDATED_STORAGE_KEY = 'chat'

export const useChatStore = defineStore('chat', () => {
  const session = useSessionStore()
  const chats = ref<Chat[]>([newChat()])
  const currentId = ref(chats.value[0]!.id)
  const activeId = ref<string | null>(null)
  const isThorough = ref(true)
  const isStreaming = computed(() => activeId.value !== null)
  const current = computed(() => chats.value.find(({ id }) => id === currentId.value)!)
  const turns = computed(() => current.value.turns)
  const savedChats = computed(() => chats.value.filter((chat) => chat.turns.length))
  let controller = new AbortController()

  function open(id: string): void {
    currentId.value = id
    chats.value = chats.value.filter((chat) => chat.turns.length || chat.id === id)
    if (session.userKey) {
      writeStored(userStorageKey('current-chat', session.userKey), id, sessionStorage)
    }
  }

  function start(): void {
    if (!turns.value.length) return
    const chat = newChat()
    chats.value.unshift(chat)
    open(chat.id)
  }

  function remove(id: string): void {
    const chat = chats.value.find((candidate) => candidate.id === id)!
    if (chat.turns.some((turn) => turn.id === activeId.value)) stop()
    if (session.userKey) deleteStoredChat(session.userKey, id)
    chats.value = chats.value.filter((candidate) => candidate !== chat)
    if (id !== currentId.value) return
    const next = newChat()
    chats.value.unshift(next)
    open(next.id)
  }

  function loadForUser(): void {
    stop()
    localStorage.removeItem(OUTDATED_STORAGE_KEY)
    const stored = session.userKey ? loadChats(session.userKey) : []
    const lastId = session.userKey
      ? readStored(userStorageKey('current-chat', session.userKey), stored[0]?.id, sessionStorage)
      : undefined
    const hasLast = stored.some(({ id }) => id === lastId)
    const empty = newChat()
    chats.value = hasLast ? stored : [empty, ...stored]
    open(hasLast ? lastId! : empty.id)
  }

  watch(() => session.userKey, loadForUser, { immediate: true, flush: 'sync' })

  function history(): ChatRequest['history'] {
    return turns.value
      .filter((turn) => turn.answer && !turn.error)
      .slice(-HISTORY_TURNS)
      .flatMap((turn) => [
        { role: 'user' as const, content: turn.question },
        { role: 'assistant' as const, content: turn.answer },
      ])
  }

  async function ask(
    question: string,
    filters: SearchFilters,
    thorough = isThorough.value,
  ): Promise<void> {
    if (isStreaming.value) return
    const body = { question, history: history(), filters, thorough }
    const { userKey } = session
    const chat = current.value
    const id = createId()
    chat.turns.push({ id, question, answer: '', sources: [], error: null, thorough })
    chat.updatedAt = Date.now()
    const turn = chat.turns.at(-1)!
    activeId.value = id
    controller = new AbortController()
    const { signal } = controller

    try {
      for await (const event of api.chat(body, signal)) {
        if (event.type === 'sources') turn.sources = event.sources
        if (event.type === 'token') turn.answer += event.text
        if (event.type === 'queue') turn.position = event.position
        if (event.type === 'step') turn.step = event.step
        if (event.type === 'done') {
          turn.stats = event.stats
          turn.check = event.check
        }
      }
      turn.answer = await withValidDiagrams(turn.answer, signal)
    } catch (error) {
      if (!signal.aborted) {
        const { message, retryAfter } = toApiError(error)
        turn.error = message
        if (retryAfter) turn.retryAt = Date.now() + retryAfter * 1000
        void useHealthStore().check()
      } else if (!turn.answer) {
        turn.error = 'Du hast die Antwort angehalten.'
      }
    } finally {
      if (activeId.value === id) activeId.value = null
      if (userKey && chats.value.includes(chat)) storeChat(userKey, chat)
    }
  }

  async function withValidDiagrams(answer: string, signal: AbortSignal): Promise<string> {
    try {
      return await repairDiagrams(answer, (code, error) => api.repairDiagram(code, error, signal))
    } catch {
      return answer
    }
  }

  function retry(id: string, filters: SearchFilters): Promise<void> {
    const index = turns.value.findIndex((candidate) => candidate.id === id)
    const [turn] = turns.value.splice(index, 1)
    return ask(turn!.question, filters, turn!.thorough)
  }

  function stop(): void {
    controller.abort()
    activeId.value = null
  }

  return {
    savedChats,
    currentId,
    turns,
    activeId,
    isThorough,
    isStreaming,
    open,
    start,
    remove,
    ask,
    retry,
    stop,
  }
})
