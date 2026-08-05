"""Agent 层 —— 各司其职的角色。

多 Agent 协作：
- Orchestrator 主编：动态规划 + 编排
- Researcher 资料员：带工具的 ReAct Agent
- Writer 写手：成文与按意见重写
- Critic 审校：结构化打分与意见
"""

from inkforge.agents.base import BaseAgent
from inkforge.agents.react_agent import ReActAgent
from inkforge.agents.researcher import Researcher
from inkforge.agents.writer import Writer
from inkforge.agents.critic import Critic, Critique
from inkforge.agents.orchestrator import Orchestrator

__all__ = [
    "BaseAgent",
    "ReActAgent",
    "Researcher",
    "Writer",
    "Critic",
    "Critique",
    "Orchestrator",
]
