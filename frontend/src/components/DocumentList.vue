<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { uploadDocument, listDocuments, deleteDocument } from '../api'
import AppIcon from './AppIcon.vue'
import ConfirmDialog from './ConfirmDialog.vue'

defineProps({ expanded: { type: Boolean, default: true } })
const emit = defineEmits(['toggle', 'count'])
const documents = ref([])
const uploading = ref(false)
const loading = ref(true)
const readError = ref('')
const actionError = ref('')
const notice = ref('')
const fileInput = ref(null)
const deleteTarget = ref(null)
const deleting = ref(false)
const deleteError = ref('')
let timer
let disposed = false
let refreshRequest

const refresh = () => {
  if (refreshRequest) return refreshRequest
  refreshRequest = (async () => {
    try {
      const data = await listDocuments()
      if (disposed) return
      documents.value = data.documents || []
      emit('count', documents.value.length)
      readError.value = ''
    } catch (e) {
      if (!disposed) readError.value = e.message || '文档加载失败，请重试'
    } finally {
      loading.value = false
      refreshRequest = null
    }
  })()
  return refreshRequest
}

const onPick = async (e) => {
  const file = e.target.files?.[0]
  e.target.value = ''
  if (!file || uploading.value) return
  actionError.value = ''
  notice.value = ''
  if (!/\.(md|txt|pdf|docx)$/i.test(file.name)) {
    actionError.value = '请选择 PDF、Word、Markdown 或 TXT 文档。'
    return
  }
  uploading.value = true
  try {
    await uploadDocument(file)
    if (disposed) return
    notice.value = '上传成功，正在处理文档。'
    await refresh()
  } catch (e) {
    actionError.value = e.message || '上传失败，请重新选择文件'
  } finally { uploading.value = false }
}

const requestDelete = (doc) => {
  deleteTarget.value = doc
  deleteError.value = ''
}
const remove = async () => {
  if (!deleteTarget.value || deleting.value) return
  deleting.value = true
  deleteError.value = ''
  try {
    await deleteDocument(deleteTarget.value.doc_id)
    deleteTarget.value = null
    notice.value = '文档已删除。'
    await refresh()
  } catch (e) {
    deleteError.value = e.message || '删除失败，请重试'
  } finally { deleting.value = false }
}

const extension = name => name.split('.').pop().toLowerCase()
const formatSize = (size = 0) => size >= 1048576 ? `${(size / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(size / 1024))} KB`
const statusLabel = status => ({ ready: '已就绪', processing: '处理中', failed: '处理失败' })[status] || '等待处理'

onMounted(() => {
  refresh()
  timer = setInterval(refresh, 3000)
})
onUnmounted(() => {
  disposed = true
  clearInterval(timer)
})
</script>

<template>
  <section id="workspace-documents" class="documents-panel" :class="{ collapsed: !expanded }" aria-label="知识库文档" :aria-busy="loading">
    <header class="documents-header">
      <button class="documents-heading" :aria-expanded="expanded" aria-controls="document-list" @click="emit('toggle')">我的文档<AppIcon name="chevron" :class="{ rotated: !expanded }" /></button>
      <button class="secondary-btn upload-button" :disabled="uploading" @click="fileInput.click()"><AppIcon name="upload" />{{ uploading ? '上传中…' : '上传文档' }}</button>
      <input ref="fileInput" class="sr-only" tabindex="-1" type="file" accept=".md,.txt,.pdf,.docx" aria-label="选择上传文档" :disabled="uploading" @change="onPick" />
    </header>
    <p v-if="actionError" class="error-note panel-message" role="alert">{{ actionError }}</p>
    <p class="sr-only" role="status">{{ notice }}</p>
    <div v-show="expanded" id="document-list" class="document-list">
      <div v-if="loading" class="document-skeleton" aria-label="正在加载文档"><div v-for="i in 2" :key="i" class="skeleton"></div></div>
      <div v-if="readError" class="panel-message" role="alert"><p class="error-note">{{ readError }}</p><button class="text-btn" @click="refresh">重新加载</button></div>
      <article v-for="doc in documents" :key="doc.doc_id" class="document-item">
        <span class="file-type" :class="extension(doc.filename)" aria-hidden="true">{{ extension(doc.filename) === 'docx' ? 'W' : extension(doc.filename) === 'pdf' ? 'PDF' : 'TXT' }}</span>
        <div class="document-info">
          <h3 :title="doc.filename">{{ doc.filename }}</h3>
          <div class="document-meta"><span class="document-status" :class="doc.status"><AppIcon v-if="doc.status === 'ready'" name="check" /><span v-else class="status-dot"></span>{{ statusLabel(doc.status) }}</span><span>{{ formatSize(doc.size) }}</span></div>
          <p v-if="doc.status === 'processing'" class="processing-hint">解析完成后即可用于问答</p>
          <p v-if="doc.status === 'failed'" class="error-note">{{ doc.error || '请检查文档内容后重新上传。' }}</p>
        </div>
        <button class="icon-btn delete-document" :aria-label="`删除文档：${doc.filename}`" title="删除文档" :disabled="deleting" @click="requestDelete(doc)"><AppIcon name="trash" /></button>
      </article>
      <div v-if="!loading && !documents.length && !readError" class="document-empty"><AppIcon name="book" /><p>从一份企业文档开始</p><span>上传制度、手册或流程资料</span></div>
    </div>
    <p v-if="expanded" class="file-hint">支持 PDF、DOCX、MD、TXT</p>
    <ConfirmDialog :open="!!deleteTarget" title="删除文档" :description="`删除「${deleteTarget?.filename || ''}」后，知识库将同步移除其内容。`" :busy="deleting" :error="deleteError" @cancel="deleteTarget = null" @confirm="remove" />
  </section>
</template>

<style scoped>
.documents-panel { display: flex; flex-direction: column; flex: 0 1 auto; min-height: 95px; max-height: 42%; border-top: 1px solid var(--border); padding: 16px 16px 13px; }
.documents-panel.collapsed { min-height: auto; }
.documents-header { display: flex; align-items: center; justify-content: space-between; gap: 6px; flex-shrink: 0; }
.documents-heading { display: flex; align-items: center; gap: 7px; font-size: 12px; font-weight: 500; white-space: nowrap; }
.documents-heading .icon { width: 13px; height: 13px; transition: transform .18s; }
.rotated { transform: rotate(-90deg); }
.upload-button { font-size: 11px; padding: 6px 8px; gap: 5px; }
.upload-button .icon { width: 14px; height: 14px; }
.document-list { margin-top: 13px; overflow-y: auto; min-height: 0; }
.document-item { display: flex; align-items: flex-start; gap: 10px; padding: 10px 3px; border-radius: 6px; }
.file-type { width: 28px; height: 34px; margin-top: 1px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; border-radius: 4px 9px 4px 4px; background: #e1e6df; color: #566350; font-size: 8px; font-weight: 600; }
.file-type.pdf { color: #ae4b42; background: #f4e0db; }
.file-type.docx { color: #42689d; background: #dfe7f2; font-size: 16px; }
.document-info { flex: 1; min-width: 0; }
h3 { font-size: 12px; font-weight: 400; line-height: 1.7; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.document-meta { display: flex; align-items: center; gap: 9px; font-size: 10px; color: var(--muted); margin-top: 4px; font-variant-numeric: tabular-nums; }
.document-status { display: inline-flex; align-items: center; gap: 3px; }
.document-status.ready { color: var(--accent); }
.document-status.processing { color: #865d1c; }
.document-status.failed { color: var(--danger); }
.document-status .icon { width: 11px; height: 11px; padding: 1px; border-radius: 50%; background: var(--accent); color: white; }
.status-dot { width: 4px; height: 4px; background: currentColor; border-radius: 50%; }
.delete-document { width: 24px; height: 28px; margin-left: -6px; opacity: 0; }
.delete-document .icon { width: 13px; height: 13px; }
.document-item:hover .delete-document, .document-item:focus-within .delete-document { opacity: 1; }
.delete-document:hover:not(:disabled) { color: var(--danger); background: var(--danger-soft); }
.file-hint { margin-top: 10px; color: var(--muted); font-size: 10px; flex-shrink: 0; }
.processing-hint { font-size: 10px; color: var(--muted); margin-top: 4px; line-height: 1.5; }
.panel-message { padding: 8px 2px; font-size: 12px; }
.document-empty { font-size: 11px; color: var(--muted); padding: 10px 0; line-height: 1.8; }
.document-empty .icon { display: none; }
.document-empty p { color: var(--text); margin-bottom: 2px; }
.document-skeleton .skeleton { height: 26px; margin: 10px 0; }
.document-skeleton .skeleton:last-child { width: 75%; }
@media (hover: none) { .delete-document { opacity: 1; } }
@media (max-width: 760px) { .delete-document { opacity: 1; width: 32px; height: 34px; } .upload-button { min-height: 36px; } .documents-heading { min-height: 36px; } }
</style>
