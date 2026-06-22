<template>
  <div class="input-area">
    <textarea
      v-model="text"
      :disabled="disabled"
      placeholder="输入你的回答…"
      rows="2"
      @keydown.enter.ctrl="send"
    ></textarea>
    <div class="btn-row">
      <button
        class="action-btn send-btn"
        :disabled="disabled || sending || !text.trim()"
        @click="send"
      >
        {{ sending ? '⏳ 发送中…' : '📤 发送' }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'

const emit = defineEmits(['submit'])
const props = defineProps(['disabled', 'sending'])
const text = ref('')

function send() {
  if (props.disabled || props.sending || !text.value.trim()) return
  emit('submit', text.value.trim())
  text.value = ''
}
</script>

<style scoped>
.input-area {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid rgba(255,255,255,0.06);
}

textarea {
  width: 100%;
  background: rgba(0,0,0,0.25);
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 8px;
  color: #e8eaed;
  font-size: 14px;
  padding: 10px 12px;
  font-family: inherit;
  resize: none;
}

textarea:focus {
  outline: none;
  border-color: rgba(79,136,255,0.4);
}

.btn-row {
  display: flex;
  gap: 8px;
}

.action-btn {
  flex: 1;
  padding: 10px 0;
  border: none;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.2s;
  text-align: center;
}

.send-btn {
  background: linear-gradient(135deg, #1e88e5, #1976d2);
  color: #fff;
}

.action-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.action-btn:hover:not(:disabled) { opacity: 0.85; }
</style>
