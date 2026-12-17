import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { ApiError, api, toApiError } from '@/api/client'
import type { ExamGrade, ExamTask, SearchFilters } from '@/api/types'
import { readStored, writeStored } from '@/lib/storage'
import { useHealthStore } from './health'
import { useProgressStore } from './progress'

// So viele IDs nimmt die API höchstens an.
const SEEN_LIMIT = 500
const MAX_WEAK_TOPICS = 3

export const useExamStore = defineStore('exam', () => {
  const keyword = ref('')
  const topic = ref<string | null>(null)
  const allowWithoutSolution = ref(readStored('exam-allow-unsolved', false))
  const isPracticingWeaknesses = ref(false)
  const hasTimer = ref(readStored('exam-timer', false))
  const task = ref<ExamTask | null>(null)
  const answer = ref('')
  const grade = ref<ExamGrade | null>(null)
  const status = ref<'idle' | 'drawing' | 'answering' | 'grading' | 'graded'>('idle')
  const error = ref<string | null>(null)
  const isBusy = computed(() => status.value === 'drawing' || status.value === 'grading')
  const progress = useProgressStore()
  const startedAt = ref(0)
  const finishedAt = ref<number | null>(null)
  // Prozent je Aufgabe. Eine zweite Bewertung derselben Aufgabe ersetzt die erste.
  const results = ref<Record<string, number>>(readStored('exam-results', {}))
  let seen: string[] = []
  let isRecorded = false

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

  function requestTask(filters: SearchFilters, topicName: string | null): Promise<ExamTask> {
    return api.nextTask({
      keyword: keyword.value.trim(),
      filters: { ...filters, topic: topicName },
      seen,
      allow_without_solution: allowWithoutSolution.value,
    })
  }

  async function findTask(filters: SearchFilters): Promise<ExamTask> {
    const isOpenChoice = !keyword.value.trim() && !topic.value
    const weakTopics = isPracticingWeaknesses.value && isOpenChoice ? progress.weakest : []
    for (const name of weakTopics.slice(0, MAX_WEAK_TOPICS)) {
      try {
        return await requestTask(filters, name)
      } catch (cause) {
        const hasNoTask = cause instanceof ApiError && ['no_task', 'all_seen'].includes(cause.code)
        if (!hasNoTask) throw cause
      }
    }
    return requestTask(filters, topic.value)
  }

  function practiceWeaknesses(): void {
    isPracticingWeaknesses.value = true
    keyword.value = ''
    topic.value = null
  }

  async function draw(filters: SearchFilters): Promise<void> {
    const previous = status.value
    status.value = 'drawing'
    error.value = null
    try {
      task.value = await findTask(filters)
      isRecorded = false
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
    const { id, topics } = task.value
    status.value = 'grading'
    error.value = null
    grade.value = null
    finishedAt.value ??= Date.now()
    try {
      grade.value = await api.gradeAnswer({ task_id: id, answer: answer.value })
      results.value = { ...results.value, [id]: grade.value.percent }
      if (!isRecorded) progress.record(topics, grade.value.percent)
      isRecorded = true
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
    isPracticingWeaknesses,
    hasTimer,
    task,
    answer,
    grade,
    status,
    error,
    isBusy,
    startedAt,
    finishedAt,
    count,
    average,
    practiceWeaknesses,
    draw,
    submit,
    resetResults,
  }
})
