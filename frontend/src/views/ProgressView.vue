<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import HealthNotice from '@/components/HealthNotice.vue'
import { countAttempts, hasEnoughData, successRate } from '@/lib/progress'
import { topicLabel } from '@/lib/topics'
import { useExamStore } from '@/stores/exam'
import { useHealthStore } from '@/stores/health'
import { useProgressStore } from '@/stores/progress'
import { useSessionStore } from '@/stores/session'

const exam = useExamStore()
const health = useHealthStore()
const progress = useProgressStore()
const session = useSessionStore()
const router = useRouter()

const topics = computed(() =>
  progress.weakest.map((name) => {
    const topic = progress.progress[name]!
    const attempts = countAttempts(topic)
    return {
      name,
      attempts,
      hasEnoughData: hasEnoughData(topic),
      correct: Math.round(successRate(topic) * 100),
      partial: Math.round((topic.partial / attempts) * 100),
      lastPracticed: new Date(topic.lastPracticed).toLocaleDateString('de-DE'),
    }
  }),
)

async function practice(): Promise<void> {
  exam.practiceWeaknesses()
  await router.push('/pruefungsmodus')
  void exam.draw(session.filters)
}
</script>

<template>
  <main class="page is-margin-closed">
    <div class="with-margin flex-1 pt-8 pb-12 lg:pt-12">
      <section class="min-w-0">
        <HealthNotice />
        <div class="mb-2 flex flex-wrap items-center justify-between gap-3">
          <h1 class="text-3xl leading-tight font-bold">Lernstand</h1>
          <button
            type="button"
            class="btn btn-primary"
            :disabled="exam.isBusy || !health.isOnline"
            @click="practice"
          >
            Schwächen üben
          </button>
        </div>
        <p v-if="!topics.length" class="max-w-[60ch]">
          Noch kein Lernstand. Er entsteht, sobald du im Prüfungsmodus Antworten bewerten lässt. Bis
          dahin bekommst du zufällige Aufgaben.
        </p>
        <template v-else>
          <p class="text-muted mb-6 max-w-[60ch]">
            Schwächste Themen zuerst. Der Balken zeigt richtige (grün) und teilweise richtige (gelb)
            Antworten.
          </p>
          <ul class="grid gap-5">
            <li v-for="topic in topics" :key="topic.name">
              <div class="mb-1.5 flex flex-wrap items-baseline justify-between gap-x-4">
                <h2 class="font-semibold">{{ topicLabel(topic.name) }}</h2>
                <p class="text-muted text-sm tabular-nums">
                  <template v-if="topic.hasEnoughData">{{ topic.correct }} % richtig</template>
                  <template v-else>zu wenig Daten</template>
                  · {{ topic.attempts === 1 ? '1 Versuch' : `${topic.attempts} Versuche` }} ·
                  zuletzt
                  {{ topic.lastPracticed }}
                </p>
              </div>
              <div
                class="bg-sunken flex h-2.5 overflow-hidden rounded-full"
                :class="{ 'opacity-50': !topic.hasEnoughData }"
                role="img"
                :aria-label="`${topic.correct} % richtig, ${topic.partial} % teilweise richtig`"
              >
                <div class="bg-green" :style="{ width: `${topic.correct}%` }"></div>
                <div class="bg-yellow" :style="{ width: `${topic.partial}%` }"></div>
              </div>
            </li>
          </ul>
        </template>
      </section>
    </div>
  </main>
</template>
