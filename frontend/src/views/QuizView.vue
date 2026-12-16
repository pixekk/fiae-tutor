<script setup lang="ts">
import { computed, ref } from 'vue'
import FilterBar from '@/components/FilterBar.vue'
import HealthNotice from '@/components/HealthNotice.vue'
import SourceChip from '@/components/SourceChip.vue'
import { renderMarkdown } from '@/lib/markdown'
import { useHealthStore } from '@/stores/health'
import { useQuizStore } from '@/stores/quiz'
import { useSessionStore } from '@/stores/session'

const topics = ['Normalisierung', 'SQL', 'Subnetting', 'Pseudocode', 'UML', 'Datenschutz']

const quiz = useQuizStore()
const health = useHealthStore()
const session = useSessionStore()
const hasEmptyAnswer = ref(false)

const isBusy = computed(() => quiz.status === 'drawing' || quiz.status === 'grading')
const gradeHtml = computed(() => renderMarkdown(quiz.grade))

function draw(topic = quiz.topic): void {
  quiz.topic = topic.trim()
  if (quiz.topic) void quiz.draw(session.filters)
}

function submit(): void {
  hasEmptyAnswer.value = !quiz.answer.trim()
  if (!hasEmptyAnswer.value) void quiz.submit()
}
</script>

<template>
  <main class="page">
    <section class="with-margin pt-8 pb-6 lg:pt-12">
      <div>
        <h1 class="mb-5 text-3xl leading-tight font-bold">Prüfungsaufgabe üben</h1>
        <HealthNotice />
        <form @submit.prevent="draw()">
          <label for="topic" class="mb-1.5 block font-semibold">Thema</label>
          <input
            id="topic"
            v-model="quiz.topic"
            class="field squared h-[44px] px-[14px]"
            maxlength="300"
            placeholder="Zum Beispiel Normalisierung"
            autocomplete="off"
            required
          />
          <div class="mt-2.5 flex flex-wrap items-center gap-2">
            <FilterBar />
            <button
              type="submit"
              class="btn ml-auto"
              :class="quiz.task ? 'btn-plain' : 'btn-primary'"
              :disabled="isBusy || !health.isOnline"
            >
              {{ quiz.task ? 'Andere Aufgabe ziehen' : 'Aufgabe ziehen' }}
            </button>
          </div>
        </form>
        <div v-if="!quiz.task" class="mt-7 flex max-w-[68ch] flex-wrap gap-2">
          <button
            v-for="topic in topics"
            :key="topic"
            type="button"
            class="btn btn-plain"
            :disabled="isBusy || !health.isOnline"
            @click="draw(topic)"
          >
            {{ topic }}
          </button>
        </div>
        <p v-if="quiz.error" role="alert" class="text-red mt-4 font-semibold">{{ quiz.error }}</p>
      </div>
    </section>

    <template v-if="quiz.task">
      <section class="with-margin py-6" aria-labelledby="task-heading">
        <div class="min-w-0">
          <h2 id="task-heading" class="mb-3 text-xl font-bold">Aufgabe</h2>
          <p class="max-w-[68ch] break-words whitespace-pre-wrap" v-text="quiz.task.text"></p>
        </div>
        <aside class="mt-5 min-w-0 lg:mt-0" aria-label="Herkunft der Aufgabe">
          <SourceChip :key="quiz.task.id" :source="quiz.task.source" />
          <p class="text-muted mt-2 text-[0.9rem] leading-snug">
            {{
              quiz.task.has_solution
                ? 'Die Lösung liegt vor. Du siehst sie nach deiner Antwort.'
                : 'Dazu liegt keine Lösung vor. Das Modell bewertet mit eigenem Wissen und kann sich irren.'
            }}
          </p>
        </aside>
      </section>

      <section class="with-margin pt-2 pb-8">
        <form @submit.prevent="submit">
          <label for="answer" class="mb-2 block text-xl font-bold">Deine Antwort</label>
          <textarea
            id="answer"
            v-model="quiz.answer"
            class="field squared block min-h-[212px] resize-y px-[14px] py-[7px]"
            rows="7"
            maxlength="10000"
            :readonly="quiz.status === 'grading'"
          ></textarea>
          <div class="mt-2.5 flex flex-wrap items-center justify-end gap-3">
            <p v-if="hasEmptyAnswer" role="alert" class="text-red mr-auto font-semibold">
              Schreib zuerst eine Antwort.
            </p>
            <button type="submit" class="btn btn-primary" :disabled="isBusy || !health.isOnline">
              {{ quiz.status === 'grading' ? 'Wird bewertet' : 'Antwort bewerten' }}
            </button>
          </div>
        </form>
      </section>

      <section
        v-if="quiz.status === 'grading' || quiz.status === 'graded'"
        class="with-margin pb-12"
      >
        <div class="min-w-0">
          <h2 class="text-accent mb-3 text-xl font-bold">Bewertung</h2>
          <p v-if="!quiz.grade" class="text-muted" role="status">Liest deine Antwort</p>
          <!-- eslint-disable-next-line vue/no-v-html -->
          <div class="prose" v-html="gradeHtml"></div>
          <template v-if="quiz.solution && quiz.status === 'graded'">
            <h2 class="text-green mt-8 mb-3 text-xl font-bold">Musterlösung</h2>
            <p class="max-w-[68ch] break-words whitespace-pre-wrap" v-text="quiz.solution.text"></p>
          </template>
          <button
            v-if="quiz.status === 'graded'"
            type="button"
            class="btn btn-primary mt-8"
            :disabled="!health.isOnline"
            @click="draw()"
          >
            Nächste Aufgabe
          </button>
        </div>
        <aside
          v-if="quiz.solution && quiz.status === 'graded'"
          class="mt-5 min-w-0 lg:mt-0"
          aria-label="Herkunft der Musterlösung"
        >
          <SourceChip :key="quiz.solution.source.id" :source="quiz.solution.source" />
        </aside>
      </section>
    </template>
  </main>
</template>
