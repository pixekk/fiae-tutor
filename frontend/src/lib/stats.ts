import type { ChatStats } from '@/api/types'

const NANOSECONDS_PER_SECOND = 1e9

export function formatStats(stats: ChatStats): string {
  const tokensPerSecond = (stats.eval_count / stats.eval_duration) * NANOSECONDS_PER_SECOND
  const context =
    stats.prompt_eval_count < 1000
      ? stats.prompt_eval_count
      : `${(stats.prompt_eval_count / 1000).toFixed(1)}k`
  return `${Math.round(tokensPerSecond)} Tokens/s · ${stats.eval_count} Tokens · Kontext ${context}`
}
