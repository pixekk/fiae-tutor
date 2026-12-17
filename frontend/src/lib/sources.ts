import type { Source } from '@/api/types'

export function examLabel(source: Source): string {
  const date = [source.season, source.year].filter(Boolean).join(' ')
  return [source.beruf?.toUpperCase(), source.part, date, source.kind === 'loesung' && 'Lösung']
    .filter(Boolean)
    .join(' · ')
}

export function placeLabel(source: Source): string {
  return [source.task && `Aufgabe ${source.task}`, source.page && `Seite ${source.page}`]
    .filter(Boolean)
    .join(' · ')
}

export function originalUrl(source: Source): string {
  const path = source.file.split('/').map(encodeURIComponent).join('/')
  const isPdf = source.file.toLowerCase().endsWith('.pdf')
  return `/api/documents/${path}${isPdf && source.page ? `#page=${source.page}` : ''}`
}
