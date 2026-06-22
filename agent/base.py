"""BaseAgent 基类"""
from schema.config import SystemConfig
from tools.llm_client import LLMClient


class BaseAgent:
    """Agent 基类，封装 LLMClient 和生命周期管理"""

    def __init__(self, config: SystemConfig, llm: LLMClient | None = None):
        self.config = config
        self.llm = llm or LLMClient(
            base_url=config.base_url,
            api_key=config.api_key,
            default_model=config.default_model,
        )
