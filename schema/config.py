"""系统配置 — Pydantic 模型"""
from pydantic import BaseModel, Field


class SystemConfig(BaseModel):
    """系统配置，从 config/config.json 加载"""
    base_url: str = Field(..., description="主模型服务地址")
    api_key: str = Field(..., description="主模型 API Key")
    default_model: str = Field(..., description="默认模型名称")

    fallback_base_url: str | None = Field(None, description="备选模型服务地址")
    fallback_api_key: str | None = Field(None, description="备选模型 API Key")
    fallback_model: str = Field("qwen-max", description="备选模型名称")
