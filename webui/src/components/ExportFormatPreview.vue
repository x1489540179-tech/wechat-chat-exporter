<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = defineProps<{ formats: string[] }>()
const active = ref('html')
watch(() => props.formats, (formats) => {
  if (formats.length && !formats.includes(active.value)) active.value = formats[0]
}, { immediate: true, deep: true })
const options = computed(() => props.formats.filter(f => ['html', 'txt', 'json', 'csv'].includes(f)))
const samples: Record<string, string> = {
  txt: '小林 聊天记录（示例）\n\n[2026-06-01 09:30:00] 我: 周末见！\n[2026-06-01 09:31:00] 小林: （图片）',
  json: '{\n  "chat": "小林",\n  "messages": [\n    { "time": "2026-06-01 09:30:00",\n      "sender": "我", "text": "周末见！" }\n  ]\n}',
  csv: '时间,发送者,类型,内容,媒体\n2026-06-01 09:30:00,我,文本,周末见！,\n2026-06-01 09:31:00,小林,图片,（图片）,images/示例.jpg',
}
</script>

<template>
  <div class="format-preview">
    <div class="preview-header"><strong>导出效果预览</strong><span>使用虚构示例，不读取聊天内容</span></div>
    <div v-if="options.length" class="preview-tabs" role="group" aria-label="选择预览格式">
      <button v-for="format in options" :key="format" type="button"
              :class="{ selected: active === format }" :aria-pressed="active === format"
              @click="active = format">{{ format.toUpperCase() }}</button>
    </div>
    <div v-if="!options.length" class="preview-empty">请先选择至少一种导出格式。</div>
    <div v-else-if="active === 'html'" class="preview-chat">
      <div class="sample-heading">小林 · 聊天记录 <span>2026-06-01</span></div>
      <div class="sample-row own"><small>我 · 09:30</small><div>周末见！</div></div>
      <div class="sample-row"><small>小林 · 09:31</small><div>图片 / 表情将在此显示</div></div>
      <div class="sample-pagination">上一日　 ·　选择日期　 ·　下一日</div>
    </div>
    <pre v-else>{{ samples[active] }}</pre>
    <p>示意展示格式；实际内容、日期和媒体以导出结果为准。</p>
  </div>
</template>

<style scoped>
.format-preview { border: 1px solid #dce8e2; border-radius: 14px; padding: 18px; margin-top: 16px; background: #fbfdfc; }
.preview-header { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; color: #24463a; }
.preview-header span, .format-preview p { color: #637970; font-size: 12px; }
.preview-tabs { display: flex; gap: 8px; flex-wrap: wrap; margin: 12px 0; }
.preview-tabs button { border: 1px solid #cfdfd6; background: #fff; color: #466358; padding: 5px 11px; border-radius: 7px; cursor: pointer; }
.preview-tabs button.selected { color: #116c48; border-color: #5eb98a; background: #e9f7ee; }
.preview-tabs button:focus-visible { outline: 3px solid #65bb91; }
.preview-chat { background: #eef4f1; border-radius: 10px; padding: 14px; }
.sample-heading { color: #35594a; font-size: 13px; font-weight: 600; border-bottom: 1px solid #d9e5df; padding-bottom: 10px; }
.sample-heading span { float: right; color: #6c8278; font-weight: 400; }
.sample-row { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; margin-top: 12px; }
.sample-row.own { align-items: flex-end; }
.sample-row small { color: #6f857c; }
.sample-row div { background: white; border-radius: 9px; padding: 7px 10px; font-size: 13px; }
.sample-row.own div { background: #cff0da; }
.sample-pagination { text-align: center; color: #4b7561; font-size: 12px; margin-top: 14px; }
pre { margin: 0; padding: 12px; border-radius: 9px; overflow: auto; background: #eef4f1; color: #294a3c; font: 12px/1.6 Consolas, monospace; white-space: pre-wrap; }
.preview-empty { margin-top: 12px; color: #637970; }
html.dark .format-preview { background: #20352a; border-color: #385245; }
html.dark .preview-header, html.dark .format-preview strong { color: #deeee4; }
html.dark .preview-header span, html.dark .format-preview p, html.dark .preview-empty { color: #a6bcaf; }
html.dark .preview-tabs button { background: #20352a; color: #d4e7da; border-color: #557064; }
html.dark .preview-tabs button.selected { background: #315b42; color: #e7ffed; }
html.dark .preview-chat, html.dark pre { background: #172a20; color: #d9eadf; }
html.dark .sample-heading, html.dark .sample-heading span, html.dark .sample-row small, html.dark .sample-pagination { color: #bed7c8; }
html.dark .sample-row div { background: #375247; color: #f0fff5; }
html.dark .sample-row.own div { background: #26734a; }
</style>
