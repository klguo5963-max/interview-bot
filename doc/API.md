     1|# API 接口文档（SSE 全流式版）
     2|
     3|## 基础信息
     4|
     5|- Base URL: `http://localhost:8000`
     6|- 面试流程：**SSE 流式**（一个接口走完全部流程）
     7|- 回答提交：**REST POST**（用户输入时调用）
     8|- 当前版本：v0.25
     9|
    10|## 1. 健康检查
    11|
    12|```
    13|GET /api/health
    14|```
    15|
    16|```json
    17|{"status": "ok", "version": "0.1.0"}
    18|```
    19|
    20|## 2. 开始面试（SSE 流）
    21|
    22|```
    23|POST /api/interview/start
    24|Content-Type: application/json
    25|
    26|{
    27|  "resume": "3年后端开发经验...",
    28|  "jd": "招聘中级Python后端...",
    29|  "num_questions": 10,
    30|  "style": "technical",
    31|  "difficulty": "medium",
    32|  "mode": "jd"
    33|}
    34|```
    35|
    36|### 参数说明
    37|
    38|| 字段 | 类型 | 默认 | 说明 |
    39||------|------|------|------|
    40|| resume | str | "" | 简历文本（JD模式必填） |
    41|| jd | str | "" | 岗位描述（JD模式必填） |
    42|| num_questions | int | 10 | 题量（JD 模式固定 5 题，此字段无效） |
    43|| style | str | "technical" | 面试风格 |
    44|| difficulty | str | "medium" | 难度 |
    45|| mode | str | "jd" | 面试模式：`"jd"`（岗位模拟）或 `"full"`（全维练习） |
    46|| category | str | "" | 全维练习时选中的类目名称（如"大模型输入表示"） |
    47|
    48|**返回**：`text/event-stream`，持续推送事件直到面试结束。
    49|
    50|### 事件类型
    51|
    52|#### session_id — 会话标识（第一个事件）
    53|
    54|```json
    55|{"type": "session_id", "session_id": "abc12345"}
    56|```
    57|前端保存 `session_id`，后续提交回答时需要。
    58|
    59|#### status — 状态更新
    60|
    61|```json
    62|{"type": "status", "message": "正在分析简历和岗位描述..."}
    63|```
    64|显示给用户看当前进度。
    65|
    66|#### intro — 自我介绍环节（仅 JD 模式）
    67|
    68|```json
    69|{"type": "intro", "text": "请先简单介绍一下你自己，特别是你做过哪些 AI 相关的项目？"}
    70|```
    71|JD 模式的第一个环节，用户介绍后提取项目经验。
    72|
    73|#### question — 面试题
    74|
    75|```json
    76|{"type": "question", "text": "请解释Python的GIL是什么，它对多线程有什么影响？", "index": 1, "total": 70}
    77|```
    78|展示题目后，前端应显示输入框等待用户输入。`index` 和 `total` 用于进度显示，全维模式 `total` 为类目总题数。
    79|
    80|#### awaiting_answer — 等待输入
    81|
    82|```json
    83|{"type": "awaiting_answer"}
    84|```
    85|前端收到此事件后显示输入框和发送按钮。
    86|用户输入完成后，POST 到 `/api/interview/answer`。
    87|
    88|#### follow_up — 追问（v0.14+ 每道题可追问 2-3 轮）
    89|
    90|```json
    91|{"type": "follow_up", "text": "多个线程同时等待GIL时，调度策略是怎样的？"}
    92|```
    93|之后同样会跟随 `awaiting_answer` 事件。JD 模式每道题最多 3 轮追问。
    94|
    95|#### evaluation — 单题评分
    96|
    97|```json
    98|{
    99|  "type": "evaluation",
   100|  "data": {
   101|    "score": 4,
   102|    "highlights": "准确说出了GIL的核心作用和绕过方式",
   103|    "missing_points": "未提及GIL在I/O任务中的自动释放",
   104|    "improvement": "建议补充：GIL在I/O操作时会自动释放..."
   105|  }
   106|}
   107|```
   108|本题评价结束后，下一题会自动推送。
   109|
   110|#### reference_answer — 参考答案（v0.22+）
   111|
   112|```json
   113|{
   114|  "type": "reference_answer",
   115|  "text": "GIL（全局解释器锁）是CPython中的互斥锁...",
   116|  "question_index": 1
   117|}
   118|```
   119|
   120|出题后自动生成参考答案，前端收到后「查看答案」按钮变为可用。
   121|
   122|#### report — 综合评价报告（仅 JD 模式）
   123|
   124|```json
   125|{
   126|  "type": "report",
   127|  "data": {
   128|    "overall_score": 75,
   129|    "dimensions": [
   130|      {"name": "岗位匹配度", "score": 80, "summary": "..."},
   131|      {"name": "技术深度", "score": 70, "summary": "..."},
   132|      {"name": "沟通与逻辑", "score": 78, "summary": "..."},
   133|      {"name": "抗压与临场", "score": 72, "summary": "..."}
   134|    ],
   135|    "qa_evaluations": [...],
   136|    "final_verdict": "待定",
   137|    "salary_fit": "市场薪资的 75%",
   138|    "improvement_tips": ["建议深入学习GIL底层调度机制"]
   139|  }
   140|}
   141|```
   142|全维模式不输出 report 事件。
   143|
   144|#### error — 错误信息
   145|
   146|```json
   147|{"type": "error", "message": "面试流程异常: ..."}
   148|```
出现错误时流程结束，后跟 `done` 事件。异常时也会存档保留已有回答。

常见 error 类型（v0.25）：

| 错误消息 | 原因 |
|---------|------|
| `未能从简历中提取到项目经验` | 简历无项目描述或 LLM 解析失败 |
| `未能生成面试题` | 项目分析成功但 LLM 出题失败 |
| `面试流程异常: ...` | 其他运行时异常（查看 `logs/` 排查） |
   150|
   151|#### done — 面试结束
   152|
   153|```json
   154|{"type": "done"}
   155|```
   156|前端收到后关闭输入框，展示完成状态。
   157|
   158|### 典型事件序列
   159|
   160|**JD 模式：**
   161|```
   162|session_id → status(分析) → intro → awaiting_answer
   163|  → (用户回答自我介绍) → status(出题中) → question(题1) → awaiting_answer
   164|  → (用户回答) → follow_up(追问) → awaiting_answer
   165|  → (用户回答追问) → status(评分中) → evaluation(评分)
   166|  → question(题2) → awaiting_answer → ...
   167|  → status(综合报告) → report → done
   168|```
   169|
   170|**全维模式：**
   171|```
   172|session_id → status(筛选知识点) → status(出题中) → question(题1) → awaiting_answer
   173|  → (用户回答) → evaluation(评分)
   174|  → question(题2) → ... → done
   175|```
   176|全维模式无 intro、无 follow_up、无 report，每题单独评价。
   177|
   178|## 3. 提交回答
   179|
   180|```
   181|POST /api/interview/answer
   182|Content-Type: application/json
   183|
   184|{
   185|  "session_id": "abc12345",
   186|  "answer": "GIL是全局解释器锁..."
   187|}
   188|```
   189|
   190|### 响应
   191|
   192|```json
   193|{"status": "ok"}
   194|```
   195|
   196|### 状态码
   197|
   198|| 状态码 | 说明 |
   199||--------|------|
   200|| 200 | 回答已接收，SSE 流将继续推送 |
   201|| 400 | 回答为空 |
   202|| 404 | 会话不存在或已结束 |
   203|
   204|## 4. 解析简历文件
   205|
   206|```
   207|POST /api/parse-file
   208|Content-Type: multipart/form-data
   209|```
   210|
   211|上传 PDF 或 DOCX 简历文件，返回解析后的纯文本。
   212|
   213|### 请求体
   214|
   215|`multipart/form-data`，字段名 `file`，支持 `.pdf` 和 `.docx`。
   216|
   217|### 响应
   218|
   219|```json
   220|{"text": "解析后的纯文本内容..."}
   221|```
   222|
   223|### 状态码
   224|
   225|| 状态码 | 说明 |
   226||--------|------|
   227|| 200 | 解析成功 |
   228|| 400 | 不支持的文件格式，或解析后内容为空 |
   229|| 500 | 解析过程异常 |
   230|
   231|## 5. 上传题库文件
   232|
   233|```
   234|POST /api/questions/upload
   235|Content-Type: multipart/form-data
   236|```
   237|
   238|上传 PDF / DOCX / TXT 文件，后端调用 LLM 提取其中的面试题目并合并到题库中。
   239|
   240|### 请求体
   241|
   242|`multipart/form-data`，字段名 `file`，支持 `.pdf`、`.docx`、`.txt`。
   243|
   244|### 响应
   245|
   246|```json
   247|{
   248|  "imported": 15,
   249|  "total": 156,
   250|  "message": "成功导入 15 道题目，题库现有 156 道"
   251|}
   252|```
   253|
   254|### 状态码
   255|
   256|| 状态码 | 说明 |
   257||--------|------|
   258|| 200 | 导入成功 |
   259|| 400 | 不支持的文件格式，或解析后内容为空 |
   260|| 500 | LLM 解析异常或文件处理过程异常 |
   261|
   262|## 6. 获取题库列表
   263|
   264|```
   265|GET /api/questions
   266|```
   267|
   268|返回题库中所有题目列表，按知识点分组。
   269|
   270|### 响应
   271|
   272|```json
   273|{
   274|  "total": 697,
   275|  "topics": ["Python并发", "Django", "RAG"],
   276|  "questions": [
   277|    {"id": "4b5c65ac", "question": "请解释什么是词向量...", "topic": "自然语言处理", "source": "upload", "date": "2026-05-30"}
   278|  ]
   279|}
   280|```
   281|
   282|## 7. 获取知识图谱树
   283|
   284|```
   285|GET /api/questions/tree
   286|```
   287|
   288|返回按 6 大维度 + 知识点分组的树结构，含 answer / asked / progress / depth。
   289|
   290|### 响应
   291|
   292|```json
   293|{
   294|  "dimensions": [
   295|    {
   296|      "id": "rag",
   297|      "name": "RAG与知识检索",
   298|      "icon": "📡",
   299|      "total": 113,
   300|      "covered": 5,
   301|      "progress": 4.4,
   302|      "topics": [
   303|        {
   304|          "name": "RAG",
   305|          "count": 45,
   306|          "covered": 2,
   307|          "previews": [
   308|            {"text": "什么是RAG？...", "answer": "RAG是检索增强生成...", "asked": true, "depth": 1},
   309|            {"text": "如何搭建一个RAG系统？...", "answer": "", "asked": false, "depth": 2}
   310|          ]
   311|        }
   312|      ]
   313|    }
   314|  ],
   315|  "progress": {
   316|    "total": 697,
   317|    "covered": 42,
   318|    "percent": 6.0
   319|  }
   320|}
   321|```
   322|
   323|## 8. 获取弱点画像
   324|
   325|```
   326|GET /api/profile
   327|```
   328|
   329|返回所有知识点的掌握度/弱点数据，按 weakness 降序排列，含 6 维能力评分。
   330|
   331|### 响应
   332|
   333|```json
   334|{
   335|  "total": 28,
   336|  "good_count": 10,
   337|  "medium_count": 15,
   338|  "weak_count": 3,
   339|  "recommend_focus": "建议优先训练：Python（弱点 1.35）",
   340|  "topics": [
   341|    {"topic": "Python", "weakness": 1.35, "avg_score": 4.46, "count": 19, "last_seen": "2026-06-03", "level": "medium", "level_label": "需要巩固"}
   342|  ],
   343|  "dimensions": [...]
   344|}
   345|```
   346|
   347|## 9. 获取历史面试列表
   348|
   349|```
   350|GET /api/history
   351|```
   352|
   353|返回所有已保存的面试记录摘要列表，按时间倒序排列。
   354|
   355|### 响应
   356|
   357|```json
   358|[
   359|  {
   360|    "id": "2026-06-03-1410-421968",
   361|    "date": "2026-06-03",
   362|    "jd_preview": "招聘Python后端...",
   363|    "num_questions": 10,
   364|    "overall_score": 0,
   365|    "final_verdict": ""
   366|  }
   367|]
   368|```
   369|
   370|## 10. 获取单次面试详情
   371|
   372|```
   373|GET /api/history/{id}
   374|```
   375|
   376|返回单次面试的完整记录（含问答、评价、报告）。
   377|
   378|### 响应
   379|
   380|```json
   381|{
   382|  "id": "...",
   383|  "date": "...",
   384|  "config": {"resume": "...", "jd": "...", "num_questions": 10},
   385|  "rounds": [
   386|    {
   387|      "question": {"question": "请解释GIL...", "answer": "..."},
   388|      "answer": "...",
   389|      "follow_ups": ["追问1"],
   390|      "drill_answers": ["回答1"],
   391|      "evaluation": {"score": 4, "highlights": "...", "missing_points": "...", "improvement": "..."}
   392|    }
   393|  ],
   394|  "report": {"overall_score": 85, "dimensions": [...], "final_verdict": "通过", "improvement_tips": [...]}
   395|}
   396|```
   397|
   398|## 11. 导出面试记录
   399|
   400|```
   401|GET /api/history/{id}/export?format=md
   402|```
   403|
   404|导出面试记录为 Markdown (.md) 或 Word (.docx)。
   405|
   406|| 参数 | 值 | 说明 |
   407||------|----|------|
   408|| format | md / docx | 导出格式 |
   409|
   410|### 响应
   411|
   412|文件下载（Content-Disposition: attachment）。
   413|
   414|## SSE 事件完整时序
   415|
   416|### 正常面试
   417|```
   418|JD模式：
   419|session_id → intro → awaiting_answer → status(出题) → question → awaiting_answer
   420|  → (用户回答) → follow_up → awaiting_answer → (用户回答追问) → evaluation
   421|  → question → ... → report → done
   422|
   423|全维模式：
   424|session_id → status(筛选知识点) → question → awaiting_answer
   425|  → (用户回答) → evaluation → question → ... → done
   426|```
   427|
   428|### 恢复面试（v0.16+）
   429|```text
   430|GET /api/interview/resume/{session_id}
   431|session_id → question(断点续题目) → awaiting_answer
   432|  → (用户回答) → follow_up → ... → evaluation
   433|  → ... → report(仅JD) → done
   434|```
   435|不重复 intro / 已完成的已评价的轮次。
   436|
   437|## 12. 恢复面试（v0.16+）
   438|
   439|```text
   440|GET /api/interview/resume/{session_id}
   441|```
   442|从断点恢复面试 SSE 流。从 `data/running/{session_id}.json` 加载持久化的 session 状态，跳过已完成轮次，从未完成处继续。
   443|
   444|### 响应
   445|同 `/api/interview/start` 的 SSE 流，但跳过已完成的问答轮次。
   446|
   447|### 状态码
   448|| 状态码 | 说明 |
   449||--------|------|
   450|| 200 | SSE 流开始 |
   451|| 404 | 未找到可恢复的面试会话 |
   452|
   453|## 13. 获取未完成面试列表（v0.16+）
   454|
   455|```text
   456|GET /api/interview/pending
   457|```
   458|返回 `data/running/` 中所有未过期的面试 session 列表（超过 24 小时的自动过滤）。
   459|
   460|### 响应
   461|```json
   462|[
   463|  {
   464|    "session_id": "abc12345",
   465|    "mode": "jd",
   466|    "current_index": 2,
   467|    "num_questions": 5
   468|  }
   469|]
   470|```
   471|
   472|
   473|## 14. 技术路线图（v0.21+）
   474|
   475|### 获取路线图列表
   476|
   477|```text
   478|GET /api/roadmap
   479|```
   480|
   481|返回 7 条技术演进主线，每条含节点列表和关联题数。
   482|
   483|### 获取主线完整文档
   484|
   485|```text
   486|GET /api/roadmap/{roadmap_id}/content
   487|```
   488|
   489|返回某条主线的完整 markdown 文档内容。
   490|
   491|### 获取主线关联题目
   492|
   493|```text
   494|GET /api/roadmap/{roadmap_id}/questions
   495|```
   496|
   497|返回某条主线所有节点的关联题目列表（含题目标题和答案）。
   498|
   499|### 获取知识点卡片
   500|
   501|```text
   502|GET /api/roadmap/{roadmap_id}/card/{node_name}
   503|```
   504|
   505|返回某个技术节点的知识点卡片 markdown 内容（含背景/对比表/面试要点）。
   506|
   507|## 15. 停止面试（v0.18+）
   508|
   509|```text
   510|POST /api/interview/stop/{session_id}
   511|```
   512|
   513|请求停止当前面试。设置停止信号后，SSE 流在下一轮结束时正常终止并保存存档。
   514|
   515|### 响应
   516|```json
   517|{"status": "stopping"}
   518|```
   519|
   520|## 16. 搜索题目（v0.17+）
   521|
   522|```text
   523|GET /api/questions/search?q=关键词&category=类目名
   524|```
   525|
   526|按关键词搜索题库，可按类目过滤。
   527|
   528|## 17. 类目覆盖度（v0.17+）
   529|
   530|```text
   531|GET /api/categories
   532|```
   533|
   534|返回 15 类目列表，含各类目的题数、已出题数、覆盖度百分比。
   535|
   536|```text
   537|GET /api/categories/{name}/roadmap
   538|```
   539|
   540|返回某类目的知识体系路线图文档。
   541|
---

## 15. LLM 调用配置（v0.25）

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `max_tokens` | 4096 | 全局默认输出 token 上限（从 800 调高，解决结构化 JSON 截断问题） |
| `evaluate_all max_tokens` | 4096 | 综合评价报告专用上限（覆盖全局默认值） |
| `llm_client.call()` 新增参数 | `max_tokens: int | None` | 支持逐调用覆盖，None 使用全局默认 |

LLM 调用日志：每次调用记录到 `logs/YYYY-MM-DD.jsonl`，含 prompt、raw response、parsed result、elapsed、retry count。
