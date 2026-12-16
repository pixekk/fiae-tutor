<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useIngestStore } from '@/stores/ingest'

const store = useIngestStore()
const files = computed(() => store.status?.files ?? [])

onMounted(store.load)
</script>

<template>
  <main class="page is-margin-closed">
    <div class="with-margin flex-1 pt-8 pb-12 lg:pt-12">
      <section class="min-w-0">
        <h1 class="mb-6 text-3xl leading-tight font-bold">Dokumente</h1>
        <p v-if="store.error" role="alert" class="text-red mb-4 font-semibold">{{ store.error }}</p>
        <p v-if="store.status && !files.length" class="max-w-[60ch]">Noch nichts eingelesen.</p>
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
    </div>
  </main>
</template>
