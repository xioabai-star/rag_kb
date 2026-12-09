<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { listSessions, deleteSession, getSessionMessages } from './api'
import { fetchMe, clearToken } from './auth'
import { useChatStream } from './composables/useChatStream'
import DocumentList from './components/DocumentList.vue'
import SessionList from './components/SessionList.vue'
import ChatArea from './components/ChatArea.vue'
import LoginView from './components/LoginView.vue'
import AppIcon from './components/AppIcon.vue'
import ConfirmDialog from './components/ConfirmDialog.vue'
import ReimbursementLookup from './components/ReimbursementLookup.vue'

const currentUser = ref(null)
const booting = ref(true)
const bootError = ref('')
const sessions = ref([])
const sessionsLoading = ref(false)
const sessionsError = ref('')
const activeThreadId = ref('')
const messages = ref([])
const historyLoading = ref(false)
const historyError = ref('')
const showDocuments = ref(true)
const documentCount = ref(0)
const mobileMenu = ref(null)
const menuOpen = ref(false)
const menuButton = ref(null)
const sidebar = ref(null)
const deleteTarget = ref(null)
const deleting = ref(false)
const deleteError = ref('')
const { isStreaming, streamChat, cancelStream } = useChatStream()
const busy = computed(() => isStreaming.value || historyLoading.value || deleting.value)
const activeTitle = computed(() => sessions.value.find(s => s.thread_id === activeThreadId.value)?.title || messages.value.find(m => m.role === 'user')?.content || '新的会话')
let historyRequest = 0
let sessionsRequest = 0
let mobileQuery

const loadSessions = async () => {
  const request = ++sessionsRequest
  sessionsLoading.value = true
  try {
    const data = await listSessions()
    if (request !== sessionsRequest) return
    sessions.value = data.sessions || []
    sessionsError.value = ''
  } catch (e) {
    if (request === sessionsRequest) sessionsError.value = e.message || '会话加载失败，请重试'
  } finally {
    if (request === sessionsRequest) sessionsLoading.value = false
  }
}

const rememberThread = threadId => {
  // 浏览器按账号记住上次打开的会话，恢复前还会用服务端的会话列表核对归属。
  activeThreadId.value = threadId
  const key = `ragkb.thread.${currentUser.value.user_id}`
  if (threadId) localStorage.setItem(key, threadId)
  else localStorage.removeItem(key)
}

const restoreSession = async () => {
  const userId = currentUser.value.user_id
  await loadSessions()
  if (currentUser.value?.user_id !== userId) return
  const saved = localStorage.getItem(`ragkb.thread.${userId}`)
  if (saved && sessions.value.some(s => s.thread_id === saved)) await selectSession(saved)
}

const boot = async () => {
  booting.value = true
  bootError.value = ''
  try {
    currentUser.value = await fetchMe()
    if (currentUser.value) await restoreSession()
  } catch {
    bootError.value = '暂时无法连接服务，请检查连接后重试。'
  } finally {
    booting.value = false
  }
}

const onAuthed = async (user) => {
  currentUser.value = user
  await restoreSession()
}

const resetAccount = () => {
  cancelStream()
  historyRequest++
  sessionsRequest++
  currentUser.value = null
  sessions.value = []
  sessionsLoading.value = false
  activeThreadId.value = ''
  messages.value = []
  historyLoading.value = false
  historyError.value = ''
  sessionsError.value = ''
  bootError.value = ''
  deleteTarget.value = null
  documentCount.value = 0
  menuOpen.value = false
  mobileMenu.value?.close()
}

const logout = () => {
  clearToken()
  resetAccount()
}

const closeMenu = () => mobileMenu.value?.close()
const openMenu = async () => {
  if (!mobileMenu.value || mobileMenu.value.open) return
  menuOpen.value = true
  await nextTick()
  mobileMenu.value.showModal()
  sidebar.value.querySelector('button:not(:disabled)')?.focus()
}
const restoreSidebar = () => {
  menuOpen.value = false
  if (mobileQuery.matches) menuButton.value?.focus()
}
const onViewportChange = () => {
  if (!mobileQuery.matches) closeMenu()
}

const send = (text) => {
  if (busy.value || !text.trim()) return
  messages.value.push({ id: crypto.randomUUID(), role: 'user', content: text, status: '' })
  messages.value.push({ id: crypto.randomUUID(), role: 'assistant', content: '', status: '', references: [], error: '' })
  // 保留当前回答的响应式对象，事件始终写入发起请求时的消息。
  const answer = messages.value[messages.value.length - 1]
  streamChat(text, activeThreadId.value, {
    session: (p) => {
      rememberThread(p.thread_id)
      loadSessions()
    },
    message: (p) => { answer.content += p.content },
    status: (p) => { answer.status = ['kb_question', 'tool_request'].includes(p.status) ? '' : p.status },
    references: (p) => { answer.references = p.references || [] },
    done: (p) => {
      answer.reimbursementTaskId = p.reimbursement_task_id
      if (!answer.content && p.content) answer.content = p.content
      if (p.status) answer.status = p.status
      if (p.references?.length) answer.references = p.references
    },
    error: (p) => { answer.error = p.error || '回答生成失败，请稍后重新提问。' },
  }).finally(() => { if (currentUser.value) loadSessions() })
}

const selectSession = async (threadId) => {
  if (isStreaming.value || deleting.value) return
  const request = ++historyRequest
  rememberThread(threadId)
  historyLoading.value = true
  historyError.value = ''
  messages.value = []
  closeMenu()
  try {
    const data = await getSessionMessages(threadId)
    if (request !== historyRequest) return
    messages.value = (data.messages || []).map(m => ({
      id: crypto.randomUUID(), role: m.role, content: m.content, status: '', references: [],
      reimbursementTaskId: m.reimbursement_task_id,
    }))
  } catch (e) {
    if (request === historyRequest) historyError.value = e.message || '历史消息加载失败'
  } finally {
    if (request === historyRequest) historyLoading.value = false
  }
}

const newSession = () => {
  if (busy.value) return
  historyRequest++
  rememberThread('')
  messages.value = []
  historyError.value = ''
  closeMenu()
}

const requestDelete = (session) => {
  if (busy.value) return
  deleteError.value = ''
  deleteTarget.value = session
}
const removeSession = async () => {
  if (!deleteTarget.value || deleting.value) return
  const threadId = deleteTarget.value.thread_id
  deleting.value = true
  deleteError.value = ''
  try {
    await deleteSession(threadId)
    if (threadId === activeThreadId.value) {
      historyRequest++
      rememberThread('')
      messages.value = []
      historyError.value = ''
    }
    deleteTarget.value = null
    await loadSessions()
  } catch (e) {
    deleteError.value = e.message || '删除失败，请重试'
  } finally { deleting.value = false }
}

onMounted(() => {
  boot()
  window.addEventListener('auth-expired', resetAccount)
  mobileQuery = window.matchMedia('(max-width: 760px)')
  mobileQuery.addEventListener('change', onViewportChange)
})
onUnmounted(() => {
  cancelStream()
  window.removeEventListener('auth-expired', resetAccount)
  mobileQuery?.removeEventListener('change', onViewportChange)
})
</script>

<template>
  <main v-if="booting || bootError" class="boot-state" aria-live="polite" :aria-busy="booting">
    <span class="brand-mark">知</span>
    <h1>企业知识库</h1>
    <template v-if="booting">
      <p>正在打开工作台…</p>
      <div class="boot-lines" aria-hidden="true"><div class="skeleton"></div><div class="skeleton"></div></div>
    </template>
    <template v-else>
      <p>{{ bootError }}</p>
      <div class="boot-actions"><button class="primary-btn" @click="boot">重新连接</button><button class="text-btn" @click="logout">返回登录</button></div>
    </template>
  </main>
  <LoginView v-else-if="!currentUser" @authed="onAuthed" />
  <div v-else class="workspace">
    <a class="skip-link" href="#main-content">跳到问答区</a>
    <header class="topbar">
      <button ref="menuButton" class="icon-btn mobile-menu-button" aria-label="打开导航" aria-haspopup="dialog" @click="openMenu"><AppIcon name="menu" /></button>
      <div class="brand"><span class="brand-mark">知</span><span>企业知识库</span></div>
      <nav class="breadcrumb" aria-label="当前位置"><span>工作台</span><span aria-hidden="true">/</span><span class="breadcrumb-title">{{ activeTitle }}</span></nav>
      <div class="account"><span class="account-avatar" aria-hidden="true">{{ currentUser.username.slice(0, 1).toUpperCase() }}</span><span class="account-name">{{ currentUser.username }}</span><span class="account-role">{{ currentUser.role === 'admin' ? '管理员' : '员工' }}</span><button class="icon-btn" title="退出登录" aria-label="退出登录" @click="logout"><AppIcon name="logout" /></button></div>
    </header>
    <div class="workspace-body">
      <div class="sidebar-host">
        <Teleport defer to="#mobile-sidebar-host" :disabled="!menuOpen">
        <aside ref="sidebar" class="sidebar" aria-label="工作台导航">
          <div class="sidebar-top">
            <div class="mobile-sidebar-head"><span>工作台导航</span><button class="icon-btn" aria-label="关闭导航" @click="closeMenu"><AppIcon name="close" /></button></div>
            <button class="primary-btn new-session" :disabled="busy" @click="newSession"><AppIcon name="plus" />新建会话</button>
            <button class="documents-nav" :aria-expanded="showDocuments" aria-controls="workspace-documents" @click="showDocuments = !showDocuments"><AppIcon name="file" /><span>知识库文档</span><span class="document-count">{{ documentCount }}</span></button>
          </div>
          <SessionList :sessions="sessions" :active-thread-id="activeThreadId" :loading="sessionsLoading" :error="sessionsError" :disabled="isStreaming || deleting" @select="selectSession" @delete="requestDelete" @retry="loadSessions" />
          <ReimbursementLookup />
          <DocumentList :expanded="showDocuments" @toggle="showDocuments = !showDocuments" @count="documentCount = $event" />
        </aside>
        </Teleport>
      </div>
      <main id="main-content" class="main-panel" tabindex="-1">
        <header class="conversation-header"><div><h1 :title="activeTitle">{{ activeTitle }}</h1><p>基于企业资料回答</p></div><span class="workspace-label"><span></span>知识工作台</span></header>
        <ChatArea :messages="messages" :is-streaming="isStreaming" :loading="historyLoading" :load-error="historyError" :thread-id="activeThreadId" :username="currentUser.username" @send="send" @retry="selectSession(activeThreadId)" />
      </main>
    </div>
    <dialog ref="mobileMenu" class="mobile-menu" aria-label="工作台导航" @close="restoreSidebar" @click="(e) => e.target === mobileMenu && closeMenu()"><div id="mobile-sidebar-host" class="mobile-sidebar-host"></div></dialog>
    <ConfirmDialog :open="!!deleteTarget" title="删除会话" :description="`删除「${deleteTarget?.title || ''}」后，该会话的历史消息将一并移除。`" :busy="deleting" :error="deleteError" @cancel="deleteTarget = null" @confirm="removeSession" />
  </div>
</template>

<style scoped>
.workspace { height: 100dvh; display: flex; flex-direction: column; overflow: hidden; }
.topbar { height: 72px; flex: 0 0 auto; display: flex; align-items: center; gap: 30px; padding: 0 28px; background: var(--surface); border-bottom: 1px solid var(--border); }
.brand { display: flex; align-items: center; gap: 12px; white-space: nowrap; font-size: 20px; font-weight: 600; letter-spacing: -.5px; }
.breadcrumb { display: flex; align-items: center; gap: 15px; min-width: 0; padding-left: 30px; border-left: 1px solid var(--border); color: var(--muted); }
.breadcrumb-title { color: var(--text); max-width: 28vw; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.account { display: flex; align-items: center; gap: 10px; margin-left: auto; }
.account-avatar { display: flex; align-items: center; justify-content: center; width: 32px; height: 32px; border-radius: 50%; background: #e6ece7; color: #50645a; font-size: 13px; font-weight: 600; }
.account-name { max-width: 130px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.account-role { font-size: 11px; color: var(--muted); }
.workspace-body { display: grid; grid-template-columns: 272px minmax(0, 1fr); flex: 1; min-height: 0; }
.sidebar-host { min-height: 0; }
.sidebar { height: 100%; display: flex; flex-direction: column; background: var(--sidebar); border-right: 1px solid var(--border); }
.sidebar-top { flex-shrink: 0; padding: 22px 18px 0; }
.new-session { width: 100%; min-height: 46px; font-size: 15px; }
.documents-nav { width: 100%; display: flex; align-items: center; gap: 13px; padding: 24px 10px 22px; border-bottom: 1px solid var(--border); text-align: left; font-weight: 500; }
.documents-nav:hover { color: var(--accent); }
.document-count { margin-left: auto; color: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }
.main-panel { min-width: 0; min-height: 0; display: flex; flex-direction: column; outline: none; }
.conversation-header { display: flex; justify-content: space-between; align-items: center; gap: 20px; padding: 27px 38px 15px; flex-shrink: 0; }
.conversation-header h1 { max-width: min(60vw, 700px); font-size: 20px; line-height: 1.5; font-weight: 600; letter-spacing: -.5px; text-overflow: ellipsis; white-space: nowrap; overflow: hidden; }
.conversation-header p { font-size: 12px; margin-top: 5px; color: var(--muted); }
.workspace-label { display: flex; align-items: center; gap: 7px; font-size: 11px; color: var(--muted); white-space: nowrap; }
.workspace-label span { width: 5px; height: 5px; background: var(--accent); border-radius: 50%; }
.mobile-menu-button, .mobile-sidebar-head { display: none; }
.mobile-menu { margin: 0; width: min(320px, calc(100% - 40px)); height: 100dvh; max-height: 100dvh; max-width: none; border: none; color: var(--text); background: var(--sidebar); }
.mobile-menu::backdrop { background: #1d302c55; }
.mobile-sidebar-host { height: 100%; }
.boot-state { min-height: 100dvh; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 30px; text-align: center; }
.boot-state .brand-mark { width: 48px; height: 48px; margin-bottom: 20px; }
.boot-state h1 { font-size: 22px; font-weight: 600; }
.boot-state p { margin-top: 12px; color: var(--muted); line-height: 1.8; }
.boot-lines { width: 200px; margin-top: 24px; }
.boot-lines .skeleton { height: 7px; margin: 10px auto; }
.boot-lines .skeleton:last-child { width: 65%; }
.boot-actions { display: flex; align-items: center; gap: 20px; margin-top: 24px; }
@media (min-width: 1700px) { .workspace-body { grid-template-columns: 290px minmax(0, 1fr); } }
@media (max-width: 1000px) { .account-role, .workspace-label { display: none; } .topbar { gap: 20px; } .breadcrumb { padding-left: 20px; } .conversation-header { padding: 22px 24px 12px; } .workspace-body { grid-template-columns: 248px minmax(0, 1fr); } }
@media (max-width: 760px) {
  .topbar { height: 62px; gap: 10px; padding: 0 14px; }
  .brand { gap: 9px; font-size: 17px; }
  .brand-mark { width: 32px; height: 32px; font-size: 19px; border-radius: 8px; }
  .breadcrumb, .account-name, .account-avatar { display: none; }
  .account { gap: 2px; }
  .mobile-menu-button { display: inline-flex; }
  .workspace-body { grid-template-columns: minmax(0, 1fr); }
  .sidebar-host { display: none; }
  .mobile-sidebar-head { display: flex; align-items: center; justify-content: space-between; font-size: 13px; color: var(--muted); margin: -8px 0 14px; }
  .conversation-header { padding: 20px 20px 12px; }
  .conversation-header h1 { font-size: 18px; max-width: calc(100vw - 40px); }
}
</style>
