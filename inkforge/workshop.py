"""工作室总入口 —— 组装四个 Agent + 记忆，跑完整写作流程。

这是整个系统的「编排者」，对应 Agent 框架里的 Orchestrator / Runtime。
CLI 与（未来的）其他入口都共用这一个函数。
"""

from __future__ import annotations

from inkforge.agents.base import Tracer
from inkforge.agents.orchestrator import Orchestrator
from inkforge.config import WorkshopConfig, load_config
from inkforge.llm import LLMClient
from inkforge.memory import Article, LongTermMemory


def run_workshop(
    topic: str,
    config: WorkshopConfig | None = None,
    tracer: Tracer | None = None,
) -> Article:
    """对一个题目跑完整的多 Agent 写作流程，返回最终文章。

    Args:
        topic: 写作题目
        config: 工作室配置（不传则从环境变量加载）
        tracer: 可选日志回调，用于可视化协作过程

    Returns:
        Article（含标题、正文、评分、轮数）
    """
    config = config or load_config()
    llm = LLMClient(config.llm)
    memory = LongTermMemory(config.output_dir)

    orchestrator = Orchestrator(llm, config, memory, tracer)
    return orchestrator.run(topic)
