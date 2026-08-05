# InkForge 面试备战指南

> 本文档用于把 InkForge 这个多 Agent 项目讲清楚、答得住追问。
> 分四部分：**速记 Cheat Sheet → 项目详解 → 高频 QA → 短板与延伸**。

---

## 一、速记 Cheat Sheet（一页纸，考前扫一眼）

### 一句话定位
不依赖 LangChain/CrewAI，基于 OpenAI SDK 从零手写的**多 Agent 协作写作系统**，
系统性演示 Agent 四大核心能力：**工具调用 / ReAct 循环 / 多 Agent 协作 / 记忆**。

### 四个 Agent 速记表

| Agent | 类 | 模式 | 一句话职责 |
|---|---|---|---|
| 主编 | `Orchestrator` | 一问一答 | 规划 + 编排全流程（动态控制流） |
| 资料员 | `Researcher` | **ReAct 循环** | 自主调工具搜集素材（唯一会用工具的） |
| 写手 | `Writer` | 一问一答 | `draft()` 写首稿 / `revise()` 按意见重写 |
| 审校 | `Critic` | 一问一答 | 结构化 JSON 打分 + 修改意见 |

### 继承体系
```
BaseAgent（LLM + system_prompt + name + log）
  ├─ ReActAgent（+ 工具注册表 + 思考-行动-观察循环）
  │    └─ Researcher
  ├─ Orchestrator
  ├─ Writer
  └─ Critic
```

### 数据流（背下来）
```
CLI → run_workshop() → Orchestrator.run(topic)
  1) plan()          LLM 输出 JSON 决定 {是否查资料, 大纲, 目标字数}
  2) research()      需要时才跑 ReAct 循环（local_search/web_search/word_count）
  3) 写-审-改循环     Writer.draft/revise → Critic.review，score≥80 或满 max_rounds
  4) 选最高分稿 → 更新长期记忆 → 返回 Article
```

### 关键参数
| 参数 | 默认 | 说明 |
|---|---|---|
| `max_rounds` | 3 | 写-审-改最大轮数 |
| `pass_score` | 80 | 审校达标线（满分 100） |
| `max_steps` | 6 | ReAct 循环上限（防死循环） |
| `enable_research` | True | 全局检索开关，与主编判断取交集 |
| `temperature` | 0.7 | 写作任务偏高，鼓励文采 |

### 五个必记设计亮点
1. **ReAct 循环**：messages 数组不断累积，模型自主决定「调工具 or 给答案」，max_steps 兜底。
2. **工具异常转 observation**：不抛异常，让模型「看到错误」自我纠正。
3. **动态控制流**：主编让 LLM 运行时决定流程，不同题目走不同路径（对比写死流水线）。
4. **写-审-改闭环**：审校打分不达标带意见重写，最终取**最高分稿**（非最后一稿）。
5. **JSON 三级容错**：```json``` 块 → `{...}` → 失败给默认值，绝不抛异常中断。

---

## 二、项目详解（逐模块，带设计意图）

### 1. LLMClient (`inkforge/llm.py`) — 从 Workflow 到 Agent 的分水岭
两个方法对应两种 Agent 模式：
- **`chat(messages, tools)`**：多轮 messages 数组 + tools，是支撑 ReAct 的基础，返回完整 message 对象（可能含 `tool_calls`）。
- **`ask_text(system, user)`**：单轮一问一答，内部调 `chat` 但不传 tools，供写手/审校/主编规划用。

> 面试点：为什么要两个方法？一问一答的 Agent 不需要工具循环；ReAct Agent 必须维护完整 messages 历史（把 assistant 的 tool_calls 和 tool 的 observation 都追加回去），才能带着上一步观察继续想。

### 2. ReActAgent (`inkforge/agents/react_agent.py`) — 全项目最核心
循环逻辑（能逐行讲）：
```
messages = [system, user(task)]
for step in 1..max_steps(6):
    msg = llm.chat(messages, tools)         # 思考 Reason
    messages.append(msg)                    # 必须：assistant 消息入历史
    if not msg.tool_calls:
        return msg.content                  # 无工具调用 = 最终答案
    for call in msg.tool_calls:             # 行动 Act
        result = registry.run(name, args)   # 执行工具（异常转字符串）
        messages.append({role:"tool", tool_call_id, content:result})  # 观察 Observe
# 超步数兜底：追加 user 消息强制模型直接总结、不再调工具
```
三个必答细节：
1. `messages.append(msg)` 是协议要求：assistant.tool_calls 必须先入历史，tool 结果才能靠 `tool_call_id` 配对。
2. `max_steps=6` 防死循环，超了强制收尾。
3. 工具异常转 observation → 模型自我纠正。

### 3. 工具系统 (`inkforge/tools/`)
- **`Tool`** = 名字 + description + JSON Schema 参数 + `func(**kwargs)->str`。
- **`ToolRegistry`**：`to_openai_tools()` 生成 Schema；`run()` 按名执行并吞异常转字符串；`parse_arguments()` 容错解析模型给的 JSON 参数。
- 三个工具刻意做成三种形态：`local_search`（有副作用，读 notes/ 文件）、`web_search`（mock，预留真实 API）、`word_count`（纯函数）。

> 面试点：`description` 直接决定 LLM 何时选该工具，是工具层的 prompt engineering。新增工具只需实现函数 + 注册，Agent 侧零改动。

### 4. 记忆 (`inkforge/memory.py`) — 双层
- **短期 `WorkshopState`**（dataclass）：topic/outline/target_words/needs_research/research/drafts[]/critiques[]，在 4 个 Agent 间传递，运行完丢弃。便利属性：`latest_draft`、`round_no`。
- **长期 `LongTermMemory`**：持久化到 `output/memory.json`，存 style_preferences + articles 索引；`summary_for_prompt()` 压成文字注入 prompt（取最近 5 篇）；加载损坏时静默降级。

> 面试点：这是极简版长期记忆，只做「文字摘要注入 prompt」，没有 embedding/向量检索。升级方向就是 RAG。

### 5. 主编 Orchestrator (`inkforge/agents/orchestrator.py`) — 动态控制流
- `plan()`：LLM 输出 JSON 决定流程，`_parse_plan()` 容错（失败给 `{needs_research:False, "", 800}`）。
- `needs_research = LLM判断 and config.enable_research`（取交集，`--no-research` 可全局强制关）。
- 写-审-改用 `for...else`：达标 break；走完没 break → else（达最大轮数）。
- **终稿取评分最高的稿**：`max(range(len), key=score)`，不是最后一稿。

### 6. 审校 Critic (`inkforge/agents/critic.py`)
输出 `Critique(score/issues/comment/raw)`；`_parse_critique` 失败降级给 60 分；`_extract_json` 三级容错。

### 7. 配置 (`inkforge/config.py`)
轻量 `.env` 加载（真实环境变量优先、不被覆盖）；支持 MaaS 网关自定义鉴权头（`x-maas-user-email` / `x-maas-app-id`）经 OpenAI `default_headers` 注入。

### 8. CLI (`inkforge/cli.py`)
click + rich。核心是 `tracer` 事件回调：把每个 Agent 的动作（角色, 事件, 内容）流式打印，不同角色不同颜色。**这个回调解耦了「执行」与「展示」，是接前端可视化的天然入口。**

---

## 三、高频 QA（背熟）

**Q1. 什么是 ReAct？你怎么实现的？**
ReAct = Reasoning + Acting，让 LLM 交替推理和调用工具，用工具结果（observation）指导下一步推理，直到得出答案。我基于 OpenAI Function Calling 手写循环：每轮把完整 messages 发给模型，若返回 tool_calls 就执行工具、把结果作为 tool 消息回填历史继续下一轮；不再调工具即最终答案。设 max_steps 防死循环。

**Q2. 多个 Agent 怎么协作、怎么传信息？**
用 `WorkshopState` 短期记忆对象贯穿全程在 Agent 间流转：主编写入决策/大纲，资料员写入素材，写手读取产出草稿，审校写入评分。主编是中心化编排者，决定调用顺序和终止条件。

**Q3. 工具执行报错怎么办？**
不抛异常中断，在 `ToolRegistry.run` catch 后转成字符串 observation 回填模型，让模型看到错误自行调整。这是 Agent 容错与自主性的体现。

**Q4. 怎么防止 ReAct 死循环？**
`max_steps=6` 硬上限；达到后追加一条 user 消息「请直接给结果、不要再调工具」，且该次 chat 不传 tools，强制收敛。

**Q5. 为什么不用 LangChain？**
为吃透底层原理。手写让我清楚 messages 怎么拼、tool_call 协议怎么配对、循环怎么终止，可控可调试、依赖轻。生产项目会评估用框架提效，但理解原理是前提。

**Q6. 这个记忆和 RAG 什么关系？**
分短期（运行内状态对象）和长期（持久化 JSON，压成文字注入 prompt）两层，是最简版长期记忆，无向量检索。升级方向：长期记忆换成向量库 + embedding，按语义召回历史再注入，即 RAG。

**Q7. 如何保证输出质量？**
写-审-改闭环：审校 Agent 结构化打分（0-100）+ 可操作意见，不达标（<80）带意见重写，最多 3 轮，最后取最高分稿。相当于把编辑部质量把关 Agent 化。

**Q8. LLM 返回 JSON 不合法怎么办？**
三级容错解析：优先抓 ```json``` 代码块 → 退到第一个 `{` 到最后一个 `}` → 仍失败给保守默认值（审校降级 60 分、规划降级为不查资料），绝不抛异常打断流程。

**Q9. 动态控制流 vs 写死流水线？**
写死流水线（如前作 SpecGuard）步骤固定；InkForge 主编让 LLM 在运行时决定路径——科普题会查资料、诗歌题跳过，不同输入走不同流程。

**Q10. 终稿是怎么选的？**
不是取最后一轮，而是取所有轮次里**评分最高**的那一稿（`max(...key=score)`），避免重写后反而变差的情况。

---

## 四、短板与延伸（主动承认 + 给方向，更加分）

### 已知短板
1. **web_search 是 mock**：预留了真实 API 接口，工具抽象保证接入时 Agent 侧零改动。
2. **无测试**：产品化会给工具函数、JSON 容错解析、ReAct 终止逻辑补单测。
3. **多 Agent 是中心化串行编排**：Agent 间不直接对话；更自主可引入消息机制或让 Agent 自选下一个 Agent。
4. **长期记忆的 style_preferences 从未写入**：`add_style_preference` 有接口但 orchestrator 未调用，长期记忆目前只记文章索引——偏好自动提炼尚未实现（如实说）。
5. **无流式输出**：可结合前端做 token 级流式 + Agent 步骤可视化。

### 值得补的延伸概念（面试易延伸）
1. **Function Calling 协议**：tool_calls 结构、tool_call_id 配对、tool_choice 的 auto/none/required。
2. **RAG**：embedding → 向量库 → 召回/重排 → 注入，能对比本项目记忆的简化点。
3. **Agent 范式**：Chain（写死）/ ReAct（边想边做）/ Plan-and-Execute（先规划再执行）/ Reflexion（自我反思）。本项目：主编≈Plan、资料员≈ReAct、写审改≈Reflexion。
4. **Prompt Engineering**：结构化输出、few-shot、system prompt 角色设定。
5. **流式 + 前端**：SSE/WebSocket 推送、Agent 步骤流式渲染（前端差异化主场）。
