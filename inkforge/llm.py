"""LLM 调用封装（支持多轮对话 + 工具调用）。

与 SpecGuard 的关键区别：
- SpecGuard 的 chat(system, user) 是「单轮一问一答」，适合 Chain；
- InkForge 需要「多轮 messages[] + tools[]」，才能支撑 Agent 的
  ReAct 循环（思考→调用工具→观察→再思考）。

这是从「LLM Workflow」迈向「真正 Agent」的核心能力。
"""

from __future__ import annotations

from typing import Any

from openai import OpenAI
from openai.types.chat import ChatCompletionMessage

from inkforge.config import LLMConfig


class LLMClient:
    """统一的 LLM 调用客户端，支持工具调用。"""

    def __init__(self, config: LLMConfig) -> None:
        self._config = config
        client_kwargs: dict[str, Any] = {
            "api_key": config.api_key,
            "base_url": config.base_url,
        }
        # 若配置了自定义请求头（如公司网关鉴权头），一并传入
        if getattr(config, "extra_headers", None):
            client_kwargs["default_headers"] = config.extra_headers
        self._client = OpenAI(**client_kwargs)

    @property
    def model(self) -> str:
        return self._config.model

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
    ) -> ChatCompletionMessage:
        """多轮对话调用。

        Args:
            messages: 完整的对话历史（含 system / user / assistant / tool 各角色）
            tools: OpenAI tools 协议的工具列表；为空则退化为普通对话
            tool_choice: 工具选择策略，默认 "auto" 由模型自行决定

        Returns:
            完整的 message 对象。调用方可读取 .content 或 .tool_calls。
        """
        kwargs: dict[str, Any] = {
            "model": self._config.model,
            "temperature": self._config.temperature,
            "max_tokens": self._config.max_tokens,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = tool_choice
        response = self._client.chat.completions.create(**kwargs)
        return response.choices[0].message

    def ask_text(self, system_prompt: str, user_prompt: str) -> str:
        """便捷方法：单轮一问一答，仅返回文本。

        供写手 / 审校等无需工具调用的 Agent 使用。
        """
        msg = self.chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )
        return msg.content or ""
