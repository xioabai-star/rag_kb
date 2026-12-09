<script setup>
import { ref, watch, nextTick, useId } from 'vue'

const props = defineProps({
  open: Boolean,
  title: { type: String, required: true },
  description: { type: String, required: true },
  busy: Boolean,
  error: { type: String, default: '' },
})
const emit = defineEmits(['cancel', 'confirm'])
const dialog = ref(null)
const cancelButton = ref(null)
const titleId = useId()
const descriptionId = useId()
watch(() => props.open, async (open) => {
  await nextTick()
  if (open && !dialog.value.open) {
    dialog.value.showModal()
    cancelButton.value.focus()
  } else if (!open && dialog.value.open) dialog.value.close()
})
</script>

<template>
  <dialog ref="dialog" class="confirm-dialog" :aria-labelledby="titleId" :aria-describedby="descriptionId" @cancel.prevent="!busy && emit('cancel')">
    <h2 :id="titleId">{{ title }}</h2>
    <p :id="descriptionId">{{ description }}</p>
    <p v-if="error" class="error-note" role="alert">{{ error }}</p>
    <div class="dialog-actions">
      <button ref="cancelButton" class="secondary-btn" :disabled="busy" @click="emit('cancel')">取消</button>
      <button class="primary-btn danger-btn" :disabled="busy" @click="emit('confirm')">{{ busy ? '正在删除…' : '确认删除' }}</button>
    </div>
  </dialog>
</template>

<style scoped>
.confirm-dialog { margin: auto; width: min(400px, calc(100% - 40px)); padding: 28px; border: 1px solid var(--border); border-radius: 14px; color: var(--text); box-shadow: var(--shadow); }
.confirm-dialog::backdrop { background: #1d302c55; }
h2 { font-size: 19px; font-weight: 600; }
p { margin-top: 12px; color: var(--muted); line-height: 1.8; overflow-wrap: anywhere; }
.dialog-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 24px; }
.danger-btn { background: var(--danger); border-color: var(--danger); padding: 8px 13px; }
.danger-btn:hover:not(:disabled) { background: #92332e; border-color: #92332e; }
</style>
