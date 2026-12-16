import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { api, ApiError } from '@/api/client'
import type { ExamGrade, ExamTask } from '@/api/types'
import { useExamStore } from './exam'

const filters = { part: null, year: null, beruf: null }
const source = { id: 'a', file: 'igel.txt', page: null, beruf: null, label: 'igel.txt' }

function task(id: string): ExamTask {
  return { id, text: 'Erfundene Aufgabe', source, has_solution: true }
}

function grade(percent: number): ExamGrade {
  return { percent, correct: [], missing: [], hint: 'Weiter so.', solution: null }
}

beforeEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
  setActivePinia(createPinia())
  vi.spyOn(api, 'health').mockRejectedValue(new ApiError('network', 'offline'))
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
    vi.spyOn(api, 'gradeAnswer').mockRejectedValue(new ApiError('model_offline', 'offline'))
    await exam.draw(filters)
    exam.answer = 'Meine Antwort'
    await exam.submit()
    expect(exam).toMatchObject({ status: 'answering', answer: 'Meine Antwort', error: 'offline' })
    expect(exam.count).toBe(0)
  })
})
