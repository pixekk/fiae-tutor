import type { Source } from '@/api/types'

export interface Flashcard {
  id: string
  question: string
  answer: string
  sources: Source[]
}

function cardToMarkdown({ question, answer, sources }: Flashcard): string {
  const parts = [`## ${question.trim().replace(/\s+/g, ' ')}`, answer.trim()]
  if (sources.length) {
    const list = sources.map((source, index) => `${index + 1}. ${source.label}`).join('\n')
    parts.push(`**Quellen**\n\n${list}`)
  }
  return parts.join('\n\n')
}

export function flashcardsToMarkdown(cards: Flashcard[]): string {
  return `${['# Lernkarten', ...cards.map(cardToMarkdown)].join('\n\n')}\n`
}

export function downloadText(fileName: string, text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  link.click()
  URL.revokeObjectURL(url)
}
