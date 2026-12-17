import { defineStore } from 'pinia'
import { computed } from 'vue'
import { addRating, rate, weakestFirst, type Progress } from '@/lib/progress'
import { useUserStored } from '@/lib/userStored'

export const useProgressStore = defineStore('progress', () => {
  const { value: progress, update } = useUserStored<Progress>('progress', () => ({}))
  const weakest = computed(() => weakestFirst(progress.value))

  function record(topics: string[], percent: number): void {
    update((current) => addRating(current, topics, rate(percent), Date.now()))
  }

  return { progress, weakest, record }
})
