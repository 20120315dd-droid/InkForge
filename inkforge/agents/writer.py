"""写手 —— 负责把大纲和素材写成文章，并能按审校意见重写。

写手不需要工具调用，是「一问一答」的生成型 Agent。
它的两个方法 draft / revise 配合审校，构成写-审-改的质量循环。
"""

from __future__ import annotations

from inkforge.agents.base import BaseAgent, Tracer
from inkforge.llm import LLMClient


class Writer(BaseAgent):
    name = "写手"
    system_prompt = (
        "你是一名文笔出色的写手。你能根据大纲与素材写出结构清晰、表达流畅的文章。\n"
        "要求：标题单独成行并以「# 」开头；正文分段合理；语言自然，避免空话套话。"
    )

    def __init__(self, llm: LLMClient, tracer: Tracer | None = None) -> None:
        super().__init__(llm, tracer)

    def draft(
        self,
        topic: str,
        outline: str,
        research: str,
        target_words: int,
        memory_hint: str = "",
    ) -> str:
        """根据大纲与素材撰写首稿。"""
        self.log("撰写首稿", f"题目：{topic}（目标约 {target_words} 字）")
        user_prompt = (
            f"写作题目：{topic}\n\n"
            f"大纲：\n{outline}\n\n"
            f"可用素材：\n{research or '（无额外素材，请基于常识与题目自由发挥）'}\n\n"
            f"目标篇幅：约 {target_words} 字。\n"
        )
        if memory_hint:
            user_prompt += f"\n参考既往风格偏好：\n{memory_hint}\n"
        user_prompt += "\n请输出完整文章（含标题）。"
        return self._llm.ask_text(self.system_prompt, user_prompt)

    def revise(self, draft: str, critique_text: str, target_words: int) -> str:
        """根据审校意见重写。这是写-审循环里的「改」。"""
        self.log("按意见重写", _brief(critique_text))
        user_prompt = (
            f"这是你上一版的文章：\n{draft}\n\n"
            f"审校提出了以下修改意见：\n{critique_text}\n\n"
            f"请逐条针对意见改进，输出修改后的完整文章（含标题），"
            f"保持篇幅约 {target_words} 字。"
        )
        return self._llm.ask_text(self.system_prompt, user_prompt)


def _brief(text: str, limit: int = 120) -> str:
    text = text.strip().replace("\n", " ")
    return text if len(text) <= limit else text[:limit] + " …"
