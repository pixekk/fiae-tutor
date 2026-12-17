import { defineStore } from 'pinia'
import type { Flashcard } from '@/lib/flashcards'
import { useUserStored } from '@/lib/userStored'

export const useFlashcardStore = defineStore('flashcards', () => {
  const { value: cards, update } = useUserStored<Flashcard[]>('flashcards', () => [])

  function has(id: string): boolean {
    return cards.value.some((card) => card.id === id)
  }

  function add({ id, question, answer, sources }: Flashcard): void {
    update((current) => [
      ...current.filter((card) => card.id !== id),
      { id, question, answer, sources },
    ])
  }

  function remove(id: string): void {
    update((current) => current.filter((card) => card.id !== id))
  }

  return { cards, has, add, remove }
})
