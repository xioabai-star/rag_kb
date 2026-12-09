<script setup>
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  sessions: { type: Array, default: () => [] },
  activeThreadId: { type: String, default: '' },
  loading: Boolean,
  error: { type: String, default: '' },
  disabled: Boolean,
})
const emit = defineEmits(['select', 'delete', 'retry'])
const groups = computed(() => {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const yesterday = new Date(today)
  yesterday.setDate(yesterday.getDate() - 1)
  const result = [{ title: '今天', items: [] }, { title: '昨天', items: [] }, { title: '更早', items: [] }]
  for (const session of props.sessions) {
    const date = new Date(session.updated_at)
    result[date >= today ? 0 : date >= yesterday ? 1 : 2].items.push(session)
  }
  return result.filter(group => group.items.length)
})
</script>

<template>
  <section class="sessions-panel" aria-label="最近会话" :aria-busy="loading">
    <h2>最近会话</h2>
    <div class="session-scroll">
      <div v-if="loading && !sessions.length" class="session-skeleton" aria-label="正在加载会话"><div v-for="i in 3" :key="i" class="skeleton"></div></div>
      <div v-if="error" class="session-error" role="alert"><p class="error-note">{{ error }}</p><button class="text-btn" @click="emit('retry')">重新加载</button></div>
      <section v-for="group in groups" :key="group.title" class="session-group" :aria-label="group.title">
        <h3><AppIcon name="chevron" />{{ group.title }}</h3>
        <div v-for="s in group.items" :key="s.thread_id" class="session-item" :class="{ active: s.thread_id === activeThreadId }">
          <button class="session-select" :disabled="disabled" :aria-current="s.thread_id === activeThreadId ? 'page' : undefined" :title="s.title" @click="emit('select', s.thread_id)"><AppIcon name="chat" /><span>{{ s.title || '新的会话' }}</span></button>
          <button class="icon-btn delete-session" :disabled="disabled" :aria-label="`删除会话：${s.title}`" title="删除会话" @click="emit('delete', s)"><AppIcon name="trash" /></button>
        </div>
      </section>
      <div v-if="!sessions.length && !loading && !error" class="session-empty"><AppIcon name="chat" /><p>你的会话会保存在这里</p><span>新建会话，开始第一个问题</span></div>
    </div>
  </section>
</template>

<style scoped>
.sessions-panel { flex: 1; min-height: 100px; display: flex; flex-direction: column; padding-top: 21px; }
h2 { padding: 0 27px 12px; font-size: 12px; font-weight: 500; color: var(--muted); }
.session-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 0 12px 20px; }
.session-group { margin-bottom: 15px; }
h3 { display: flex; align-items: center; gap: 8px; padding: 10px 12px; font-size: 11px; font-weight: 400; color: var(--muted); }
h3 .icon { width: 13px; height: 13px; }
.session-item { display: flex; align-items: center; border-radius: 7px; margin-bottom: 3px; }
.session-item:hover, .session-item:focus-within { background: #e8ede6; }
.session-item.active { background: #dfeae1; color: var(--accent); }
.session-select { display: flex; align-items: center; gap: 12px; text-align: left; padding: 12px; min-width: 0; flex: 1; font-size: 13px; border-radius: 7px; }
.session-select .icon { width: 16px; height: 16px; }
.session-select span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.active .session-select { font-weight: 500; }
.delete-session { width: 28px; height: 28px; margin-right: 4px; opacity: 0; }
.delete-session .icon { width: 14px; height: 14px; }
.session-item:hover .delete-session, .session-item:focus-within .delete-session { opacity: 1; }
.delete-session:hover:not(:disabled) { color: var(--danger); background: var(--danger-soft); }
.session-empty { padding: 28px 10px; color: var(--muted); text-align: center; font-size: 12px; line-height: 1.8; }
.session-empty .icon { color: #a0afa2; margin-bottom: 8px; width: 26px; height: 26px; }
.session-empty span { font-size: 11px; }
.session-skeleton { padding: 10px 12px; }
.session-skeleton .skeleton { height: 14px; margin: 17px 0 27px; }
.session-skeleton .skeleton:nth-child(2) { width: 75%; }
.session-error { margin: 8px 12px 16px; font-size: 12px; }
@media (hover: none) { .delete-session { opacity: 1; } }
@media (max-width: 760px) { .delete-session { opacity: 1; width: 36px; height: 36px; } .session-select { padding-block: 14px; } }
</style>
