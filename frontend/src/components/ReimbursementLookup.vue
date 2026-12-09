<script setup>
import { ref } from 'vue'
import { getReimbursementClaim, getReimbursementDraft } from '../api'

const kind = ref('claim')
const number = ref('')
const result = ref(null)
const error = ref('')
const loading = ref(false)
const states = { collecting_info: '待补充', needs_review: '待核对', awaiting_confirmation: '待确认',
  submitted: '已提交', cancelled: '已取消', failed: '处理失败' }

function reset() {
  result.value = null
  error.value = ''
}

async function search() {
  if (loading.value) return
  loading.value = true
  reset()
  try {
    if (kind.value === 'claim') {
      const claim = await getReimbursementClaim(number.value)
      result.value = { label: '报销单 ' + claim.reimbursement_id, amount: claim.amount,
        status: claim.approval_status, time: claim.submitted_at }
    } else {
      const task = await getReimbursementDraft(number.value)
      result.value = { label: (task.draft.city || '') + '住宿报销', amount: task.draft.amount_fen == null ? null : task.draft.amount_fen / 100,
        status: [states[task.status], task.approval_status].filter(Boolean).join(' · '),
        time: task.submitted_at, claimId: task.reimbursement_id }
    }
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <details class="lookup">
    <summary>查询报销状态</summary>
    <form @submit.prevent="search">
      <select aria-label="编号类型" v-model="kind" :disabled="loading" @change="number = ''; reset()">
        <option value="claim">报销单号</option><option value="draft">草稿编号</option>
      </select>
      <input aria-label="查询编号" v-model.trim="number" required :disabled="loading"
        :placeholder="kind === 'claim' ? '输入报销单号' : '输入草稿编号'"
        :pattern="kind === 'claim' ? '[1-9][0-9]*' : undefined" @input="reset">
      <button class="secondary-btn" :disabled="loading">{{ loading ? '查询中…' : '查询' }}</button>
    </form>
    <div v-if="result" aria-live="polite">
      <strong>{{ result.label }}<template v-if="result.amount != null"> · ¥{{ result.amount.toFixed(2) }}</template></strong><p>{{ result.status }}</p>
      <p v-if="result.claimId">报销单号 {{ result.claimId }}</p>
      <p v-if="result.time">提交时间 {{ result.time }}</p>
    </div>
    <p v-if="error" class="error-note" role="alert">{{ error }}</p>
  </details>
</template>

<style scoped>
.lookup { padding: 12px 16px; border-top: 1px solid var(--border); font-size: 14px; }
summary { cursor: pointer; font-weight: 600; }
form { display: grid; grid-template-columns: 1fr auto; gap: 6px; margin: 10px 0; }
select { grid-column: 1 / -1; }
select, input { min-width: 0; border: 1px solid var(--border); border-radius: 6px; padding: 7px; font: inherit; }
p { margin: 4px 0; }
</style>
