<script setup lang="ts">
import { CornerDownLeft, LoaderCircle, RefreshCw } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import ExamTimer from '@/components/ExamTimer.vue'
import FilterBar from '@/components/FilterBar.vue'
import HealthNotice from '@/components/HealthNotice.vue'
import SourceChip from '@/components/SourceChip.vue'
import { useChatStore } from '@/stores/chat'
import { useExamStore } from '@/stores/exam'
import { useHealthStore } from '@/stores/health'
import { useSessionStore } from '@/stores/session'

// Die Chat-API nimmt höchstens 4000 Zeichen an.
const DEEPEN_LIMIT = 3000

const exam = useExamStore()
const chat = useChatStore()
const health = useHealthStore()
const session = useSessionStore()
const router = useRouter()
const isCode = ref(false)
const hasEmptyAnswer = ref(false)
const isSolutionOpen = ref(false)

const drawLabel = computed(() => (exam.task ? 'Andere Aufgabe ziehen' : 'Aufgabe ziehen'))

watch(
  () => exam.grade,
  () => (isSolutionOpen.value = false),
)

function draw(): void {
  hasEmptyAnswer.value = false
  void exam.draw(session.filters)
}

function submit(): void {
  hasEmptyAnswer.value = !exam.answer.trim()
  if (!hasEmptyAnswer.value) void exam.submit()
}

async function deepen(): Promise<void> {
  const text = exam.task!.text.slice(0, DEEPEN_LIMIT)
  await router.push('/')
  // Ohne Filter, damit auch Unterrichtsmaterial zum Thema gefunden wird.
  const filters = { part: null, year: null, beruf: null }
  void chat.ask(`Erkläre mir das Thema dieser Aufgabe Schritt für Schritt:\n\n${text}`, filters)
}
</script>

<template>
  <main class="page" :class="{ 'is-margin-closed': !exam.task }">
    <section class="with-margin pt-8 pb-6 lg:pt-12">
      <div>
        <h1 class="text-3xl leading-tight font-bold">Prüfungsmodus</h1>
        <p class="text-muted mt-2 mb-5 max-w-[60ch]">
          Zieh eine zufällige Aufgabe, beantworte sie und lass deine Antwort einschätzen.
        </p>
        <HealthNotice />
        <form @submit.prevent="draw">
          <label for="keyword" class="mb-1.5 block font-semibold">Stichwort (optional)</label>
          <div class="field squared">
            <input
              id="keyword"
              v-model="exam.keyword"
              maxlength="300"
              placeholder="Leer: zufällige Aufgabe"
              autocomplete="off"
            />
            <button
              type="submit"
              class="btn-send"
              :aria-label="drawLabel"
              :title="drawLabel"
              :disabled="exam.isBusy || !health.isOnline"
            >
              <LoaderCircle v-if="exam.status === 'drawing'" class="size-[18px] animate-spin" />
              <RefreshCw v-else-if="exam.task" class="size-[18px]" />
              <CornerDownLeft v-else class="size-[18px]" />
            </button>
          </div>
          <FilterBar v-model:topic="exam.topic" class="mt-2.5" with-topic />
          <div class="mt-1.5 flex flex-wrap gap-x-6 text-[0.95rem]">
            <label class="flex min-h-11 items-center gap-2">
              <input v-model="exam.allowWithoutSolution" type="checkbox" class="size-4" />
              Auch Aufgaben ohne Lösung
            </label>
            <label
              class="flex min-h-11 items-center gap-2"
              title="Zieht bevorzugt aus deinen schwächsten Themen, solange kein Stichwort und kein Thema gewählt ist"
            >
              <input v-model="exam.isPracticingWeaknesses" type="checkbox" class="size-4" />
              Schwächen üben
            </label>
            <label class="flex min-h-11 items-center gap-2">
              <input v-model="exam.hasTimer" type="checkbox" class="size-4" />
              Zeit messen
            </label>
          </div>
        </form>
        <p v-if="exam.count" class="text-muted mt-2 text-[0.95rem] tabular-nums">
          {{ exam.count === 1 ? '1 Aufgabe' : `${exam.count} Aufgaben` }} bearbeitet, im Schnitt
          {{ exam.average }} %
          <button
            type="button"
            class="hover:text-accent ml-2 min-h-11 underline underline-offset-4"
            @click="exam.resetResults"
          >
            Zurücksetzen
          </button>
        </p>
        <p v-if="exam.error" role="alert" class="text-red mt-4 font-semibold">{{ exam.error }}</p>
      </div>
    </section>

    <template v-if="exam.task">
      <section class="with-margin py-6" aria-labelledby="task-heading">
        <div class="min-w-0">
          <div class="mb-3 flex items-baseline justify-between gap-4">
            <h2 id="task-heading" class="text-xl font-bold">Aufgabe</h2>
            <ExamTimer
              v-if="exam.hasTimer"
              :started-at="exam.startedAt"
              :finished-at="exam.finishedAt"
            />
          </div>
          <p class="max-w-[68ch] break-words whitespace-pre-wrap" v-text="exam.task.text"></p>
        </div>
        <aside class="mt-5 min-w-0 lg:mt-0" aria-label="Herkunft der Aufgabe">
          <SourceChip :key="exam.task.id" :source="exam.task.source" />
          <p class="text-muted mt-2 text-[0.9rem] leading-snug">
            {{
              exam.task.has_solution
                ? 'Die Musterlösung liegt vor. Du kannst sie nach der Einschätzung ansehen.'
                : 'Dazu liegt keine Musterlösung vor. Deine Antwort wird nur grob geprüft.'
            }}
          </p>
        </aside>
      </section>

      <section class="with-margin pt-2 pb-8">
        <form @submit.prevent="submit">
          <div class="mb-1 flex items-center justify-between gap-4">
            <label for="answer" class="text-xl font-bold">Deine Antwort</label>
            <label class="flex min-h-11 items-center gap-2 text-[0.95rem]">
              <input v-model="isCode" type="checkbox" class="size-4" />
              Code
            </label>
          </div>
          <div class="field squared">
            <textarea
              id="answer"
              v-model="exam.answer"
              class="min-h-[210px] resize-y"
              :class="{ 'font-mono text-[0.9rem]': isCode }"
              :spellcheck="!isCode"
              :wrap="isCode ? 'off' : 'soft'"
              rows="7"
              maxlength="10000"
              :readonly="exam.status === 'grading'"
            ></textarea>
          </div>
          <div class="mt-2.5 flex flex-wrap items-center justify-end gap-3">
            <p v-if="hasEmptyAnswer" role="alert" class="text-red mr-auto font-semibold">
              Schreib zuerst eine Antwort.
            </p>
            <button
              type="submit"
              class="btn gap-2"
              :class="exam.status === 'graded' ? 'btn-plain' : 'btn-primary'"
              :disabled="exam.isBusy || !health.isOnline"
            >
              <LoaderCircle v-if="exam.status === 'grading'" class="size-[18px] animate-spin" />
              {{ exam.status === 'graded' ? 'Neu bewerten' : 'Bewerten' }}
            </button>
          </div>
        </form>
        <p v-if="exam.status === 'grading'" class="text-muted mt-2" role="status">
          Das Modell liest deine Antwort. Das kann bis zu einer Minute dauern.
        </p>
      </section>

      <section v-if="exam.grade" class="with-margin pb-12" aria-labelledby="grade-heading">
        <div class="min-w-0">
          <h2 id="grade-heading" class="text-xl font-bold">
            Einschätzung: <span class="text-accent">{{ exam.grade.percent }} %</span>
          </h2>
          <p class="text-muted mt-1 mb-5 max-w-[68ch] text-[0.95rem]">
            <template v-if="!exam.grade.solution">
              Ohne Musterlösung wurde deine Antwort nur grob geprüft.
            </template>
            Das ist eine Einschätzung des Modells, keine offizielle Bewertung.
          </p>
          <div class="grid max-w-[68ch] gap-5 break-words">
            <div v-if="exam.grade.correct.length">
              <h3 class="text-green font-bold">Richtig</h3>
              <ul class="mt-1 list-disc pl-5">
                <li v-for="remark in exam.grade.correct" :key="remark">{{ remark }}</li>
              </ul>
            </div>
            <div v-if="exam.grade.missing.length">
              <h3 class="text-red font-bold">Fehlt oder falsch</h3>
              <ul class="mt-1 list-disc pl-5">
                <li v-for="remark in exam.grade.missing" :key="remark">{{ remark }}</li>
              </ul>
            </div>
            <div>
              <h3 class="font-bold">Tipp</h3>
              <p class="mt-1">{{ exam.grade.hint }}</p>
            </div>
          </div>
          <div class="mt-7 flex flex-wrap gap-2">
            <button
              type="button"
              class="btn btn-primary"
              :disabled="exam.isBusy || !health.isOnline"
              @click="draw"
            >
              Nächste Aufgabe
            </button>
            <button
              v-if="exam.grade.solution"
              type="button"
              class="btn btn-plain"
              :aria-expanded="isSolutionOpen"
              @click="isSolutionOpen = !isSolutionOpen"
            >
              {{ isSolutionOpen ? 'Musterlösung ausblenden' : 'Musterlösung zeigen' }}
            </button>
            <button
              type="button"
              class="btn btn-plain"
              :disabled="chat.isStreaming || !health.isOnline"
              @click="deepen"
            >
              Thema vertiefen
            </button>
          </div>
          <div v-if="isSolutionOpen && exam.grade.solution" class="mt-8">
            <h3 class="text-green mb-3 text-xl font-bold">Musterlösung</h3>
            <p
              class="max-w-[68ch] break-words whitespace-pre-wrap"
              v-text="exam.grade.solution.text"
            ></p>
          </div>
        </div>
        <aside
          v-if="isSolutionOpen && exam.grade.solution"
          class="mt-5 min-w-0 lg:mt-0"
          aria-label="Herkunft der Musterlösung"
        >
          <SourceChip :key="exam.grade.solution.source.id" :source="exam.grade.solution.source" />
        </aside>
      </section>
    </template>
  </main>
</template>
