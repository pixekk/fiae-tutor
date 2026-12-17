import type { Source } from '@/api/types'

export function createSource(changes: Partial<Source> = {}): Source {
  return {
    id: 'a',
    file: 'fiae/ap2/2031-sommer/aufgaben igel.pdf',
    page: 2,
    beruf: 'fiae',
    label: 'fiae/ap2/2031-sommer/aufgaben igel.pdf, S. 2 (FIAE)',
    kind: 'pruefung',
    part: 'AP2',
    year: 2031,
    season: 'Sommer',
    task: 3,
    has_original: true,
    ...changes,
  }
}
