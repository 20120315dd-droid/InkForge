"""资料员 —— 带工具的 ReAct Agent。

继承 ReActAgent，挂上 research_tools（本地检索 / 联网搜索 / 字数统计）。
给它一个题目，它会自主决定调哪些工具、调几次，最后产出一份素材摘要。

这同时演示了两个 Agent 能力：工具调用 + ReAct 迭代。
"""

from __future__ import annotations

from inkforge.agents.base import Tracer
from inkforge.agents.react_agent import ReActAgent
from inkforge.llm import LLMClient
from inkforge.tools.research_tools import build_research_registry


class Researcher(ReActAgent):
    name = "资料员"
    system_prompt = (
        "你是一名严谨的资料员。你的任务是为给定的写作题目搜集背景素材。\n"
        "工作方式：\n"
        "1. 先判断题目是否可能与本地资料库相关，若是则用 local_search 检索；\n"
        "2. 如本地资料不足，再用 web_search 补充；\n"
        "3. 搜集足够后，停止调用工具，输出一份条理清晰的【素材摘要】，"
        "列出关键事实、要点和可用的论据，供写手参考。\n"
        "不要编造资料来源，只整理工具返回的信息。摘要控制在 300 字以内。"
    )

    def __init__(self, llm: LLMClient, tracer: Tracer | None = None) -> None:
        super().__init__(llm, build_research_registry(), max_steps=6, tracer=tracer)

    def research(self, topic: str) -> str:
        """对题目做资料搜集，返回素材摘要。"""
        self.log("开始", f"为题目搜集素材：{topic}")
        task = f"请为以下写作题目搜集素材：{topic}"
        return self.run(task)
