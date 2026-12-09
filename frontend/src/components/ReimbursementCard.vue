<script setup>
import { computed, onMounted, ref } from 'vue'
import { cancelReimbursementDraft, confirmReimbursementDraft, getReimbursementDraft, reviseReimbursementDraft } from '../api'

const props = defineProps({ taskId: { type: String, required: true } })
const task = ref(null)
const busy = ref(false)
const error = ref('')
const reloadRequired = ref(false)
const draft = computed(() => task.value?.draft)
const editable = computed(() => ['collecting_info', 'needs_review', 'awaiting_confirmation'].includes(task.value?.status))
const mode = ref('view')
const form = ref({})
const labels = {
  collecting_info: '待补充', needs_review: '待核对', awaiting_confirmation: '待确认',
  submitted: '已提交', cancelled: '已取消', failed: '处理失败',
}
const money = fen => (fen / 100).toFixed(2)
// 同一草稿版本提交后如果响应丢失，重试沿用此键，后端据此查回原单号。
let confirmationKey

function edit() {
  const d = draft.value
  form.value = { city: d.city, check_in_date: d.check_in_date || '', check_out_date: d.check_out_date || '',
    reason: d.reason || '', amounts: (d.nightly_amount_fen || []).map(money).join('，') }
  error.value = ''
  mode.value = 'edit'
}

async function changeDraft() {
  if (busy.value || reloadRequired.value || !editable.value) return
  busy.value = true
  error.value = ''
  try {
    const revision = task.value.draft_revision
    if (mode.value === 'cancel') {
      task.value = await cancelReimbursementDraft(props.taskId, revision)
    } else {
      const { amounts, ...fields } = form.value
      const parts = amounts.trim().split(/[,，、\s]+/)
      if (parts.some(p => !/^\d+(\.\d{1,2})?$/.test(p))) throw new Error('每晚填写一个金额，最多两位小数。')
      // 从用户输入的十进制文本直接拼出整数分，避免浮点数乘以 100 的舍入误差。
      const cents = parts.map(p => {
        const [yuan, fraction = ''] = p.split('.')
        return Number(yuan + fraction.padEnd(2, '0'))
      })
      if (cents.some(v => !Number.isSafeInteger(v))) throw new Error('住宿金额超出范围。')
      task.value = await reviseReimbursementDraft(props.taskId, { ...fields, nightly_amount_fen: cents, expected_revision: revision })
    }
    confirmationKey = undefined
    mode.value = 'view'
  } catch (e) {
    error.value = e.message
    if ([404, 409].includes(e.status)) reloadRequired.value = true
  } finally {
    busy.value = false
  }
}

async function load() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const current = await getReimbursementDraft(props.taskId)
    if (current.draft_revision !== task.value?.draft_revision) confirmationKey = undefined
    task.value = current
    mode.value = 'view'
    reloadRequired.value = false
  } catch (e) {
    error.value = e.message
    reloadRequired.value = true
  } finally {
    busy.value = false
  }
}

async function confirm() {
  if (busy.value || reloadRequired.value || task.value?.status !== 'awaiting_confirmation') return
  busy.value = true
  error.value = ''
  try {
    confirmationKey ??= crypto.randomUUID()
    const result = await confirmReimbursementDraft(props.taskId, task.value.draft_revision, confirmationKey)
    Object.assign(task.value, result)
    reloadRequired.value = true
    task.value = await getReimbursementDraft(props.taskId)
    reloadRequired.value = false
  } catch (e) {
    error.value = e.message
    if (e.status === 409 || e.status === 404) reloadRequired.value = true
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <section class="draft-card" aria-label="住宿报销" :aria-busy="busy">
    <header><strong>住宿报销</strong><span v-if="task" class="badge">{{ labels[task.status] || task.status }}</span></header>
    <template v-if="draft">
      <p class="total">{{ draft.city || '城市待补充' }}<span v-if="draft.nights">{{ draft.nights }} 晚</span>
        <strong v-if="draft.amount_fen != null">¥{{ money(draft.amount_fen) }}</strong></p>
      <small class="note">草稿 {{ taskId }} · 第 {{ task.draft_revision }} 版</small>
      <dl>
        <dt>住宿日期</dt><dd>{{ draft.check_in_date || '待补充' }} 至 {{ draft.check_out_date || '待补充' }}</dd>
        <dt>出差事由</dt><dd>{{ draft.reason || '待补充' }}</dd>
        <dt>每晚费用</dt><dd>{{ draft.nightly_amount_fen?.map(v => '¥' + money(v)).join('、') || '待补充' }}</dd>
        <template v-if="draft.policy_check">
          <dt>制度校验</dt><dd>每晚上限 ¥{{ money(draft.policy_check.daily_limit_fen) }} ·
            {{ draft.policy_check.within_limit ? '符合限额' : '超出 ¥' + money(draft.policy_check.excess_amount_fen) }}</dd>
        </template>
      </dl>
      <details v-if="draft.policy_reference">
        <summary>制度依据 · {{ draft.policy_reference.filename }}</summary>
        <p>{{ draft.policy_reference.header }}</p><p>{{ draft.policy_reference.content }}</p>
      </details>
      <p v-else class="note">待核对住宿费制度原文。</p>
      <div aria-live="polite" v-if="task.reimbursement_id">
        报销单号 <strong>{{ task.reimbursement_id }}</strong><span v-if="task.approval_status"> · {{ task.approval_status }}</span>
        <p v-if="task.submitted_at">提交时间 {{ task.submitted_at }}</p>
      </div>
      <form v-if="mode === 'edit' && !reloadRequired" class="editor" @submit.prevent="changeDraft">
        <label>城市<input v-model.trim="form.city" required></label>
        <label>入住日期<input type="date" v-model="form.check_in_date" required></label>
        <label>退房日期<input type="date" v-model="form.check_out_date" required></label>
        <label>每晚费用（元，用逗号分隔）<input v-model="form.amounts" required></label>
        <label>出差事由<input v-model.trim="form.reason" required></label>
        <div class="actions"><button class="primary-btn" :disabled="busy">保存并重新校验</button>
          <button type="button" class="text-btn" :disabled="busy" @click="mode = 'view'; error = ''">放弃修改</button></div>
      </form>
      <div v-else-if="mode === 'cancel' && !reloadRequired">
        <p>取消后，这张草稿将结束办理。</p>
        <div class="actions"><button class="secondary-btn" :disabled="busy" @click="changeDraft">确认取消草稿</button>
          <button class="text-btn" :disabled="busy" @click="mode = 'view'; error = ''">保留草稿</button></div>
      </div>
      <div v-else-if="!reloadRequired" class="actions">
      <button v-if="task.status === 'awaiting_confirmation'" class="primary-btn" :disabled="busy" @click="confirm">
        {{ busy ? '正在提交…' : '确认提交' }}
      </button>
      <template v-if="editable">
        <button class="secondary-btn" :disabled="busy" @click="edit">修改草稿</button>
        <button class="text-btn" :disabled="busy" @click="mode = 'cancel'; error = ''">取消草稿</button>
      </template>
      <button v-if="task.status === 'submitted'" class="text-btn" :disabled="busy" @click="load">刷新审批状态</button>
      </div>
    </template>
    <p v-else-if="busy" role="status">正在读取草稿…</p>
    <p v-if="error" class="error-note" role="alert">{{ error }}</p>
    <button v-if="reloadRequired" class="secondary-btn" :disabled="busy" @click="load">重新读取草稿</button>
  </section>
</template>

<style scoped>
.draft-card { display: grid; gap: 12px; padding: 16px; border: 1px solid var(--border); border-radius: 12px; max-width: 36rem; }
header, .total { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.total strong { font-size: 1.35rem; }
p, dl, dd { margin: 0; }
dl { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 6px 16px; }
dt, .note { color: var(--muted); }
dd, details { overflow-wrap: anywhere; }
summary { color: var(--accent); cursor: pointer; }
details p { margin-top: 6px; white-space: pre-wrap; }
button { justify-self: start; }
.actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.editor, .editor label { display: grid; gap: 6px; }
.editor { gap: 10px; }
.editor input { min-width: 0; padding: 8px; border: 1px solid var(--border); border-radius: 6px; font: inherit; }
small { overflow-wrap: anywhere; }
</style>
