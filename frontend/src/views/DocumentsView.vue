<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import HealthNotice from '@/components/HealthNotice.vue'
import { useHealthStore } from '@/stores/health'
import { useIngestStore } from '@/stores/ingest'

const store = useIngestStore()
const health = useHealthStore()
const isConfirming = ref(false)

const run = computed(() => store.status?.run)
const files = computed(() => store.status?.files ?? [])
const failures = computed(() => Object.entries(run.value?.failed ?? {}))

function rebuild(): void {
  if (isConfirming.value) void store.start(true)
  isConfirming.value = !isConfirming.value
}

onMounted(store.load)
onBeforeUnmount(store.stopPolling)
</script>

<template>
  <main class="page">
    <div class="with-margin flex-1 pt-8 pb-12 lg:pt-12">
      <section class="min-w-0">
        <h1 class="mb-6 text-3xl leading-tight font-bold">Dokumente</h1>
        <p v-if="store.error" role="alert" class="text-red mb-4 font-semibold">{{ store.error }}</p>
        <p v-if="store.status && !files.length" class="max-w-[60ch]">
          Noch nichts eingelesen. Lege deine Unterlagen auf dem Server in den Ordner
          <code class="font-mono">data/</code> und starte dann das Einlesen.
        </p>
        <table v-if="files.length" class="w-full text-left tabular-nums">
          <thead class="text-muted text-[0.9rem]">
            <tr>
              <th scope="col" class="pb-2 font-semibold">Datei</th>
              <th scope="col" class="pb-2 pl-4 text-right font-semibold">Seiten</th>
              <th scope="col" class="pb-2 pl-4 text-right font-semibold">Textstellen</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="file in files" :key="file.name" class="border-line border-t align-top">
              <td class="py-2.5 [overflow-wrap:anywhere]">
                {{ file.name }}
                <span v-if="file.ocr" class="text-muted block text-[0.9rem]">
                  Gescannt, Text per OCR erkannt
                </span>
              </td>
              <td class="py-2.5 pl-4 text-right">{{ file.pages }}</td>
              <td class="py-2.5 pl-4 text-right">{{ file.chunks }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <aside class="mt-10 min-w-0 lg:mt-0" aria-label="Einlesen">
        <HealthNotice />
        <div class="grid gap-2">
          <button
            type="button"
            class="btn btn-primary"
            :disabled="run?.running || !health.isOnline"
            @click="store.start(false)"
          >
            {{ run?.running ? 'Liest ein' : 'Neue Dateien einlesen' }}
          </button>
          <button
            type="button"
            class="btn btn-plain"
            :disabled="run?.running || !health.isOnline"
            @click="rebuild"
          >
            {{ isConfirming ? 'Index wirklich neu aufbauen?' : 'Alles neu einlesen' }}
          </button>
          <button
            v-if="isConfirming"
            type="button"
            class="text-muted hover:text-accent min-h-11"
            @click="isConfirming = false"
          >
            Abbrechen
          </button>
        </div>

        <div v-if="run?.started_at" class="mt-5 text-[0.95rem] leading-snug" role="status">
          <p v-if="run.running" class="break-words">{{ run.message || 'Sucht nach Dateien' }}</p>
          <p v-else-if="run.error" class="text-red font-semibold">{{ run.error }}</p>
          <dl v-else class="grid grid-cols-[1fr_auto] gap-y-1 tabular-nums">
            <dt>Eingelesen</dt>
            <dd>{{ run.processed }}</dd>
            <dt>Unverändert</dt>
            <dd>{{ run.unchanged }}</dd>
            <dt>Entfernt</dt>
            <dd>{{ run.removed }}</dd>
            <dt>Fehlgeschlagen</dt>
            <dd>{{ failures.length }}</dd>
          </dl>
          <ul v-if="failures.length" class="mt-4 grid gap-3">
            <li v-for="[name, reason] in failures" :key="name" class="break-words">
              <span class="font-semibold">{{ name }}</span>
              <span class="text-red block">{{ reason }}</span>
            </li>
          </ul>
        </div>
      </aside>
    </div>
  </main>
</template>
