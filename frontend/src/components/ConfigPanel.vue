<template>
  <div class="config">
    <!-- 模式切换 -->
    <div class="mode-switch">
      <label class="mode-label">面试模式</label>
      <div class="mode-options">
        <label class="mode-option" :class="{ active: mode === 'jd' }">
          <input type="radio" v-model="mode" value="jd" />
          <span class="mode-icon">📋</span>
          <div class="mode-text">
            <span class="mode-name">岗位模拟</span>
            <span class="mode-desc">按项目深挖，模拟真实面试</span>
          </div>
        </label>
        <label class="mode-option" :class="{ active: mode === 'full' }">
          <input type="radio" v-model="mode" value="full" />
          <span class="mode-icon">🎯</span>
          <div class="mode-text">
            <span class="mode-name">全维练习</span>
            <span class="mode-desc">按类目刷题，不限题数</span>
          </div>
        </label>
      </div>
    </div>

    <!-- 岗位模拟：简历 + JD -->
    <template v-if="mode === 'jd'">
      <div class="field">
        <label>📝 简历</label>
        <div class="upload-row">
          <button class="upload-btn" :disabled="uploading" @click="triggerUpload">
            {{ uploading ? '⏳ 解析中…' : '📄 上传简历文件' }}
          </button>
          <span class="upload-hint">支持 PDF / DOCX</span>
          <input
            ref="fileInput"
            type="file"
            accept=".pdf,.docx"
            style="display:none"
            @change="handleFile"
          />
        </div>
        <textarea
          v-model="resume"
          placeholder="粘贴你的简历文本，或上传文件自动填充..."
          rows="4"
        ></textarea>
      </div>

      <div class="field">
        <label>📋 岗位描述</label>
        <textarea
          v-model="jd"
          placeholder="粘贴目标岗位的 JD..."
          rows="4"
        ></textarea>
      </div>
    </template>

    <!-- 全维练习：类目选择 -->
    <div v-if="mode === 'full'" class="field">
      <label>📂 选择类目</label>
      <select v-model="selectedCategory" class="category-select">
        <option value="" disabled>请选择类目</option>
        <option v-for="cat in categories" :key="cat.id" :value="cat.name">
          {{ cat.icon }} {{ cat.name }}（{{ cat.total }}题）
        </option>
      </select>
      <div class="field-hint" v-if="selectedCategory">
        将练习「{{ selectedCategory }}」类目下的所有题目，可随时停止
      </div>
    </div>

    <div class="row">
      <button class="btn" :class="{ 'btn-full': true }" :disabled="!canStart || loading" @click="emitStart">
        {{ loading ? '⏳ 准备中…' : (mode === 'full' ? '🎯 开始练习' : '🎯 开始面试') }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'

const emit = defineEmits(['start'])
const props = defineProps(['loading'])

const mode = ref('full')
const resume = ref('3年Python后端开发，熟悉Django、FastAPI、Redis、PostgreSQL')
const jd = ref('招聘中级Python后端开发工程师，要求熟悉Python并发编程、Django ORM优化、RESTful API设计、Redis缓存策略')
const uploading = ref(false)
const fileInput = ref(null)
const categories = ref([])
const selectedCategory = ref('')

onMounted(async () => {
  try {
    const resp = await fetch('/api/categories')
    if (resp.ok) categories.value = await resp.json()
  } catch (e) {
    console.warn('加载类目失败:', e)
  }
})

const canStart = computed(() => {
  if (mode.value === 'full') return !!selectedCategory.value
  return resume.value.trim() && jd.value.trim()
})

function triggerUpload() {
  fileInput.value?.click()
}

async function handleFile(e) {
  const file = e.target.files?.[0]
  if (!file) return

  uploading.value = true
  try {
    const form = new FormData()
    form.append('file', file)
    const resp = await fetch('/api/parse-file', { method: 'POST', body: form })
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: '解析失败' }))
      alert(err.detail || '解析失败')
      return
    }
    const data = await resp.json()
    resume.value = data.text
  } catch (err) {
    alert('上传失败: ' + err.message)
  } finally {
    uploading.value = false
    e.target.value = ''
  }
}

function emitStart() {
  if (!canStart.value || props.loading) return
  emit('start', {
    mode: mode.value,
    resume: resume.value,
    jd: jd.value,
    category: mode.value === 'full' ? selectedCategory.value : '',
  })
}
</script>

<style scoped>
.config {
  display: flex;
  flex-direction: column;
  gap: 12px;
  background: rgba(10,14,28,0.5);
  border: 1px solid rgba(255,255,255,0.04);
  border-radius: 10px;
  padding: 16px;
}

.mode-switch { display: flex; flex-direction: column; gap: 6px; }
.mode-label { font-size: 13px; font-weight: 600; color: #9aa0a8; }
.mode-options { display: flex; gap: 8px; }
.mode-option {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 8px;
  background: rgba(10,14,28,0.3);
  cursor: pointer;
  transition: all 0.15s;
}
.mode-option:hover { border-color: rgba(79,136,255,0.2); }
.mode-option.active {
  border-color: rgba(79,136,255,0.4);
  background: rgba(79,136,255,0.06);
}
.mode-option input { display: none; }
.mode-icon { font-size: 20px; }
.mode-text { display: flex; flex-direction: column; gap: 1px; }
.mode-name { font-size: 13px; font-weight: 600; color: #e8eaed; }
.mode-desc { font-size: 11px; color: #5a6068; }

.field { display: flex; flex-direction: column; gap: 4px; }
.field label { font-size: 13px; font-weight: 600; color: #9aa0a8; }

.upload-row { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.upload-btn {
  padding: 6px 14px;
  border: 1px dashed rgba(79,136,255,0.3);
  border-radius: 6px;
  background: rgba(79,136,255,0.06);
  color: #6b9aff;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}
.upload-btn:hover { background: rgba(79,136,255,0.12); }
.upload-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.upload-hint { font-size: 11px; color: #5a6068; }

textarea {
  background: rgba(0,0,0,0.25);
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 6px;
  color: #e8eaed;
  font-size: 14px;
  padding: 10px 12px;
  font-family: inherit;
  resize: vertical;
}
textarea:focus {
  outline: none;
  border-color: rgba(79,136,255,0.4);
}

.category-select {
  background: rgba(0,0,0,0.25);
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 6px;
  color: #e8eaed;
  font-size: 14px;
  padding: 10px 12px;
  cursor: pointer;
}
.category-select:focus {
  outline: none;
  border-color: rgba(79,136,255,0.4);
}
.category-select option {
  background: #0a0e1c;
  color: #e8eaed;
}

.field-hint {
  font-size: 11px;
  color: #5a6068;
}

.row { display: flex; align-items: flex-end; gap: 12px; }
.btn-full { width: 100%; justify-content: center; }
</style>
