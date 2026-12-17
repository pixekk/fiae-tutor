import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '@/api/client'
import type { StreamEvent } from '@/api/types'
import { createSource } from '@/test/fixtures'
import { useChatStore } from './chat'
import { useSessionStore } from './session'

const filters = { part: null, year: null, beruf: null }
const source = createSource()
const stats = { eval_count: 380, eval_duration: 9_000_000_000, prompt_eval_count: 3100 }

function reply(...events: StreamEvent[]) {
  return vi.spyOn(api, 'chat').mockImplementation(async function* () {
    yield* events
  })
}

function signIn(email: string): void {
  sessionStorage.setItem('session', JSON.stringify({ email, is_admin: false }))
  setActivePinia(createPinia())
}

async function askAbout(...questions: string[]): Promise<void> {
  for (const question of questions) await useChatStore().ask(question, filters)
}

beforeEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
  sessionStorage.clear()
  signIn('anna@example.com')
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
      throw new ApiError('ollama_offline', 'Modell gerade offline.')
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
      { type: 'done', stats, check: { supported: 3, total: 4, is_uncertain: false } },
    )
    const chat = useChatStore()
    await chat.ask('Frage', filters)
    expect(spy.mock.lastCall?.[0].thorough).toBe(true)
    expect(chat.turns[0]).toMatchObject({ step: 'check', check: { supported: 3, total: 4 } })

    chat.isThorough = false
    await chat.retry(chat.turns[0]!.id, filters)
    expect(spy.mock.lastCall?.[0].thorough).toBe(true)

    await chat.ask('Frage', filters)
    expect(spy.mock.lastCall?.[0].thorough).toBe(false)
  })

  it('ersetzt beim Wiederholen den fehlgeschlagenen Versuch', async () => {
    const chat = useChatStore()
    vi.spyOn(api, 'chat').mockImplementation(() => {
      throw new ApiError('ollama_offline', 'offline')
    })
    await chat.ask('Frage', filters)
    reply({ type: 'token', text: 'Jetzt klappt es' })
    await chat.retry(chat.turns[0]!.id, filters)
    expect(chat.turns).toHaveLength(1)
    expect(chat.turns[0]).toMatchObject({ answer: 'Jetzt klappt es', error: null })
  })

  it('merkt sich, ab wann ein neuer Versuch möglich ist', async () => {
    vi.spyOn(Date, 'now').mockReturnValue(1000)
    vi.spyOn(api, 'chat').mockImplementation(() => {
      throw new ApiError('queue_full', 'Gerade warten zu viele Anfragen.', 60)
    })
    await askAbout('Frage')
    expect(useChatStore().turns[0]).toMatchObject({
      error: 'Gerade warten zu viele Anfragen.',
      retryAt: 61_000,
    })
  })

  it('speichert nur Text und Quellenverweise', async () => {
    reply(
      { type: 'sources', sources: [source] },
      { type: 'token', text: 'Antwort' },
      { type: 'done', stats, check: { supported: 1, total: 1, is_uncertain: false } },
    )
    await askAbout('Frage')
    const [stored] = JSON.parse(localStorage.getItem('chats:anna@example.com')!)
    expect(Object.keys(stored.turns[0]).sort()).toEqual([
      'answer',
      'error',
      'id',
      'question',
      'sources',
    ])
  })

  it('legt Chats an, wechselt und löscht sie', async () => {
    reply({ type: 'token', text: 'Antwort' })
    const chat = useChatStore()
    await askAbout('Erster Chat')
    const first = chat.currentId
    chat.start()
    expect(chat.turns).toEqual([])
    await askAbout('Zweiter Chat')
    const second = chat.currentId
    expect(chat.savedChats).toHaveLength(2)

    chat.open(first)
    expect(chat.turns[0]?.question).toBe('Erster Chat')
    setActivePinia(createPinia())
    expect(useChatStore().currentId).toBe(first)

    useChatStore().remove(first)
    expect(useChatStore().turns).toEqual([])
    expect(useChatStore().savedChats.map(({ id }) => id)).toEqual([second])
    setActivePinia(createPinia())
    expect(useChatStore().savedChats.map(({ id }) => id)).toEqual([second])
  })

  it('behält höchstens 50 Nachrichten je Chat und 20 Chats', async () => {
    vi.useFakeTimers()
    reply({ type: 'token', text: 'Antwort' })
    for (let number = 1; number <= 22; number++) {
      vi.advanceTimersByTime(1000)
      useChatStore().start()
      await askAbout(`Chat ${number}`)
    }
    for (let number = 1; number <= 30; number++) await askAbout(`Frage ${number}`)
    vi.useRealTimers()

    setActivePinia(createPinia())
    const chat = useChatStore()
    expect(chat.savedChats).toHaveLength(20)
    expect(chat.savedChats.at(-1)?.turns[0]?.question).toBe('Chat 3')
    expect(chat.turns).toHaveLength(25)
    expect(chat.turns.at(-1)?.question).toBe('Frage 30')
  })

  it('trennt die Chats verschiedener Nutzer', async () => {
    reply({ type: 'token', text: 'Antwort' })
    localStorage.setItem('chat', '[]')
    await askAbout('Frage von Anna')
    expect(localStorage.getItem('chat')).toBeNull()

    useSessionStore().session = { email: 'ben@example.com', is_admin: false }
    expect(useChatStore().savedChats).toEqual([])
    await askAbout('Frage von Ben')

    signIn('anna@example.com')
    expect(useChatStore().turns.map(({ question }) => question)).toEqual(['Frage von Anna'])
  })

  it('überschreibt keine Chats aus einem zweiten Tab', async () => {
    reply({ type: 'token', text: 'Antwort' })
    const otherTab = useChatStore()
    setActivePinia(createPinia())
    await askAbout('Dieser Tab')
    await otherTab.ask('Anderer Tab', filters)
    expect(JSON.parse(localStorage.getItem('chats:anna@example.com')!)).toHaveLength(2)
  })

  it('lässt ein kaputtes Diagramm vor dem Anzeigen korrigieren und behält es bei Fehlern', async () => {
    const broken = '```mermaid\nflowchart TD\n  A[[[ --> ???\n```'
    reply({ type: 'token', text: broken })
    const chat = useChatStore()
    const repair = vi.spyOn(api, 'repairDiagram').mockImplementation(async () => {
      expect(chat.isStreaming).toBe(true)
      return 'flowchart TD\n  A["Igel"]'
    })
    await chat.ask('Zeichne einen Igel', filters)
    expect(chat.turns[0]!.answer).toBe('```mermaid\nflowchart TD\n  A["Igel"]\n```')

    repair.mockRejectedValue(new ApiError('rate_limited', 'Zu viele Anfragen.', 20))
    await chat.ask('Zeichne noch einen', filters)
    expect(chat.turns[1]).toMatchObject({ answer: broken, error: null })
    expect(chat.isStreaming).toBe(false)
  }, 20_000)
})
