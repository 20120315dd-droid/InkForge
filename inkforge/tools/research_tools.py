"""资料员可用的具体工具集。

三个工具演示了不同形态：
- local_search：有副作用的真实工具（读本地 notes/ 目录做检索）
- web_search：mock 工具（结构上预留接真实 API，第一版不依赖外部 key）
- word_count：纯函数工具

学习要点：工具的 description 写得越清楚，LLM 越知道「何时该用、怎么用」。
"""

from __future__ import annotations

from pathlib import Path

# notes/ 目录位于项目根目录下（inkforge/ 的上一级）
_NOTES_DIR = Path(__file__).resolve().parent.parent.parent / "notes"


def local_search(query: str, max_hits: int = 3) -> str:
    """在本地资料库 notes/ 中按关键词检索，返回命中的段落片段。"""
    if not _NOTES_DIR.is_dir():
        return f"[本地资料库] 目录 {_NOTES_DIR} 不存在，无可检索资料。"

    keywords = [k for k in query.replace("，", " ").replace(",", " ").split() if k]
    if not keywords:
        keywords = [query]

    hits: list[str] = []
    for md_file in sorted(_NOTES_DIR.glob("*.md")):
        text = md_file.read_text(encoding="utf-8", errors="ignore")
        # 按段落（空行分隔）匹配任一关键词
        for para in text.split("\n\n"):
            para_clean = para.strip()
            if not para_clean:
                continue
            if any(kw.lower() in para_clean.lower() for kw in keywords):
                hits.append(f"【{md_file.name}】{para_clean}")
                if len(hits) >= max_hits:
                    break
        if len(hits) >= max_hits:
            break

    if not hits:
        return f"[本地资料库] 未找到与 {query!r} 相关的内容。"
    return "\n\n".join(hits)


def web_search(query: str) -> str:
    """联网搜索（当前为 mock 实现，返回占位结果）。

    真实接入时，把下面的占位内容替换为真实搜索 API 调用即可，
    Agent 侧无需任何改动 —— 这正是工具抽象带来的好处。
    """
    return (
        f"[联网搜索-MOCK] 关于 {query!r} 的检索结果（占位）：\n"
        f"1. {query} 的基本定义与背景概述。\n"
        f"2. {query} 的典型应用场景与常见误区。\n"
        f"3. 业界对 {query} 的最新讨论要点。\n"
        f"（提示：这是 mock 数据，接入真实搜索 API 后会返回真实内容。）"
    )


def word_count(text: str) -> str:
    """统计文本字数（中文按字符计），演示一个纯函数工具。"""
    chinese = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    total = len(text)
    return f"总字符数={total}，其中中文字符={chinese}"


def build_research_registry():
    """构建资料员使用的工具注册表。"""
    # 延迟导入避免循环依赖
    from inkforge.tools.base import Tool, ToolRegistry

    registry = ToolRegistry()

    registry.register(
        Tool(
            name="local_search",
            description=(
                "在本地资料库（notes/ 目录）中检索资料。"
                "当题目可能与已有笔记相关时优先使用。输入检索关键词。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索关键词，可用空格分隔多个"},
                },
                "required": ["query"],
            },
            func=local_search,
        )
    )

    registry.register(
        Tool(
            name="web_search",
            description=(
                "联网搜索外部资料。当本地资料库没有相关内容、"
                "或需要更广泛的背景信息时使用。输入搜索查询。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索查询语句"},
                },
                "required": ["query"],
            },
            func=web_search,
        )
    )

    registry.register(
        Tool(
            name="word_count",
            description="统计一段文本的字数。当需要确认素材篇幅时使用。",
            parameters={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "待统计的文本"},
                },
                "required": ["text"],
            },
            func=word_count,
        )
    )

    return registry
