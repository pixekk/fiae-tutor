<script setup lang="ts">
import { computed, onMounted, useTemplateRef, watch } from 'vue'
import { copyCode } from '@/lib/copyCode'
import { renderDiagrams, switchDiagramView } from '@/lib/diagrams'
import { renderMarkdown } from '@/lib/markdown'
import { isDark } from '@/lib/theme'

const props = withDefaults(
  defineProps<{ text: string; sourceCount?: number; isComplete?: boolean }>(),
  { sourceCount: 0, isComplete: true },
)

const container = useTemplateRef<HTMLElement>('container')
const html = computed(() => renderMarkdown(props.text, props.sourceCount))

function drawDiagrams(): void {
  if (props.isComplete) void renderDiagrams(container.value!, isDark.value)
}

function handleClick(event: MouseEvent): void {
  void copyCode(event)
  switchDiagramView(event)
}

watch([html, isDark, () => props.isComplete], drawDiagrams, { flush: 'post' })
onMounted(drawDiagrams)
</script>

<template>
  <!-- eslint-disable-next-line vue/no-v-html -->
  <div ref="container" class="prose" @click="handleClick" v-html="html"></div>
</template>
