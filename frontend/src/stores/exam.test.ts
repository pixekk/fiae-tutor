import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { api, ApiError } from '@/api/client'
import type { ExamGrade, ExamTask } from '@/api/types'
import { createSource } from '@/test/fixtures'
import { useProgressStore } from './progress'
import { useExamStore } from './exam'

const filters = { part: null, year: null, beruf: null }
const source = createSource()

function task(id: string, topics: string[] = []): ExamTask {
  return { id, text: 'Erfundene Aufgabe', source, has_solution: true, topics }
}

function grade(percent: number): ExamGrade {
  return { percent, correct: [], missing: [], hint: 'Weiter so.', solution: null }
}

beforeEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
  sessionStorage.setItem('session', JSON.stringify({ email: 'anna@example.com', is_admin: false }))
  setActivePinia(createPinia())
  vi.spyOn(api, 'health').mockRejectedValue(new ApiError('network', 'offline'))
})

describe('Schwächen üben', () => {
  const topicsOf = (next: { mock: { calls: Parameters<typeof api.nextTask>[] } }) =>
    next.mock.calls.map(([body]) => body.filters?.topic)

  it('zieht ohne Lernstand eine normale Zufallsaufgabe', async () => {
    const next = vi.spyOn(api, 'nextTask').mockResolvedValue(task('1'))
    const exam = useExamStore()
    exam.practiceWeaknesses()
    await exam.draw(filters)
    expect(topicsOf(next)).toEqual([null])
    expect(exam.task?.id).toBe('1')
  })

  it('beginnt beim schwächsten Thema und weicht aus, wenn es dort nichts mehr gibt', async () => {
    useProgressStore().record(['sql'], 90)
    useProgressStore().record(['oop'], 10)
    const next = vi
      .spyOn(api, 'nextTask')
      .mockRejectedValueOnce(new ApiError('all_seen', 'Alle dran'))
      .mockRejectedValueOnce(new ApiError('no_task', 'Keine'))
      .mockResolvedValue(task('1'))
    const exam = useExamStore()
    exam.practiceWeaknesses()
    await exam.draw(filters)
    expect(topicsOf(next)).toEqual(['oop', 'sql', null])
    expect(exam.error).toBeNull()
  })

  it('bricht bei echten Fehlern ab und achtet ein gewähltes Thema', async () => {
    useProgressStore().record(['oop'], 10)
    const next = vi.spyOn(api, 'nextTask').mockRejectedValue(new ApiError('network', 'offline'))
    const exam = useExamStore()
    exam.practiceWeaknesses()
    await exam.draw(filters)
    exam.topic = 'uml'
    await exam.draw(filters)
    expect(topicsOf(next)).toEqual(['oop', 'uml'])
  })

  it('zählt jede gezogene Aufgabe einmal je Thema', async () => {
    vi.spyOn(api, 'nextTask').mockResolvedValue(task('1', ['sql', 'datenbank']))
    vi.spyOn(api, 'gradeAnswer').mockResolvedValue(grade(50))
    const exam = useExamStore()
    await exam.draw(filters)
    await exam.submit()
    await exam.submit()
    const { progress } = useProgressStore()
    expect(Object.keys(progress)).toEqual(['sql', 'datenbank'])
    expect(progress.sql).toMatchObject({ correct: 0, partial: 1, wrong: 0 })
  })
})

describe('exam', () => {
  it('merkt sich gestellte Aufgaben und beginnt von vorn, wenn alle dran waren', async () => {
    const next = vi.spyOn(api, 'nextTask').mockResolvedValueOnce(task('1'))
    const exam = useExamStore()
    await exam.draw(filters)
    next.mockRejectedValueOnce(new ApiError('all_seen', 'Alle dran'))
    await exam.draw(filters)
    expect(next.mock.lastCall?.[0].seen).toEqual(['1'])
    expect(exam.error).toBe('Alle dran')
    expect(exam.task?.id).toBe('1')

    next.mockResolvedValueOnce(task('1'))
    await exam.draw(filters)
    expect(next.mock.lastCall?.[0].seen).toEqual([])
  })

  it('führt die Statistik nur im Browser und zählt jede Aufgabe einmal', async () => {
    const exam = useExamStore()
    const next = vi.spyOn(api, 'nextTask')
    const rate = vi.spyOn(api, 'gradeAnswer')
    for (const [id, percent] of [
      ['1', 20],
      ['1', 40],
      ['2', 81],
    ] as const) {
      next.mockResolvedValueOnce(task(id))
      rate.mockResolvedValueOnce(grade(percent))
      await exam.draw(filters)
      await exam.submit()
    }
    expect([exam.count, exam.average]).toEqual([2, 61])

    await nextTick()
    setActivePinia(createPinia())
    expect(useExamStore().count).toBe(2)
  })

  it('behält die Antwort, wenn das Modell offline ist', async () => {
    const exam = useExamStore()
    vi.spyOn(api, 'nextTask').mockResolvedValue(task('1'))
    vi.spyOn(api, 'gradeAnswer').mockRejectedValue(new ApiError('ollama_offline', 'offline'))
    await exam.draw(filters)
    exam.answer = 'Meine Antwort'
    await exam.submit()
    expect(exam).toMatchObject({ status: 'answering', answer: 'Meine Antwort', error: 'offline' })
    expect(exam.count).toBe(0)
  })
})
