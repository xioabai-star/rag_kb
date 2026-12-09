<script setup>
import { computed, defineComponent, h } from 'vue'

const props = defineProps({ content: { type: String, default: '' } })

// 只生成受控的 Vue 文本节点，支持回答中常见的排版格式。
const InlineText = defineComponent({
  props: { text: { type: String, default: '' } },
  setup: props => () => props.text.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`|\[\d+\])/g).map(part => {
    if (part.startsWith('**') && part.endsWith('**')) return h('strong', part.slice(2, -2))
    if (part.startsWith('`') && part.endsWith('`')) return h('code', part.slice(1, -1))
    if (/^\[\d+\]$/.test(part)) return h('span', { class: 'citation' }, part)
    return part
  }),
})

const blocks = computed(() => {
  const lines = props.content.replace(/\r\n/g, '\n').split('\n')
  const result = []
  const listMatch = line => line.match(/^\s*(?:(\d+)[.)、]|([-*+]))\s+(.+)$/)
  const tableCells = line => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => cell.trim())
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) { i++; continue }
    if (/^\s*```/.test(line)) {
      const code = []
      i++
      while (i < lines.length && !/^\s*```/.test(lines[i])) code.push(lines[i++])
      if (i < lines.length) i++
      result.push({ type: 'code', text: code.join('\n') })
      continue
    }
    const heading = line.match(/^#{1,6}\s+(.+)$/)
    if (heading) { result.push({ type: 'heading', text: heading[1] }); i++; continue }
    if (line.includes('|') && i + 1 < lines.length && /^\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?$/.test(lines[i + 1].trim())) {
      const header = tableCells(line)
      const rows = []
      i += 2
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) rows.push(tableCells(lines[i++]))
      result.push({ type: 'table', header, rows })
      continue
    }
    const list = listMatch(line)
    if (list) {
      const ordered = !!list[1]
      const items = []
      let next
      while (i < lines.length && (next = listMatch(lines[i])) && !!next[1] === ordered) { items.push(next[3]); i++ }
      result.push({ type: ordered ? 'ol' : 'ul', start: Number(list[1] || 1), items })
      continue
    }
    result.push({ type: 'paragraph', text: line })
    i++
  }
  return result
})
</script>

<template>
  <div class="message-text">
    <template v-for="(block, i) in blocks" :key="i">
      <h3 v-if="block.type === 'heading'"><InlineText :text="block.text" /></h3>
      <pre v-else-if="block.type === 'code'"><code>{{ block.text }}</code></pre>
      <div v-else-if="block.type === 'table'" class="table-scroll" role="region" aria-label="回答中的表格" tabindex="0"><table><thead><tr><th v-for="(cell, j) in block.header" :key="j" scope="col"><InlineText :text="cell" /></th></tr></thead><tbody><tr v-for="(row, j) in block.rows" :key="j"><td v-for="(cell, k) in row" :key="k"><InlineText :text="cell" /></td></tr></tbody></table></div>
      <component :is="block.type" v-else-if="block.type === 'ol' || block.type === 'ul'" :start="block.type === 'ol' ? block.start : undefined"><li v-for="(item, j) in block.items" :key="j"><InlineText :text="item" /></li></component>
      <p v-else><InlineText :text="block.text" /></p>
    </template>
  </div>
</template>

<style scoped>
.message-text { overflow-wrap: anywhere; line-height: 1.9; }
p + p { margin-top: 8px; }
h3 { font-size: 15px; font-weight: 600; margin: 18px 0 7px; }
h3:first-child { margin-top: 0; }
ul, ol { padding-left: 1.6em; margin: 12px 0; }
li { padding-left: 2px; margin: 4px 0; }
pre { overflow: auto; margin: 12px 0; padding: 15px; border-radius: 7px; background: #f0f3ef; font-size: 12px; line-height: 1.8; }
:deep(code) { font-family: Consolas, 'SFMono-Regular', monospace; font-size: .9em; background: #f0f3ef; padding: 2px 4px; border-radius: 3px; }
pre code { background: none; padding: 0; }
:deep(strong) { font-weight: 600; }
:deep(.citation) { color: var(--accent); font-size: .88em; padding-inline: 2px; font-variant-numeric: tabular-nums; }
.table-scroll { overflow-x: auto; margin: 12px 0; }
table { border-collapse: collapse; width: 100%; min-width: 280px; font-size: 13px; }
th, td { padding: 8px 12px; text-align: left; border: 1px solid var(--border); }
th { background: var(--sidebar); font-weight: 500; }
</style>
