export type Rating = 'correct' | 'partial' | 'wrong'

export interface TopicProgress {
  correct: number
  partial: number
  wrong: number
  lastPracticed: number
}

export type Progress = Record<string, TopicProgress>

const CORRECT_PERCENT = 80
const PARTIAL_PERCENT = 40
const MIN_ATTEMPTS = 3

export function rate(percent: number): Rating {
  if (percent >= CORRECT_PERCENT) return 'correct'
  return percent >= PARTIAL_PERCENT ? 'partial' : 'wrong'
}

export function countAttempts({ correct, partial, wrong }: TopicProgress): number {
  return correct + partial + wrong
}

export function successRate(topic: TopicProgress): number {
  return topic.correct / countAttempts(topic)
}

export function hasEnoughData(topic: TopicProgress): boolean {
  return countAttempts(topic) >= MIN_ATTEMPTS
}

export function addRating(
  progress: Progress,
  topics: string[],
  rating: Rating,
  now: number,
): Progress {
  const updated = { ...progress }
  for (const name of topics) {
    const topic = updated[name] ?? { correct: 0, partial: 0, wrong: 0, lastPracticed: now }
    updated[name] = { ...topic, [rating]: topic[rating] + 1, lastPracticed: now }
  }
  return updated
}

export function weakestFirst(progress: Progress): string[] {
  return Object.entries(progress)
    .sort(([, a], [, b]) => successRate(a) - successRate(b) || a.lastPracticed - b.lastPracticed)
    .map(([name]) => name)
}
