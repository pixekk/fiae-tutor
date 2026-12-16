import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, toApiError } from '@/api/client'
import type { QuizTask, SearchFilters, SolutionEvent } from '@/api/types'
import { useHealthStore } from './health'

export const useQuizStore = defineStore('quiz', () => {
  const topic = ref('')
  const task = ref<QuizTask | null>(null)
  const answer = ref('')
  const grade = ref('')
  const solution = ref<SolutionEvent | null>(null)
  const status = ref<'idle' | 'drawing' | 'answering' | 'grading' | 'graded'>('idle')
  const error = ref<string | null>(null)
  const seen = ref<string[]>([])

  function fail(cause: unknown): void {
    error.value = toApiError(cause).message
    void useHealthStore().check()
  }

  async function draw(filters: SearchFilters): Promise<void> {
    const previous = status.value
    status.value = 'drawing'
    error.value = null
    try {
      task.value = await api.drawTask({ topic: topic.value, seen: seen.value, filters })
      seen.value.push(task.value.id)
      answer.value = ''
      grade.value = ''
      solution.value = null
      status.value = 'answering'
    } catch (cause) {
      fail(cause)
      status.value = previous
    }
  }

  async function submit(): Promise<void> {
    if (!task.value) return
    status.value = 'grading'
    error.value = null
    grade.value = ''
    solution.value = null
    try {
      const { signal } = new AbortController()
      for await (const event of api.gradeAnswer(task.value.id, answer.value, signal)) {
        if (event.type === 'solution') solution.value = event
        if (event.type === 'token') grade.value += event.text
      }
      status.value = 'graded'
    } catch (cause) {
      fail(cause)
      grade.value = ''
      solution.value = null
      status.value = 'answering'
    }
  }

  return { topic, task, answer, grade, solution, status, error, seen, draw, submit }
})
