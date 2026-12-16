import { ref, watch } from 'vue'
import { readStored, writeStored } from './storage'

export const isSourcesPanelOpen = ref(readStored('sources-panel', true))

watch(isSourcesPanelOpen, (isOpen) => writeStored('sources-panel', isOpen))
