"""审校 —— 对文章结构化打分并给出修改意见。

输出结构化 JSON（score / pass / issues），供主编判断是否进入下一轮重写。
复用 SpecGuard 的「JSON 容错解析」思路：优先 ```json``` 代码块，
退而找首个 {}，解析失败则降级，绝不抛异常中断流程。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from inkforge.agents.base import BaseAgent, Tracer
from inkforge.llm import LLMClient


@dataclass
class Critique:
    """一次审校结果。"""

    score: int                                  # 0-100
    issues: list[str] = field(default_factory=list)  # 具体修改意见
    comment: str = ""                           # 总体评语
    raw: str = ""                               # LLM 原始输出，便于调试

    def as_text(self) -> str:
        """转成给写手看的文字意见。"""
        lines = [f"总评：{self.comment}（评分 {self.score}）"]
        for i, issue in enumerate(self.issues, 1):
            lines.append(f"{i}. {issue}")
        return "\n".join(lines)


class Critic(BaseAgent):
    name = "审校"
    system_prompt = (
        "你是一名严格的审校。请对文章质量打分并提出可操作的修改意见。\n"
        "评估维度：切题度、结构、逻辑、表达、信息密度。\n"
        "必须只返回如下 JSON（不要额外解释）：\n"
        "{\n"
        '  "score": 0-100 的整数,\n'
        '  "comment": "一句话总评",\n'
        '  "issues": ["具体修改意见1", "具体修改意见2", ...]\n'
        "}\n"
        "若文章已很好，issues 可为空数组。"
    )

    def __init__(self, llm: LLMClient, tracer: Tracer | None = None) -> None:
        super().__init__(llm, tracer)

    def review(self, topic: str, draft: str) -> Critique:
        """审校一篇草稿，返回结构化结果。"""
        user_prompt = f"写作题目：{topic}\n\n待审文章：\n{draft}"
        raw = self._llm.ask_text(self.system_prompt, user_prompt)
        critique = _parse_critique(raw)
        self.log("打分", f"{critique.score} 分 / {len(critique.issues)} 条意见")
        return critique


# --------------------------------------------------------------------------
# JSON 容错解析（借鉴 SpecGuard reviewers 的 _extract_json 思路）
# --------------------------------------------------------------------------
def _extract_json(text: str) -> str:
    """从 LLM 输出中提取 JSON 字符串。"""
    # 优先匹配 ```json ... ``` 代码块
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        return fenced.group(1)
    # 退而求其次：第一个 { 到最后一个 }
    brace = re.search(r"\{.*\}", text, re.DOTALL)
    if brace:
        return brace.group(0)
    return text


def _parse_critique(raw: str) -> Critique:
    """解析审校输出，失败时降级为中等分数，不抛异常。"""
    try:
        data = json.loads(_extract_json(raw))
        score = int(data.get("score", 60))
        issues = [str(x) for x in data.get("issues", []) if str(x).strip()]
        comment = str(data.get("comment", ""))
        return Critique(score=score, issues=issues, comment=comment, raw=raw)
    except (json.JSONDecodeError, ValueError, TypeError):
        # 解析失败：给一个保守分数，把原始输出当作意见
        return Critique(
            score=60,
            issues=["（审校输出解析失败，建议人工查看原始评语）"],
            comment="解析失败，降级处理",
            raw=raw,
        )
