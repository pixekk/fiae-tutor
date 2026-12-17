import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Turn } from '@/lib/chats'
import { useFlashcardStore } from '@/stores/flashcards'
import { createSource } from '@/test/fixtures'
import ChatTurn from './ChatTurn.vue'

const turn: Turn = { id: 'a', question: 'Frage', answer: '', sources: [], error: null }

function show(changes: Partial<Turn>, isActive = true) {
  return mount(ChatTurn, { props: { turn: { ...turn, ...changes }, isActive, isSelected: true } })
}

beforeEach(() => {
  localStorage.clear()
  sessionStorage.setItem('session', JSON.stringify({ email: 'anna@example.com', is_admin: false }))
  setActivePinia(createPinia())
})

describe('ChatTurn', () => {
  it('sperrt den neuen Versuch, bis die Wartezeit vorbei ist', async () => {
    vi.useFakeTimers()
    const view = show({ error: 'Zu viele Anfragen.', retryAt: Date.now() + 2000 }, false)
    const button = view.get('[role=alert] button')
    expect(button.text()).toBe('Nochmal versuchen (in 2 s)')
    expect(button.attributes('disabled')).toBeDefined()
    await vi.advanceTimersByTimeAsync(2000)
    expect(button.text()).toBe('Nochmal versuchen')
    await button.trigger('click')
    expect(view.emitted('retry')).toHaveLength(1)
    vi.useRealTimers()
  })

  it('kopiert genau den Codeblock hinter dem Knopf', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    const view = show({ answer: '```\neins\n```\n\n```\nzwei\n```' }, false)
    await view.findAll('[data-copy]')[1]!.trigger('click')
    expect(writeText).toHaveBeenCalledExactlyOnceWith('zwei\n')
    expect(view.findAll('[data-copy]')[1]!.text()).toBe('Kopiert')
    vi.unstubAllGlobals()
  })

  it('speichert eine fertige Antwort als Lernkarte', async () => {
    const button = (view: ReturnType<typeof show>) =>
      view.findAll('button').find((candidate) => candidate.text().includes('Lernkarte'))
    expect(button(show({ answer: 'Halb' }, true))).toBeUndefined()

    const sources = [createSource()]
    const view = show({ answer: 'Antwort', sources }, false)
    await button(view)!.trigger('click')
    expect(useFlashcardStore().cards).toEqual([
      { id: 'a', question: 'Frage', answer: 'Antwort', sources },
    ])
    expect(button(view)!.text()).toBe('Als Lernkarte gespeichert')
  })

  it('zeigt im Modus „Gründlich“ den aktuellen Schritt', () => {
    const view = show({ step: 'sources' })
    expect(view.text()).toContain('Teilfragen')
    expect(view.text()).toContain('Antwort prüfen')
    expect(view.get('[aria-current="step"]').text()).toBe('2. Quellen sammeln')
  })

  it('zeigt die Position, solange die Frage wartet', () => {
    expect(show({ position: 2 }).text()).toContain('Du bist Nummer 2 in der Warteschlange')
    expect(show({ position: 0 }).text()).toContain('Sucht in den Unterlagen')
    expect(show({ position: 2, error: 'Abgebrochen.' }, false).text()).not.toContain('Nummer')
  })

  it('nennt nach der Prüfung die belegten Aussagen', () => {
    const view = show(
      { answer: 'Antwort', check: { supported: 3, total: 4, is_uncertain: false } },
      false,
    )
    expect(view.text()).toContain('Wörtlich in den Quellen gefunden: 3 von 4')
    const uncertain = { supported: 5, total: 5, is_uncertain: true }
    const text = show({ answer: 'Antwort', check: uncertain }, false).text()
    expect(text).toContain('Zuordnung unsicher')
    expect(text).not.toContain('5 von 5')
    expect(show({ answer: 'Antwort', check: null }, false).text()).not.toContain('gefunden')
  })
})
