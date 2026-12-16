import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { ApiError, api, toApiError } from '@/api/client'
import type { ExamGrade, ExamTask, SearchFilters } from '@/api/types'
import { readStored, writeStored } from '@/lib/storage'
import { useHealthStore } from './health'

// So viele IDs nimmt die API höchstens an.
const SEEN_LIMIT = 500

export const useExamStore = defineStore('exam', () => {
  const keyword = ref('')
  const topic = ref<string | null>(null)
  const allowWithoutSolution = ref(readStored('exam-allow-unsolved', false))
  const hasTimer = ref(readStored('exam-timer', false))
  const task = ref<ExamTask | null>(null)
  const answer = ref('')
  const grade = ref<ExamGrade | null>(null)
  const status = ref<'idle' | 'drawing' | 'answering' | 'grading' | 'graded'>('idle')
  const error = ref<string | null>(null)
  const startedAt = ref(0)
  const finishedAt = ref<number | null>(null)
  // Prozent je Aufgabe. Eine zweite Bewertung derselben Aufgabe ersetzt die erste.
  const results = ref<Record<string, number>>(readStored('exam-results', {}))
  let seen: string[] = []

  const count = computed(() => Object.keys(results.value).length)
  const average = computed(() => {
    const percents = Object.values(results.value)
    return Math.round(percents.reduce((sum, value) => sum + value, 0) / percents.length)
  })

  watch(allowWithoutSolution, (value) => writeStored('exam-allow-unsolved', value))
  watch(hasTimer, (value) => writeStored('exam-timer', value))
  watch(results, (value) => writeStored('exam-results', value))

  function fail(cause: unknown): void {
    error.value = toApiError(cause).message
    void useHealthStore().check()
  }

  async function draw(filters: SearchFilters): Promise<void> {
    const previous = status.value
    status.value = 'drawing'
    error.value = null
    try {
      task.value = await api.nextTask({
        keyword: keyword.value.trim(),
        filters: { ...filters, topic: topic.value },
        seen,
        allow_without_solution: allowWithoutSolution.value,
      })
      seen = [...seen, task.value.id].slice(-SEEN_LIMIT)
      answer.value = ''
      grade.value = null
      startedAt.value = Date.now()
      finishedAt.value = null
      status.value = 'answering'
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === 'all_seen') seen = []
      fail(cause)
      status.value = previous
    }
  }

  async function submit(): Promise<void> {
    if (!task.value) return
    const { id } = task.value
    status.value = 'grading'
    error.value = null
    grade.value = null
    finishedAt.value ??= Date.now()
    try {
      grade.value = await api.gradeAnswer({ task_id: id, answer: answer.value })
      results.value = { ...results.value, [id]: grade.value.percent }
      status.value = 'graded'
    } catch (cause) {
      fail(cause)
      finishedAt.value = null
      status.value = 'answering'
    }
  }

  function resetResults(): void {
    results.value = {}
  }

  return {
    keyword,
    topic,
    allowWithoutSolution,
    hasTimer,
    task,
    answer,
    grade,
    status,
    error,
    startedAt,
    finishedAt,
    count,
    average,
    draw,
    submit,
    resetResults,
  }
})
