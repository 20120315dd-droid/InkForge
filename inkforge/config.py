"""全局配置管理。

复用 SpecGuard 的成熟模式：
- 轻量 .env 加载（真实环境变量优先，不被 .env 覆盖）
- MaaS 网关自定义请求头（通过 OpenAI default_headers 注入）

学习要点：配置与业务逻辑分离，是 LangChain / CrewAI 等框架的通用做法。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _load_dotenv() -> None:
    """从项目根目录的 .env 文件加载环境变量（不覆盖已存在的环境变量）。

    轻量实现，无需第三方依赖。仅解析 KEY=VALUE 行，忽略空行与注释。
    """
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        # 已在真实环境变量中设置的值优先，不被 .env 覆盖
        if key and key not in os.environ:
            os.environ[key] = value


# 模块导入时即加载 .env，确保后续 os.getenv 能读到
_load_dotenv()


def _load_extra_headers() -> dict[str, str]:
    """从环境变量加载自定义请求头（如公司网关需要的鉴权头）"""
    headers: dict[str, str] = {}
    email = os.getenv("MAAS_USER_EMAIL", "")
    app_id = os.getenv("MAAS_APP_ID", "")
    if email:
        headers["x-maas-user-email"] = email
    if app_id:
        headers["x-maas-app-id"] = app_id
    return headers


@dataclass
class LLMConfig:
    """LLM 调用配置"""

    api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    base_url: str = field(
        default_factory=lambda: os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    )
    model: str = field(default_factory=lambda: os.getenv("INKFORGE_MODEL", "gpt-4o"))
    temperature: float = 0.7  # 写作任务略高，鼓励文采
    max_tokens: int = 4096
    # 自定义请求头：部分网关（如MaaS / DirectLLM）需要额外鉴权头
    extra_headers: dict[str, str] = field(default_factory=_load_extra_headers)


@dataclass
class WorkshopConfig:
    """工作室级配置"""

    llm: LLMConfig = field(default_factory=LLMConfig)
    # 是否允许主编调用资料员检索（动态控制流仍可在运行时覆盖）
    enable_research: bool = True
    # 写手↔审校 质量循环的最大轮数
    max_rounds: int = 3
    # 审校通过分数线（满分 100）
    pass_score: int = 80
    # 长期记忆 / 文章存档目录
    output_dir: str = "output"


def load_config() -> WorkshopConfig:
    """从环境变量加载配置"""
    return WorkshopConfig()
