<template>
  <div class="bank">
    <div class="bank-header">
      <h2>📚 题库</h2>
      <div class="bank-actions">
        <button class="btn-small" @click="triggerUpload">📤 上传文件</button>
        <input
          ref="fileInput"
          type="file"
          accept=".pdf,.docx,.txt"
          style="display:none"
          @change="handleUpload"
        />
      </div>
    </div>

    <div v-if="uploading" class="upload-status">⏳ 上传中...</div>
    <div v-if="uploadMsg" class="upload-status" :class="uploadOk ? 'ok' : 'err'">{{ uploadMsg }}</div>

    <!-- 筛选 -->
    <div class="filter-bar">
      <input v-model="filter" placeholder="搜索知识点..." class="filter-input" />
      <span class="count">{{ filtered.length }} 题</span>
    </div>

    <!-- 列表 -->
    <div v-if="filtered.length === 0" class="empty">题库为空，面几场或上传题目文件</div>
    <div v-for="q in filtered" :key="q.id" class="q-item">
      <div class="q-text">{{ q.question }}</div>
      <div class="q-meta">
        <span class="q-topic" v-if="q.topic">{{ q.topic }}</span>
        <span class="q-source">{{ q.source === 'upload' ? '手动上传' : '面试记录' }}</span>
        <span class="q-date">{{ q.date }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'

const questions = ref([])
const filter = ref('')
const fileInput = ref(null)
const uploading = ref(false)
const uploadMsg = ref('')
const uploadOk = ref(false)

const filtered = computed(() => {
  if (!filter.value) return questions.value
  const kw = filter.value.toLowerCase()
  return questions.value.filter(q =>
    (q.topic || '').toLowerCase().includes(kw) ||
    q.question.toLowerCase().includes(kw)
  )
})

onMounted(() => refresh())

async function refresh() {
  try {
    const resp = await fetch('/api/questions')
    if (resp.ok) {
      const data = await resp.json()
      questions.value = data.questions || []
    }
  } catch (e) { console.warn(e) }
}

function triggerUpload() { fileInput.value?.click() }

async function handleUpload(e) {
  const file = e.target.files?.[0]
  if (!file) return
  uploading.value = true
  uploadMsg.value = ''
  try {
    const form = new FormData()
    form.append('file', file)
    const resp = await fetch('/api/questions/upload', { method: 'POST', body: form })
    const data = await resp.json()
    if (resp.ok) {
      uploadMsg.value = `✅ ${data.message}`
      uploadOk.value = true
      refresh()
    } else {
      uploadMsg.value = `❌ ${data.detail || '上传失败'}`
      uploadOk.value = false
    }
  } catch (err) {
    uploadMsg.value = `❌ 上传失败: ${err.message}`
    uploadOk.value = false
  } finally {
    uploading.value = false
    e.target.value = ''
  }
}
</script>

<style scoped>
.bank { display: flex; flex-direction: column; gap: 12px; }

.bank-header {
  display: flex; justify-content: space-between; align-items: center;
}

.bank-header h2 { font-size: 16px; color: #e8eaed; }

.bank-actions { display: flex; gap: 8px; }

.btn-small {
  padding: 6px 14px;
  border: 1px solid rgba(79,136,255,0.3);
  border-radius: 6px;
  background: rgba(79,136,255,0.06);
  color: #6b9aff;
  font-size: 13px;
  cursor: pointer;
}

.upload-status { font-size: 13px; padding: 6px 10px; border-radius: 6px; background: rgba(255,255,255,0.03); }
.upload-status.ok { color: #81c784; }
.upload-status.err { color: #e57373; }

.filter-bar { display: flex; gap: 8px; align-items: center; }

.filter-input {
  flex: 1;
  background: rgba(0,0,0,0.25);
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 6px;
  color: #e8eaed;
  font-size: 13px;
  padding: 8px 10px;
  font-family: inherit;
}

.count { font-size: 12px; color: #5a6068; white-space: nowrap; }

.empty { font-size: 13px; color: #5a6068; padding: 20px 0; text-align: center; }

.q-item {
  background: rgba(10,14,28,0.3);
  border: 1px solid rgba(255,255,255,0.04);
  border-radius: 8px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.q-text { font-size: 14px; line-height: 1.5; }

.q-meta { display: flex; gap: 8px; font-size: 11px; color: #5a6068; }
.q-topic { color: #6b9aff; }
</style>
