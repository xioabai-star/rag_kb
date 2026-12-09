<script setup>
import { ref, nextTick, watch, onUnmounted } from 'vue'
import AppIcon from './AppIcon.vue'
import MessageText from './MessageText.vue'
import ReimbursementCard from './ReimbursementCard.vue'

const BADGES = {
  ok: '已检索知识库',
  no_info: '知识库暂无相关资料',
  chitchat: '日常交流',
  tool: '已查询业务数据',
  tool_map: '已查询地图服务',
}
const EXAMPLES = [
  { icon: 'book', title: '了解公司制度', question: '出差报销需要准备哪些材料？' },
  { icon: 'receipt', title: '查询报销记录', question: '查询我最近的报销记录' },
  { icon: 'cloud', title: '安排出行', question: '北京今天的天气怎么样？' },
]
const props = defineProps({
  messages: { type: Array, default: () => [] },
  isStreaming: Boolean,
  loading: Boolean,
  loadError: { type: String, default: '' },
  threadId: { type: String, default: '' },
  username: { type: String, default: '' },
})
const emit = defineEmits(['send', 'retry'])
const input = ref('')
const listEl = ref(null)
const inputEl = ref(null)
const nearBottom = ref(true)
const composing = ref(false)
const expandedSnippets = ref(new Set())
const copiedId = ref('')
const copyErrorId = ref('')
let copyTimer

const scrollToBottom = async () => {
  await nextTick()
  if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
  nearBottom.value = true
}
const onScroll = () => {
  const el = listEl.value
  if (el) nearBottom.value = el.scrollHeight - el.clientHeight - el.scrollTop < 100
}
const send = () => {
  const text = input.value.trim()
  if (!text || props.isStreaming || props.loading || props.loadError) return
  input.value = ''
  nearBottom.value = true
  emit('send', text)
  inputEl.value?.focus()
  scrollToBottom()
}
const onKeydown = e => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !composing.value && e.keyCode !== 229) {
    e.preventDefault()
    send()
  }
}
const useExample = async question => {
  input.value = question
  await nextTick()
  inputEl.value?.focus()
}
const copyAnswer = async message => {
  try {
    await navigator.clipboard.writeText(message.content)
    copiedId.value = message.id
    copyErrorId.value = ''
    clearTimeout(copyTimer)
    copyTimer = setTimeout(() => { copiedId.value = '' }, 2000)
  } catch { copyErrorId.value = message.id }
}
const toggleSnippet = key => {
  const next = new Set(expandedSnippets.value)
  next.has(key) ? next.delete(key) : next.add(key)
  expandedSnippets.value = next
}

watch(() => props.messages.map(m => `${m.content}${m.status}${m.error}${m.references?.length}`).join('|'), () => {
  if (nearBottom.value) scrollToBottom()
}, { flush: 'post' })
watch(() => props.threadId, () => {
  expandedSnippets.value = new Set()
  copiedId.value = ''
  copyErrorId.value = ''
  scrollToBottom()
})
watch(() => props.messages.length, length => {
  if (!length) {
    expandedSnippets.value = new Set()
    copiedId.value = ''
    copyErrorId.value = ''
    nearBottom.value = true
  }
})
onUnmounted(() => clearTimeout(copyTimer))
</script>

<template>
  <div class="chat">
    <div ref="listEl" class="chat-scroll" :aria-busy="loading" @scroll="onScroll">
      <div v-if="loading" class="history-skeleton" aria-label="正在加载历史消息"><div class="skeleton user-placeholder"></div><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton short-placeholder"></div></div>
      <section v-else-if="loadError" class="history-error" role="alert"><AppIcon name="chat" /><h2>暂时无法打开这段会话</h2><p>{{ loadError }}</p><button class="secondary-btn" @click="emit('retry')"><AppIcon name="retry" />重新加载</button></section>
      <section v-else-if="!messages.length" class="welcome">
        <div class="welcome-mark" aria-hidden="true"><AppIcon name="book" /></div>
        <p class="welcome-eyebrow">企业知识助手</p>
        <h2>今天想了解什么？</h2>
        <p class="welcome-description">从企业制度到日常流程，<br class="mobile-break" />让每个问题都有据可查。</p>
        <div class="examples" aria-label="试试这些问题">
          <button v-for="example in EXAMPLES" :key="example.title" class="example" @click="useExample(example.question)"><AppIcon :name="example.icon" /><span><strong>{{ example.title }}</strong><span>{{ example.question }}</span></span><AppIcon name="arrowRight" /></button>
        </div>
        <p class="welcome-footnote">上传企业资料，开始有来源的问答</p>
      </section>
      <div v-else class="messages">
        <article v-for="(m, i) in messages" :key="m.id || i" class="message-row" :class="m.role" :aria-label="m.role === 'user' ? '你的提问' : '助手回答'">
          <span v-if="m.role === 'user'" class="user-avatar" aria-hidden="true">{{ username.slice(0, 1).toUpperCase() || '我' }}</span>
          <span v-else class="brand-mark assistant-avatar" aria-hidden="true">知</span>
          <div class="message-body">
            <div v-if="m.role === 'assistant'" class="answer-heading"><span>知识库助手</span><span v-if="m.status && BADGES[m.status]" class="badge" :class="m.status"><AppIcon v-if="m.status === 'ok'" name="check" />{{ BADGES[m.status] }}</span></div>
            <div class="message-bubble">
              <div v-if="m.role === 'user'" class="user-content">{{ m.content }}</div>
              <ReimbursementCard v-else-if="m.reimbursementTaskId" :key="m.reimbursementTaskId" :task-id="m.reimbursementTaskId" />
              <MessageText v-else-if="m.content" :content="m.content" />
              <div v-if="m.role === 'assistant' && isStreaming && i === messages.length - 1" class="generating" role="status"><span class="typing-dots" aria-hidden="true"><i></i><i></i><i></i></span><span>{{ m.content ? '正在继续回答' : '正在整理回答' }}</span></div>
              <p v-if="m.error" class="answer-error error-note" role="alert">{{ m.error }}</p>
            </div>
            <details v-if="m.references?.length && !m.reimbursementTaskId" class="sources" open>
              <summary>引用来源 <span>· {{ m.references.length }}</span><AppIcon name="chevron" /></summary>
              <div class="source-list">
                <article v-for="(r, j) in m.references" :key="`${m.id}-${r.index}-${j}`" class="source-item">
                  <div class="source-top"><span class="source-icon" :class="{ pdf: r.filename?.toLowerCase().endsWith('.pdf') }" aria-hidden="true"><AppIcon name="file" /></span><div class="source-name"><h3>{{ r.filename }}</h3><p v-if="r.header">{{ r.header }}</p></div><span class="source-number">[{{ r.index }}]</span></div>
                  <p v-if="r.content" class="source-snippet" :class="{ expanded: expandedSnippets.has(`${m.id}-${j}`) }">{{ r.content }}</p>
                  <button v-if="r.content" class="snippet-toggle" :aria-expanded="expandedSnippets.has(`${m.id}-${j}`)" @click="toggleSnippet(`${m.id}-${j}`)">{{ expandedSnippets.has(`${m.id}-${j}`) ? '收起摘录' : '展开摘录' }}</button>
                </article>
              </div>
            </details>
            <div v-if="m.role === 'assistant' && m.content && !(isStreaming && i === messages.length - 1)" class="answer-actions"><button class="copy-button" @click="copyAnswer(m)"><AppIcon :name="copiedId === m.id ? 'check' : 'copy'" />{{ copiedId === m.id ? '已复制' : '复制回答' }}</button><span v-if="copiedId === m.id" class="sr-only" role="status">回答已复制</span><span v-if="copyErrorId === m.id" class="error-note" role="status">复制失败，请选择文字后复制。</span></div>
          </div>
        </article>
      </div>
    </div>
    <div v-if="!nearBottom && messages.length" class="jump-container"><button class="jump-button secondary-btn" @click="scrollToBottom"><AppIcon name="arrowDown" />回到最新消息</button></div>
    <div class="composer-area">
      <form class="composer" :class="{ 'is-busy': isStreaming }" @submit.prevent="send">
        <label for="question-input" class="sr-only">输入问题</label>
        <textarea id="question-input" ref="inputEl" v-model="input" rows="2" maxlength="10000" :disabled="loading || !!loadError" placeholder="输入问题，查找企业制度与流程…" aria-describedby="composer-help" @keydown="onKeydown" @compositionstart="composing = true" @compositionend="composing = false"></textarea>
        <div class="composer-bottom"><span id="composer-help">{{ isStreaming ? '正在生成回答…' : 'Enter 发送 · Shift+Enter 换行' }}</span><button class="primary-btn send-button" type="submit" :disabled="isStreaming || loading || !!loadError || !input.trim()" :aria-label="isStreaming ? '正在生成回答' : '发送问题'" :title="isStreaming ? '正在生成回答' : '发送问题'"><AppIcon name="arrowUp" /></button></div>
      </form>
      <p class="composer-caption">回答附带来源，关键事项请核对原文</p>
    </div>
  </div>
</template>

<style scoped>
.chat { flex: 1; min-height: 0; position: relative; display: flex; flex-direction: column; }
.chat-scroll { flex: 1; overflow-y: auto; overflow-x: hidden; min-height: 0; padding: 18px 38px 24px; scrollbar-gutter: stable; }
.messages { max-width: 920px; margin: 0 auto; }
.message-row { display: flex; align-items: flex-start; gap: 14px; margin-bottom: 30px; animation: arrive .22s ease both; }
.assistant-avatar { width: 38px; height: 38px; margin-top: 1px; border-radius: 10px; font-size: 21px; }
.message-body { min-width: 0; flex: 1; }
.answer-heading { display: flex; align-items: center; gap: 12px; min-height: 29px; margin-bottom: 8px; font-size: 13px; font-weight: 500; flex-wrap: wrap; }
.answer-heading .badge .icon { width: 12px; height: 12px; }
.message-bubble { padding: 19px 22px; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); font-size: 14px; }
.user { flex-direction: row-reverse; gap: 12px; margin-bottom: 31px; }
.user .message-body { flex: 0 1 auto; max-width: min(80%, 650px); }
.user-avatar { display: flex; align-items: center; justify-content: center; flex-shrink: 0; width: 32px; height: 32px; margin-top: 4px; background: #e2e9e2; color: #617466; border-radius: 50%; font-size: 12px; font-weight: 600; }
.user .message-bubble { background: var(--accent-soft); border-color: transparent; padding: 13px 18px; border-radius: 12px 12px 3px 12px; }
.user-content { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.8; }
.sources { margin-top: 9px; padding: 14px 17px; background: white; border: 1px solid var(--border); border-radius: 9px; }
.sources > summary { display: flex; align-items: center; gap: 5px; list-style: none; cursor: pointer; font-size: 12px; font-weight: 500; border-radius: 3px; }
.sources > summary::-webkit-details-marker { display: none; }
.sources > summary > span { color: var(--muted); font-variant-numeric: tabular-nums; }
.sources > summary > .icon { width: 14px; height: 14px; margin-left: auto; transition: transform .18s; }
.sources[open] > summary > .icon { transform: rotate(180deg); }
.source-list { margin-top: 12px; display: grid; gap: 8px; }
.source-item { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr); gap: 3px 18px; background: #f7f9f6; border: 1px solid #e9ede7; border-radius: 6px; padding: 10px 12px; }
.source-top { display: flex; align-items: center; gap: 10px; grid-row: span 2; }
.source-icon { display: inline-flex; align-items: center; justify-content: center; width: 27px; height: 32px; flex-shrink: 0; border-radius: 4px; color: #526f92; background: #e5ebf2; }
.source-icon .icon { width: 17px; height: 17px; }
.source-icon.pdf { color: #ae4b42; background: #f4e3de; }
.source-name { flex: 1; min-width: 0; }
.source-name h3 { font-size: 12px; font-weight: 500; line-height: 1.6; overflow-wrap: anywhere; }
.source-name p { color: var(--muted); font-size: 11px; margin-top: 3px; overflow-wrap: anywhere; }
.source-number { color: var(--accent); font-size: 12px; font-variant-numeric: tabular-nums; }
.source-snippet { font-size: 12px; color: var(--muted); line-height: 1.8; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; white-space: pre-wrap; }
.source-snippet.expanded { display: block; }
.snippet-toggle { justify-self: start; color: var(--accent); font-size: 10px; padding-block: 2px; }
.snippet-toggle:hover { text-decoration: underline; }
.answer-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-top: 10px; padding-left: 2px; }
.copy-button { display: inline-flex; align-items: center; gap: 6px; padding: 5px 2px; font-size: 11px; color: var(--muted); border-radius: 3px; }
.copy-button .icon { width: 14px; height: 14px; }
.copy-button:hover { color: var(--accent); }
.generating { display: flex; align-items: center; gap: 10px; color: var(--muted); font-size: 11px; padding: 5px 0; }
.message-text + .generating { margin-top: 10px; }
.typing-dots { display: flex; gap: 4px; }
.typing-dots i { width: 4px; height: 4px; border-radius: 50%; background: var(--accent); animation: skeleton-pulse .6s ease-in-out infinite alternate; }
.typing-dots i:nth-child(2) { animation-delay: .2s; }.typing-dots i:nth-child(3) { animation-delay: .4s; }
.answer-error { margin-top: 9px; border-left: 2px solid #d3a19a; padding: 4px 10px; }
.composer-area { width: 100%; max-width: 996px; margin: 0 auto; padding: 8px 38px 18px; flex-shrink: 0; }
.composer { padding: 15px 17px 12px; background: white; border: 1px solid #bfcfc2; border-radius: 14px; box-shadow: 0 3px 16px #263f3005; transition: border-color .2s, box-shadow .2s; }
.composer:focus-within { border-color: var(--accent); box-shadow: 0 0 0 3px #28614c0b; }
.composer textarea { display: block; width: 100%; min-height: 47px; max-height: 140px; field-sizing: content; resize: none; background: transparent; border: none; padding: 0; line-height: 1.8; font-size: 14px; }
.composer textarea::placeholder { color: #7b877e; }
.composer-bottom { display: flex; justify-content: space-between; align-items: flex-end; gap: 10px; margin-top: 4px; }
.composer-bottom > span { color: var(--muted); font-size: 10px; padding-bottom: 3px; }
.send-button { width: 38px; height: 38px; padding: 0; border-radius: 9px; flex-shrink: 0; }
.send-button .icon { width: 21px; height: 21px; }
.send-button:disabled { opacity: 1; background: #e3e9e2; border-color: #e3e9e2; color: #859387; }
.is-busy .send-button:disabled { color: var(--accent); background: var(--accent-soft); }
.composer-caption { text-align: center; margin-top: 10px; font-size: 10px; color: var(--muted); line-height: 1.5; }
.jump-container { position: absolute; bottom: 174px; left: 0; width: 100%; display: flex; justify-content: center; pointer-events: none; }
.jump-button { pointer-events: auto; font-size: 11px; border-radius: 20px; box-shadow: var(--shadow); padding: 8px 14px; }
.jump-button .icon { width: 14px; height: 14px; }
.welcome { max-width: 520px; margin: clamp(12px, 5vh, 65px) auto 28px; animation: arrive .35s ease both; }
.welcome-mark { display: flex; align-items: center; justify-content: center; width: 48px; height: 48px; background: var(--accent-soft); color: var(--accent); border-radius: 13px; margin-bottom: 23px; }
.welcome-mark .icon { width: 26px; height: 26px; }
.welcome-eyebrow { font-size: 11px; letter-spacing: 2px; color: var(--accent); margin-bottom: 11px; }
.welcome h2 { font-size: clamp(26px, 3vw, 35px); letter-spacing: -1px; line-height: 1.4; font-weight: 600; text-wrap: balance; }
.welcome-description { color: var(--muted); line-height: 1.9; margin-top: 12px; font-size: 13px; }
.examples { display: grid; margin-top: 30px; border-top: 1px solid var(--border); }
.example { display: flex; align-items: center; text-align: left; gap: 16px; padding: 16px 8px; border-bottom: 1px solid var(--border); border-radius: 3px; }
.example > .icon:first-child { color: var(--accent); width: 20px; height: 20px; }
.example > .icon:last-child { margin-left: auto; width: 16px; height: 16px; color: #8b9b8e; transition: transform .2s; }
.example > span { display: flex; flex-direction: column; gap: 5px; }
.example strong { font-size: 13px; font-weight: 500; }
.example span span { font-size: 11px; color: var(--muted); line-height: 1.6; }
.example:hover { background: #edf2eb; }.example:hover > .icon:last-child { transform: translateX(3px); color: var(--accent); }
.welcome-footnote { color: var(--muted); margin-top: 19px; font-size: 10px; }
.mobile-break { display: none; }
.history-skeleton { max-width: 800px; margin: 0 auto; }
.history-skeleton .skeleton { height: 16px; margin: 20px 0; }
.history-skeleton .user-placeholder { height: 44px; width: 60%; margin: 0 0 50px auto; }
.history-skeleton .short-placeholder { width: 65%; }
.history-error { max-width: 400px; text-align: center; padding: 65px 12px; margin: 0 auto; }
.history-error > .icon { width: 32px; height: 32px; color: var(--muted); margin-bottom: 15px; }
.history-error h2 { font-size: 18px; font-weight: 500; }.history-error p { margin: 15px 0 20px; color: var(--muted); overflow-wrap: anywhere; font-size: 12px; line-height: 1.8; }
@media (max-width: 1000px) { .chat-scroll { padding: 18px 24px 24px; } .composer-area { padding: 8px 24px 16px; } .message-row { gap: 10px; } .message-bubble { padding: 16px 18px; } .source-item { display: block; } .source-snippet { margin-top: 8px; -webkit-line-clamp: 2; } .snippet-toggle { margin-top: 5px; } }
@media (max-width: 760px) {
  .chat-scroll { padding: 12px 18px 18px; }.composer-area { padding: 8px 14px max(12px, env(safe-area-inset-bottom)); }
  .assistant-avatar { width: 29px; height: 29px; font-size: 17px; border-radius: 8px; }
  .answer-heading { gap: 7px; font-size: 12px; padding-top: 3px; }.answer-heading .badge { font-size: 9px; padding: 2px 5px; }
  .message-row { gap: 8px; margin-bottom: 24px; }.message-bubble { font-size: 13px; padding: 13px 14px; }
  .user .message-body { max-width: 85%; }.user-avatar { display: none; }
  .sources { padding: 12px 10px; }.source-item { padding: 9px; }.source-top { gap: 7px; }.source-icon { width: 23px; height: 28px; }
  .source-snippet { font-size: 11px; }.snippet-toggle { min-height: 30px; }.copy-button { min-height: 32px; }
  .composer { padding: 12px 13px 10px; border-radius: 12px; }.composer textarea { font-size: 16px; min-height: 45px; }
  .composer-caption { font-size: 9px; margin-top: 8px; }.composer-bottom > span { font-size: 9px; }
  .welcome { margin: 24px auto; max-width: 400px; }.welcome h2 { font-size: 28px; }.welcome-mark { margin-bottom: 20px; }
  .welcome-description { font-size: 12px; }.mobile-break { display: initial; }.examples { margin-top: 24px; }.example { gap: 12px; }
  .jump-container { bottom: 160px; }
}
</style>
