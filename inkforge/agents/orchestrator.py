"""主编 —— 多 Agent 协作的总指挥，体现「动态控制流」。

与 SpecGuard 写死的 5 步流水线不同，主编会：
1. 先做规划：由 LLM 决定「这个题目要不要查资料、大纲怎么列、目标多少字」
   —— 这就是动态控制流：不同题目走不同流程。
2. 按需调度资料员（needs_research 为真时才查）。
3. 编排写手↔审校的质量循环：写 → 审 → 不达标带意见再写，
   直到达标或达到最大轮数 —— 这是宏观层面的 ReAct 迭代。
4. 落稿并更新长期记忆。
"""

from __future__ import annotations

import json
import re

from inkforge.agents.base import BaseAgent, Tracer
from inkforge.agents.critic import Critic
from inkforge.agents.researcher import Researcher
from inkforge.agents.writer import Writer
from inkforge.config import WorkshopConfig
from inkforge.llm import LLMClient
from inkforge.memory import Article, LongTermMemory, WorkshopState


class Orchestrator(BaseAgent):
    name = "主编"
    system_prompt = (
        "你是一名经验丰富的主编，负责为写作任务做整体规划。\n"
        "根据题目判断：是否需要搜集外部资料、文章大纲、目标字数。\n"
        "必须只返回如下 JSON（不要额外解释）：\n"
        "{\n"
        '  "needs_research": true 或 false,\n'
        '  "outline": "分点列出的大纲",\n'
        '  "target_words": 整数（合理篇幅）\n'
        "}\n"
        "判断 needs_research：偏知识科普/事实性题目设为 true；"
        "纯创作（诗歌/随感/虚构故事）设为 false。"
    )

    def __init__(
        self,
        llm: LLMClient,
        config: WorkshopConfig,
        memory: LongTermMemory,
        tracer: Tracer | None = None,
    ) -> None:
        super().__init__(llm, tracer)
        self._config = config
        self._memory = memory
        # 组建团队
        self._researcher = Researcher(llm, tracer)
        self._writer = Writer(llm, tracer)
        self._critic = Critic(llm, tracer)

    # ------------------------------------------------------------------
    # 1. 规划（动态控制流的核心）
    # ------------------------------------------------------------------
    def plan(self, topic: str) -> WorkshopState:
        memory_hint = self._memory.summary_for_prompt()
        user_prompt = f"写作题目：{topic}\n\n背景记忆：\n{memory_hint}"
        raw = self._llm.ask_text(self.system_prompt, user_prompt)
        data = _parse_plan(raw)

        needs = bool(data.get("needs_research", False))
        # 配置可全局关闭检索（--no-research），与主编判断取交集
        state = WorkshopState(
            topic=topic,
            outline=data.get("outline", ""),
            target_words=int(data.get("target_words", 800)),
            needs_research=needs and self._config.enable_research,
        )
        self.log(
            "规划完成",
            f"需要查资料={state.needs_research}，目标字数={state.target_words}",
        )
        return state

    # ------------------------------------------------------------------
    # 2~4. 编排完整流程
    # ------------------------------------------------------------------
    def run(self, topic: str) -> Article:
        # 1) 规划
        state = self.plan(topic)

        # 2) 按需查资料
        if state.needs_research:
            state.research = self._researcher.research(topic)
        else:
            self.log("跳过资料", "本题无需外部资料，直接进入写作")

        memory_hint = self._memory.summary_for_prompt()

        # 3) 写-审-改 循环
        for round_no in range(1, self._config.max_rounds + 1):
            if round_no == 1:
                draft = self._writer.draft(
                    topic, state.outline, state.research,
                    state.target_words, memory_hint,
                )
            else:
                last_critique = state.critiques[-1]
                draft = self._writer.revise(
                    state.latest_draft,
                    last_critique["text"],
                    state.target_words,
                )
            state.drafts.append(draft)

            critique = self._critic.review(topic, draft)
            state.critiques.append(
                {"score": critique.score, "text": critique.as_text()}
            )

            self.log("本轮结果", f"第 {round_no} 轮，评分 {critique.score}")
            if critique.score >= self._config.pass_score:
                self.log("达标", f"评分 {critique.score} ≥ {self._config.pass_score}，定稿")
                break
        else:
            self.log("收尾", f"达到最大轮数 {self._config.max_rounds}，采用最高分稿件")

        # 选评分最高的草稿作为终稿
        best_idx = max(range(len(state.critiques)), key=lambda i: state.critiques[i]["score"])
        final_draft = state.drafts[best_idx]
        final_score = state.critiques[best_idx]["score"]
        title = _extract_title(final_draft) or topic

        # 4) 更新长期记忆
        self._memory.record_article(topic, title, final_score, state.round_no)

        return Article(
            topic=topic,
            title=title,
            content=final_draft,
            score=final_score,
            rounds=state.round_no,
        )


# --------------------------------------------------------------------------
# 辅助
# --------------------------------------------------------------------------
def _parse_plan(raw: str) -> dict:
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        brace = re.search(r"\{.*\}", raw, re.DOTALL)
        candidate = brace.group(0) if brace else raw
    try:
        return json.loads(candidate)
    except (json.JSONDecodeError, TypeError):
        # 解析失败：给个保守默认（不查资料、空大纲、800 字）
        return {"needs_research": False, "outline": "", "target_words": 800}


def _extract_title(text: str) -> str:
    m = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    return m.group(1).strip() if m else ""
