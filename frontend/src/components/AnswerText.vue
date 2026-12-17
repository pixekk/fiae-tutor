<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef, watch } from 'vue'
import { copyCode } from '@/lib/copyCode'
import { renderDiagrams, switchDiagramView } from '@/lib/diagrams'
import { renderMarkdown } from '@/lib/markdown'
import { isDark } from '@/lib/theme'
import DiagramDialog from './DiagramDialog.vue'

const props = withDefaults(
  defineProps<{ text: string; sourceCount?: number; isComplete?: boolean }>(),
  { sourceCount: 0, isComplete: true },
)

const container = useTemplateRef<HTMLElement>('container')
const enlarged = ref<{ src: string; width: number; height: number } | null>(null)
const html = computed(() => renderMarkdown(props.text, props.sourceCount))

function drawDiagrams(): void {
  if (props.isComplete) void renderDiagrams(container.value!, isDark.value)
}

function enlargeDiagram(event: MouseEvent): void {
  const image = (event.target as HTMLElement).closest('.diagram')?.querySelector('img')
  if (!image) return
  enlarged.value = {
    src: image.src,
    width: Number(image.getAttribute('width')),
    height: Number(image.getAttribute('height')),
  }
}

function handleClick(event: MouseEvent): void {
  void copyCode(event)
  switchDiagramView(event)
  enlargeDiagram(event)
}

watch([html, isDark, () => props.isComplete], drawDiagrams, { flush: 'post' })
onMounted(drawDiagrams)
</script>

<template>
  <div>
    <!-- eslint-disable-next-line vue/no-v-html -->
    <div ref="container" class="prose" @click="handleClick" v-html="html"></div>
    <DiagramDialog v-if="enlarged" v-bind="enlarged" @close="enlarged = null" />
  </div>
</template>
