"""Agent 基类。

每个 Agent = 一个 LLM 客户端 + 一段角色设定（system prompt）+ 一个名字。
这是「角色扮演 + Prompt Engineering」的最小单元，多个 Agent 组合起来就是协作。

tracer：可选的日志回调，让 CLI 能把每个 Agent 的动作可视化打印出来，
便于学习时「看见」多 Agent 协作与 ReAct 迭代的全过程。
"""

from __future__ import annotations

from typing import Callable

from inkforge.llm import LLMClient

# 日志回调签名：(角色名, 事件类型, 内容) -> None
Tracer = Callable[[str, str, str], None]


def _noop_tracer(role: str, event: str, content: str) -> None:
    """默认什么都不做的 tracer。"""


class BaseAgent:
    """所有 Agent 的基类。"""

    #: 角色展示名
    name: str = "Agent"
    #: 角色设定（子类覆盖）
    system_prompt: str = ""

    def __init__(self, llm: LLMClient, tracer: Tracer | None = None) -> None:
        self._llm = llm
        self._trace = tracer or _noop_tracer

    def log(self, event: str, content: str) -> None:
        """向 tracer 上报一条动作日志。"""
        self._trace(self.name, event, content)
