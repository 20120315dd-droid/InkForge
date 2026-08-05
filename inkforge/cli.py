"""命令行入口 —— 用 rich 把多 Agent 协作过程可视化逐步打印。

学习这个项目时，重点观察控制台输出：
- 主编规划 → 资料员调工具 → 写手成稿 → 审校打分 → 第 N 轮重写
- 不同题目主编是否给出不同流程（动态控制流）
"""

from __future__ import annotations

from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from inkforge.config import load_config
from inkforge.workshop import run_workshop

console = Console()

# 不同角色用不同颜色，便于区分
_ROLE_STYLE = {
    "主编": "bold magenta",
    "资料员": "bold cyan",
    "写手": "bold green",
    "审校": "bold yellow",
}


def _make_tracer():
    """构造一个把 Agent 动作打印到控制台的 tracer。"""

    def tracer(role: str, event: str, content: str) -> None:
        style = _ROLE_STYLE.get(role, "white")
        head = Text(f"[{role}] ", style=style)
        head.append(f"{event}：", style="dim")
        console.print(head, end="")
        console.print(content)

    return tracer


@click.command()
@click.argument("topic")
@click.option("--no-research", is_flag=True, help="禁止资料检索（强制纯创作流程）")
@click.option("--max-rounds", type=int, default=None, help="写-审循环最大轮数")
@click.option("--model", default=None, help="覆盖使用的模型")
@click.option("--output", "output_path", default=None, help="把终稿保存为 Markdown 文件")
def main(topic, no_research, max_rounds, model, output_path):
    """InkForge —— 多 Agent 协作写作工作室。

    示例：inkforge "写一篇介绍 ReAct 模式的科普短文"
    """
    config = load_config()
    if no_research:
        config.enable_research = False
    if max_rounds is not None:
        config.max_rounds = max_rounds
    if model:
        config.llm.model = model

    console.print(
        Panel.fit(
            f"题目：[bold]{topic}[/bold]\n"
            f"模型：{config.llm.model}　最大轮数：{config.max_rounds}　"
            f"资料检索：{'开' if config.enable_research else '关'}",
            title="InkForge 写作工作室",
            border_style="blue",
        )
    )

    article = run_workshop(topic, config, tracer=_make_tracer())

    # 展示终稿
    console.print()
    console.print(
        Panel(
            article.content,
            title=f"终稿　评分 {article.score}　共 {article.rounds} 轮",
            border_style="green",
        )
    )

    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_text(article.content, encoding="utf-8")
        console.print(f"\n已保存到：[bold]{output_path}[/bold]")


if __name__ == "__main__":
    main()
