"""记忆 —— Agent 的「脑」。

分两层，对应 Agent 记忆的经典划分：

- 短期记忆 WorkshopState：仅在「一次写作运行」内有效，
  承载大纲 / 素材 / 历次草稿 / 历次审校意见，在各 Agent 之间传递。
  （类比人的「工作记忆」，任务结束即丢弃。）

- 长期记忆 LongTermMemory：跨运行持久化到 output/memory.json，
  记录写作风格偏好与历史文章索引，下次启动时载入。
  （类比人的「长期记忆」，会随经验累积。）
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path


# --------------------------------------------------------------------------
# 短期记忆：单次写作的工作状态
# --------------------------------------------------------------------------
@dataclass
class WorkshopState:
    """一次写作运行内的共享状态，在主编/资料员/写手/审校之间传递。"""

    topic: str
    outline: str = ""
    target_words: int = 800
    needs_research: bool = False
    research: str = ""
    drafts: list[str] = field(default_factory=list)       # 历次草稿
    critiques: list[dict] = field(default_factory=list)   # 历次审校意见

    @property
    def latest_draft(self) -> str:
        return self.drafts[-1] if self.drafts else ""

    @property
    def round_no(self) -> int:
        """当前已产出的草稿轮数。"""
        return len(self.drafts)


# --------------------------------------------------------------------------
# 长期记忆：跨运行持久化
# --------------------------------------------------------------------------
class LongTermMemory:
    """读写 output/memory.json 的长期记忆。"""

    def __init__(self, output_dir: str = "output") -> None:
        self._path = Path(output_dir) / "memory.json"
        self._data: dict = {"style_preferences": [], "articles": []}
        self._load()

    def _load(self) -> None:
        if self._path.is_file():
            try:
                self._data = json.loads(self._path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass  # 损坏则用默认空结构，不阻断流程

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    # ---- 写作风格偏好 ----
    @property
    def style_preferences(self) -> list[str]:
        return self._data.get("style_preferences", [])

    def add_style_preference(self, pref: str) -> None:
        prefs = self._data.setdefault("style_preferences", [])
        if pref and pref not in prefs:
            prefs.append(pref)
            self._save()

    # ---- 历史文章索引 ----
    @property
    def past_titles(self) -> list[str]:
        return [a.get("title", "") for a in self._data.get("articles", [])]

    def record_article(self, topic: str, title: str, score: int, rounds: int) -> None:
        self._data.setdefault("articles", []).append(
            {
                "topic": topic,
                "title": title,
                "score": score,
                "rounds": rounds,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
        self._save()

    def summary_for_prompt(self) -> str:
        """把长期记忆压成一小段文字，注入到主编/写手的 prompt 里。"""
        parts: list[str] = []
        if self.style_preferences:
            parts.append("已知写作风格偏好：" + "；".join(self.style_preferences))
        if self.past_titles:
            recent = self.past_titles[-5:]
            parts.append("最近写过的文章：" + "、".join(recent))
        return "\n".join(parts) if parts else "（暂无历史记忆）"


@dataclass
class Article:
    """一次写作的最终产物。"""

    topic: str
    title: str
    content: str
    score: int
    rounds: int

    def to_dict(self) -> dict:
        return asdict(self)
