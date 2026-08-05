"""工具定义与注册表。

设计目标：让「定义一个工具」和「把工具暴露给 LLM」彻底解耦。
- Tool：描述一个工具（名字 / 说明 / 参数 schema / 真正执行的函数）
- ToolRegistry：管理一组工具，能生成 OpenAI tools 参数、按名执行

OpenAI 的 Function Calling 协议要求把工具描述成 JSON Schema，
模型据此决定要不要调、怎么调。这里的 to_openai_tools() 就是做这件事。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class Tool:
    """单个工具的定义。

    Attributes:
        name: 工具名（LLM 调用时引用的标识）
        description: 工具说明（写清楚「什么时候该用」，LLM 据此判断）
        parameters: 参数的 JSON Schema（OpenAI function parameters 字段）
        func: 真正执行的 Python 函数，签名为 func(**kwargs) -> str
    """

    name: str
    description: str
    parameters: dict[str, Any]
    func: Callable[..., str]

    def to_openai_schema(self) -> dict[str, Any]:
        """转为 OpenAI tools 协议要求的单个工具结构。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    """工具注册表：集中管理一组工具。"""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def to_openai_tools(self) -> list[dict[str, Any]]:
        """生成传给 LLMClient.chat(tools=...) 的工具列表。"""
        return [t.to_openai_schema() for t in self._tools.values()]

    def run(self, name: str, arguments: dict[str, Any]) -> str:
        """按名执行工具，返回字符串结果（作为 observation 回填给 LLM）。

        工具内部异常不抛出，而是转成文字结果，让 LLM 能「看到错误并自我纠正」
        —— 这正是 Agent 自主性的体现。
        """
        tool = self._tools.get(name)
        if tool is None:
            return f"[工具错误] 未找到名为 {name!r} 的工具"
        try:
            return tool.func(**arguments)
        except Exception as exc:  # noqa: BLE001 —— 故意吞掉，转成 observation
            return f"[工具执行异常] {name}: {exc}"

    @staticmethod
    def parse_arguments(raw: str) -> dict[str, Any]:
        """解析 LLM 返回的 tool_call.function.arguments（JSON 字符串）。"""
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}

    def __len__(self) -> int:
        return len(self._tools)
