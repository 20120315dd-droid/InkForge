"""工具层 —— Agent 的「手」。

体现 Agent 核心能力之一：工具调用（Function Calling）。
LLM 不再只是输出文本，而是能主动决定「调用哪个工具、传什么参数」，
再根据工具返回结果继续思考。
"""

from inkforge.tools.base import Tool, ToolRegistry
from inkforge.tools.research_tools import build_research_registry

__all__ = ["Tool", "ToolRegistry", "build_research_registry"]
