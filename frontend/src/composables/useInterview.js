import { ref, reactive, computed } from 'vue'

// 消息类型
// { type: 'status'|'question'|'answer'|'follow_up'|'drill_answer'|'evaluation'|'error', content, data }

const STORAGE_KEY = 'hermes_interview_session'

export function useInterview() {
  const phase = ref('idle')    // idle|connecting|question|done
  const sessionId = ref('')
  const messages = reactive([])
  const report = ref(null)
  const totalQuestions = ref(0)
  const currentQuestion = ref('')
  const currentIndex = ref(0)
  const referenceAnswers = reactive({})  // v0.23: {question_index: answer_text}
  const historyRecords = ref([])
  const jdHistory = ref([])
  const fullHistory = ref([])

  let abortController = null

  async function start(resume, jd, numQuestions, mode, category) {
    cleanup()
    messages.length = 0
    report.value = null
    sessionId.value = ''
    currentQuestion.value = ''
    phase.value = 'connecting'

    abortController = new AbortController()

    try {
      const body = { resume, jd, num_questions: numQuestions, mode: mode || 'jd', category: category || '' }
      const resp = await fetch('/api/interview/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal: abortController.signal,
      })

      if (!resp.ok) {
        const err = await resp.json().catch(() => ({ detail: '连接失败' }))
        messages.push({ type: 'error', content: err.detail || '连接失败' })
        phase.value = 'idle'
        return
      }

      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        for (const line of lines) {
          const trimmed = line.trim()
          if (!trimmed.startsWith('data: ')) continue
          try {
            const event = JSON.parse(trimmed.slice(6))
            handleEvent(event)
          } catch (e) {
            console.warn('SSE parse error:', e)
          }
        }
      }
    } catch (err) {
      if (err.name === 'AbortError') return
      messages.push({ type: 'error', content: '连接中断: ' + err.message })
    } finally {
      if (phase.value !== 'done') phase.value = 'idle'
    }
  }

  async function resume(sid) {
    cleanup()
    messages.length = 0
    report.value = null
    sessionId.value = sid
    currentQuestion.value = ''
    phase.value = 'connecting'

    abortController = new AbortController()

    try {
      const resp = await fetch(`/api/interview/resume/${sid}`, {
        signal: abortController.signal,
      })

      if (!resp.ok) {
        const err = await resp.json().catch(() => ({ detail: '恢复失败' }))
        messages.push({ type: 'error', content: err.detail || '恢复失败' })
        phase.value = 'idle'
        localStorage.removeItem(STORAGE_KEY)
        return
      }

      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        for (const line of lines) {
          const trimmed = line.trim()
          if (!trimmed.startsWith('data: ')) continue
          try {
            const event = JSON.parse(trimmed.slice(6))
            handleEvent(event)
          } catch (e) {
            console.warn('SSE parse error:', e)
          }
        }
      }
    } catch (err) {
      if (err.name === 'AbortError') return
      messages.push({ type: 'error', content: '连接中断: ' + err.message })
    } finally {
      if (phase.value !== 'done') phase.value = 'idle'
    }
  }

  function handleEvent(event) {
    switch (event.type) {
      case 'session_id':
        sessionId.value = event.session_id
        localStorage.setItem(STORAGE_KEY, event.session_id)
        break

      case 'status':
        messages.push({ type: 'status', content: event.message })
        break

      case 'intro':
        messages.push({ type: 'intro', content: event.text })
        break

      case 'question':
        currentQuestion.value = event.text
        currentIndex.value = event.index || 0
        totalQuestions.value = event.total || 0
        messages.push({ type: 'question', content: event.text })
        break

      case 'reference_answer':
        // v0.23: 存储参考答案，前端不直接展示（由 App.vue 控制显示/隐藏）
        if (event.question_index !== undefined) {
          referenceAnswers[event.question_index] = event.text
        }
        break

      case 'follow_up':
        messages.push({ type: 'follow_up', content: event.text })
        break

      case 'awaiting_answer':
        // 输入框由父组件根据 phase 控制显示
        // phase 保持 'question' 让输入框可见
        phase.value = 'question'
        break

      case 'evaluation':
        messages.push({ type: 'evaluation', data: event.data })
        break

      case 'report':
        report.value = event.data
        totalQuestions.value = event.data.qa_evaluations?.length || 0
        break

      case 'error':
        messages.push({ type: 'error', content: event.message })
        break

      case 'done':
        phase.value = 'done'
        localStorage.removeItem(STORAGE_KEY)
        refreshHistory()
        break
    }
  }

  async function submitAnswer(text) {
    if (!sessionId.value || !text.trim()) return
    const trimmed = text.trim()

    // 先推送本地消息
    messages.push({ type: 'answer', content: trimmed })

    try {
      const resp = await fetch('/api/interview/answer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId.value, answer: trimmed }),
      })
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({ detail: '提交失败' }))
        messages.push({ type: 'error', content: err.detail || '提交失败' })
      }
    } catch (err) {
      messages.push({ type: 'error', content: '提交失败: ' + err.message })
    }
  }

  function getReferenceAnswer(index) {
    return referenceAnswers[index] || null
  }

  function cleanup() {
    if (abortController) {
      abortController.abort()
      abortController = null
    }
  }

  function reset() {
    cleanup()
    messages.length = 0
    report.value = null
    sessionId.value = ''
    currentQuestion.value = ''
    phase.value = 'idle'
    totalQuestions.value = 0
    localStorage.removeItem(STORAGE_KEY)
  }

  async function stopInterview() {
    if (!sessionId.value) return
    try {
      await fetch(`/api/interview/stop/${sessionId.value}`, { method: 'POST' })
    } catch (e) {
      console.warn('停止面试失败:', e)
    }
    // 断开 SSE 连接，触发 finally 块清理状态
    cleanup()
  }

  async function checkPending() {
    try {
      const resp = await fetch('/api/interview/pending')
      if (resp.ok) {
        const list = await resp.json()
        if (list.length > 0) return list[0]  // 返回最新的
      }
    } catch (e) {
      console.warn('检查未完成面试失败:', e)
    }
    return null
  }

  async function refreshHistory() {
    try {
      const [jdResp, fullResp] = await Promise.all([
        fetch('/api/history?mode=jd'),
        fetch('/api/history?mode=full'),
      ])
      if (jdResp.ok) jdHistory.value = await jdResp.json()
      if (fullResp.ok) fullHistory.value = await fullResp.json()
      // 保留后向兼容：全量列表
      const allResp = await fetch('/api/history')
      if (allResp.ok) historyRecords.value = await allResp.json()
    } catch (e) {
      console.warn('刷新历史失败:', e)
    }
  }

  const isAwaitingAnswer = computed(() =>
    phase.value === 'question' && sessionId.value
  )

  return {
    phase,
    sessionId,
    messages,
    report,
    totalQuestions,
    currentQuestion,
    currentIndex,
    isAwaitingAnswer,
    referenceAnswers,
    getReferenceAnswer,
    historyRecords,
    jdHistory,
    fullHistory,
    refreshHistory,
    start,
    resume,
    submitAnswer,
    reset,
    stopInterview,
    checkPending,
  }
}
