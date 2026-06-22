# 项目规划 — AI 面试助手 v0.21
> 版本：v0.21（知识图谱 × 技术路线图集成）
> 状态：📋 规划完成，待用户确认

---

## 第一面

- **用户**：正在备考 AI 大模型面试的学习者
- **场景**：想按技术演进路线系统学习，不是零散刷题
- **输入**：7 条技术路线图文档 + 245 道题关联映射 + 5 张知识点卡片
- **输出**：前端知识图谱中嵌入技术演进时间线，点击节点可看详情+关联题目
- **约束**：
  - 不改现有 SSE 流程和存档逻辑
  - 不改 existing 类目体系和覆盖度逻辑
  - 不改 sidebar 整体布局（加一个按钮可以）

---

## 可行性评估

| 改动 | 涉及文件 | 风险 |
|------|---------|------|
| 后端：新的 `/api/roadmap` 端点 | `api/app.py` | 🟢 新路由 |
| 后端：`/api/roadmap/{node}` 知识点卡片 | `api/app.py` | 🟢 新路由 |
| 前端：RoadmapView 组件 | `RoadmapView.vue` | 🟢 新组件 |
| 前端：sidebar 加按钮 | `App.vue` | 🟢 模板+CSS |
| 前端：知识图谱改造 | `KnowledgeMap.vue` | 🟡 中等改动 |

全部 🟢-🟡，可合为一个版本。

---

## 任务清单

### 通路层

#### 任务 1：后端 `/api/roadmap` 端点

**当前代码状态：**
`api/app.py` 有 `/api/categories`、`/api/history` 等端点，但没有路线图 API。

**改动方案：**
新增两个端点：

① `GET /api/roadmap` — 返回 7 条主线及其技术节点列表
```python
@app.get("/api/roadmap")
async def list_roadmaps():
    \"\"\"返回技术路线图列表，每条主线包含技术节点和题数\"\"\"
    import json
    tags = json.load(open("data/question_tags.json"))
    result = []
    for rname, nodes in tags.items():
        entry = {"id": rname, "name": ROADMAP_NAMES.get(rname, rname), "nodes": []}
        for nname, ninfo in nodes.items():
            entry["nodes"].append({
                "name": nname,
                "question_count": len(ninfo.get("qids", [])),
                "timeline": ninfo.get("timeline", ""),
            })
        entry["total_questions"] = sum(n["question_count"] for n in entry["nodes"])
        result.append(entry)
    return result
```

② `GET /api/roadmap/{roadmap_id}` — 返回某条主线的完整信息（含关联题目）
```python
@app.get("/api/roadmap/{roadmap_id}")
async def get_roadmap(roadmap_id: str):
    ...
```

**完成标准：** `curl /api/roadmap` 返回 7 条主线，每条含节点和题数

#### 任务 2：前端 RoadmapView 组件

**当前代码状态：**
没有路线图相关组件。

**改动方案：**
新建 `frontend/src/components/RoadmapView.vue`，展示技术路线图：
- 顶部：主线名称 + 总题数
- 主体：技术节点按时间线排列（时间线 + 卡片）
- 每个卡片显示：技术名、年份、关联题数
- 点击卡片展开详情（背景/核心思想/对比表/面试要点）
- 底部：关联题目列表

**组件接口：**
| Props | 类型 | 说明 |
|-------|------|------|
| — | — | 组件自行 fetch /api/roadmap |

**完成标准：** 加载后显示 7 条主线卡片列表，点击主线展开技术节点时间线

#### 任务 3：sidebar 加「技术路线图」按钮

**当前代码状态：**
```html
<button class="sidebar-btn" @click="toggleMap">🧠 知识图谱</button>
```

**改动方案：**
```html
<button class="sidebar-btn" :class="{ active: viewingMap }" @click="toggleMap">🧠 知识图谱</button>
<button class="sidebar-btn" :class="{ active: viewingRoadmap }" @click="toggleRoadmap">🗺️ 技术路线图</button>
```

App.vue 新增 `viewingRoadmap` ref 和 `toggleRoadmap()` 函数，条件渲染 `RoadmapView` 组件。

**完成标准：** sidebar 出现「技术路线图」按钮，点击显示路线图视图

### 边界与稳定层

#### 任务 4：知识点卡片 API + 前端展示

**改动方案：**
① 新增 `GET /api/roadmap/{roadmap_id}/{node_name}` 返回卡片 Markdown 内容
② RoadmapView 中点击技术节点，右侧/弹窗显示卡片内容

**完成标准：** 点击技术节点后显示完整知识点卡片（含对比表、面试要点）

---

## 层间依赖

```
任务 1（API） ← 无依赖
任务 2（组件） ← 依赖任务 1
任务 3（按钮） ← 依赖任务 2
任务 4（卡片） ← 依赖任务 1
```

## 组件接口表

| 组件 | Props | Emits | 说明 |
|------|-------|-------|------|
| `RoadmapView` | — | — | fetch /api/roadmap 自行渲染 |
| `App.vue` | — | — | 管理 sidebar 按钮和视图切换 |

## 验证清单

### 后端验证
| # | 命令 | 预期 |
|---|------|------|
| 1 | `curl -s http://localhost:8000/api/roadmap` | 返回 7 条主线数组 |

### 前端验证
| # | 操作 | 预期 |
|---|------|------|
| 1 | 点击 sidebar「技术路线图」 | 显示 7 条主线卡片 |
| 2 | 点击某条主线 | 展开时间线和技术节点 |
| 3 | 点击某个技术节点 | 显示知识点卡片详情 |
| 4 | 点击关联题目 | 跳转到题目详情 |

### 回归验证
```bash
cd /mnt/d/myproject/99-interview-bot/frontend && npm run build
curl -s http://localhost:8000/api/health
```
预期：构建通过，服务健康
