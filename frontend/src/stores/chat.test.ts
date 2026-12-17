import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '@/api/client'
import type { StreamEvent } from '@/api/types'
import { useChatStore } from './chat'

const filters = { part: null, year: null, beruf: null }
const source = { id: 'a', file: 'heft.pdf', page: 2, beruf: null, label: 'heft.pdf, S. 2' }
const stats = { eval_count: 380, eval_duration: 9_000_000_000, prompt_eval_count: 3100 }

function reply(...events: StreamEvent[]) {
  return vi.spyOn(api, 'chat').mockImplementation(async function* () {
    yield* events
  })
}

beforeEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
  setActivePinia(createPinia())
  vi.spyOn(api, 'health').mockRejectedValue(new ApiError('network', 'offline'))
})

describe('chat', () => {
  it('sammelt Quellen und Text und speichert den Verlauf', async () => {
    reply(
      { type: 'sources', sources: [source] },
      { type: 'token', text: 'Ein ' },
      { type: 'token', text: 'Switch [1]' },
      { type: 'done', stats, check: null },
    )
    const chat = useChatStore()
    await chat.ask('Was ist ein Switch?', filters)
    expect(chat.turns[0]).toMatchObject({
      answer: 'Ein Switch [1]',
      sources: [source],
      error: null,
      stats,
    })
    expect(chat.isStreaming).toBe(false)

    setActivePinia(createPinia())
    expect(useChatStore().turns[0]?.answer).toBe('Ein Switch [1]')
  })

  it('schickt bei Folgefragen nur gelungene Antworten als Verlauf mit', async () => {
    const chat = useChatStore()
    reply({ type: 'token', text: 'Antwort' })
    await chat.ask('Erste', filters)
    vi.spyOn(api, 'chat').mockImplementation(() => {
      throw new ApiError('model_offline', 'Modell gerade offline.')
    })
    await chat.ask('Zweite', filters)
    expect(chat.turns[1]?.error).toBe('Modell gerade offline.')

    const spy = reply({ type: 'token', text: 'Antwort' })
    await chat.ask('Dritte', filters)
    expect(spy.mock.lastCall?.[0].history).toEqual([
      { role: 'user', content: 'Erste' },
      { role: 'assistant', content: 'Antwort' },
    ])
  })

  it('merkt sich im Modus „Gründlich“ Schritt und Prüfergebnis und wiederholt ihn gründlich', async () => {
    const spy = reply(
      { type: 'step', step: 'subquestions' },
      { type: 'step', step: 'sources' },
      { type: 'step', step: 'check' },
      { type: 'token', text: 'Geprüfte Antwort' },
      { type: 'done', stats, check: { supported: 3, total: 4 } },
    )
    const chat = useChatStore()
    await chat.ask('Frage', filters)
    expect(spy.mock.lastCall?.[0].thorough).toBe(false)

    chat.isThorough = true
    await chat.ask('Frage', filters)
    expect(spy.mock.lastCall?.[0].thorough).toBe(true)
    expect(chat.turns[1]).toMatchObject({ step: 'check', check: { supported: 3, total: 4 } })

    chat.isThorough = false
    await chat.retry(chat.turns[1]!.id, filters)
    expect(spy.mock.lastCall?.[0].thorough).toBe(true)
  })

  it('ersetzt beim Wiederholen den fehlgeschlagenen Versuch', async () => {
    const chat = useChatStore()
    vi.spyOn(api, 'chat').mockImplementation(() => {
      throw new ApiError('model_offline', 'offline')
    })
    await chat.ask('Frage', filters)
    reply({ type: 'token', text: 'Jetzt klappt es' })
    await chat.retry(chat.turns[0]!.id, filters)
    expect(chat.turns).toHaveLength(1)
    expect(chat.turns[0]).toMatchObject({ answer: 'Jetzt klappt es', error: null })
  })
})
