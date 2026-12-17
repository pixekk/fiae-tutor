import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flashcardsToMarkdown } from '@/lib/flashcards'
import { createSource } from '@/test/fixtures'
import { useFlashcardStore } from './flashcards'
import { useSessionStore } from './session'

const card = { id: '1', question: 'Was ist\nein Igel?', answer: 'Ein Tier [1].', sources: [] }

beforeEach(() => {
  localStorage.clear()
  sessionStorage.setItem('session', JSON.stringify({ email: 'anna@example.com', is_admin: false }))
  setActivePinia(createPinia())
})

describe('flashcards', () => {
  it('speichert Karten pro Nutzer im Browser, ohne den Server zu fragen', () => {
    const request = vi.spyOn(globalThis, 'fetch')
    useFlashcardStore().add(card)
    setActivePinia(createPinia())
    const store = useFlashcardStore()
    expect(store.cards).toEqual([card])

    useSessionStore().session = { email: 'ben@example.com', is_admin: false }
    expect(store.cards).toEqual([])
    useSessionStore().session = { email: 'anna@example.com', is_admin: false }
    store.remove('1')
    expect(store.has('1')).toBe(false)
    expect(localStorage.getItem('flashcards:anna@example.com')).toBe('[]')
    expect(request).not.toHaveBeenCalled()
  })

  it('exportiert Markdown mit Quellen', () => {
    const source = createSource({ label: 'igel.pdf, S. 2' })
    expect(
      flashcardsToMarkdown([
        { ...card, sources: [source] },
        { ...card, id: '2' },
      ]),
    ).toBe(
      '# Lernkarten\n\n## Was ist ein Igel?\n\nEin Tier [1].\n\n**Quellen**\n\n1. igel.pdf, S. 2\n\n' +
        '## Was ist ein Igel?\n\nEin Tier [1].\n',
    )
  })
})
