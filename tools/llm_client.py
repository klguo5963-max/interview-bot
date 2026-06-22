"""统一 LLM 调用接口

遵循 Harness 工程：
- 第9章 确定性工程：temperature=0 + 结构化输出 + 纠错回路
- 第13章 事件溯源：每次调用记 JSONL 日志
"""
import json
import logging
import time
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """LLM 调用异常基类"""
    pass


class LLMTimeoutError(LLMError):
    """API 调用超时"""
    pass


class LLMFormatError(LLMError):
    """返回格式错误（非 JSON 或结构不匹配）"""
    pass


class LLMAuthError(LLMError):
    """API Key 无效"""
    pass


class LLMClient:
    """统一 LLM 调用客户端

    使用 requests 直连 OpenAI 兼容 API，不依赖 openai SDK。
    支持结构化输出、纠错回路、JSONL 日志。
    """

    def __init__(self, base_url: str, api_key: str, default_model: str,
                 log_dir: str = "logs", max_tokens: int = 800,
                 fallback_base_url: str | None = None,
                 fallback_api_key: str | None = None,
                 fallback_model: str = "qwen-max"):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.default_model = default_model
        self._max_tokens = max_tokens

        self._fallback_base_url = fallback_base_url.rstrip("/") if fallback_base_url else None
        self._fallback_api_key = fallback_api_key
        self._fallback_model = fallback_model

        self._log_dir = Path(log_dir)
        self._log_dir.mkdir(exist_ok=True)

    # ── 公开接口 ──

    async def call(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float = 0,
        response_format: type[BaseModel] | None = None,
        max_retries: int = 3,
        max_tokens: int | None = None,
    ) -> str | BaseModel:
        """统一 LLM 调用

        Args:
            messages: OpenAI 格式消息列表
            model: 模型名称，默认 self.default_model
            temperature: 温度（确定性任务=0）
            response_format: Pydantic model 类，指定后返回结构化对象
            max_retries: 最大重试次数
            max_tokens: 覆盖默认 max_tokens（None=使用实例的 self._max_tokens）

        Returns:
            未指定 response_format 时返回文本，指定时返回 model 实例
        """
        model = model or self.default_model
        tokens = max_tokens if max_tokens is not None else self._max_tokens
        start = time.time()

        for attempt in range(max_retries):
            try:
                raw = self._request(messages, model, temperature, tokens)
                elapsed = time.time() - start

                if response_format is not None:
                    obj = self._parse_structured(raw, response_format)
                    self._log_call(messages, model, raw, str(obj)[:200],
                                   elapsed, attempt)
                    return obj
                else:
                    self._log_call(messages, model, raw, raw[:200],
                                   elapsed, attempt)
                    return raw

            except LLMFormatError as e:
                if attempt < max_retries - 1:
                    messages.append({
                        "role": "user",
                        "content": (
                            f"⚠️ 格式错误：{e}\n"
                            f"请严格按照要求的 JSON 格式输出，不要添加多余文字。"
                        ),
                    })
                    logger.warning(f"LLM 格式错误，重试第 {attempt + 2} 次: {e}")
                else:
                    raise

            except (LLMTimeoutError, LLMError) as e:
                # 主 API 连接/超时失败 → 尝试 fallback
                if self._fallback_base_url and self._fallback_api_key:
                    logger.warning(f"主 API 失败 ({e})，切换到 fallback: {self._fallback_model}")
                    return await self._call_fallback(
                        messages, temperature, response_format, start, tokens
                    )
                # 无 fallback → 如果是 retry 阶段则重试，否则抛出
                if attempt < max_retries - 1:
                    logger.warning(f"LLM 调用失败，重试第 {attempt + 2} 次: {e}")
                    continue
                raise

    # ── 内部方法 ──

    async def _call_fallback(self, messages: list[dict], temperature: float,
                              response_format: type[BaseModel] | None,
                              start: float, max_tokens: int) -> str | BaseModel:
        """使用 fallback API 发起调用"""
        url = f"{self._fallback_base_url}/chat/completions"
        payload = {
            "model": self._fallback_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {self._fallback_api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, json=payload, headers=headers, timeout=60)
        if resp.status_code != 200:
            raise LLMError(f"Fallback API 返回 {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        raw = data["choices"][0]["message"]["content"]
        elapsed = time.time() - start

        if response_format is not None:
            obj = self._parse_structured(raw, response_format)
            self._log_call(messages, self._fallback_model, raw, str(obj)[:200],
                           elapsed, 0)
            return obj
        else:
            self._log_call(messages, self._fallback_model, raw, raw[:200],
                           elapsed, 0)
            return raw

    def _request(self, messages: list[dict], model: str,
                 temperature: float, max_tokens: int = 800) -> str:
        """发送 HTTP 请求到 LLM API"""
        url = f"{self.base_url}/chat/completions"

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=60)
        except requests.Timeout:
            raise LLMTimeoutError("LLM 请求超时（60秒）")
        except requests.ConnectionError as e:
            raise LLMError(f"LLM 连接失败: {e}")

        if resp.status_code == 401:
            raise LLMAuthError("API Key 无效，请检查 config/config.json")
        if resp.status_code != 200:
            raise LLMError(f"LLM API 返回 {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        return data["choices"][0]["message"]["content"]

    def _parse_structured(self, raw: str, model: type[BaseModel]) -> BaseModel:
        """从 LLM 返回文本中提取 JSON 并校验

        四连试策略（第9章确定性工程）：
        1. 直接 json.loads
        2. 从 ```json ... ``` 里抠
        3. 括号配对法找第一个完整 JSON 对象
        4. 贪婪正则找最后一个 }
        """
        # 第一试：直接解析
        try:
            return model.model_validate_json(raw)
        except Exception:
            pass

        # 第二试：从 ```json ... ``` 里抠
        m = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", raw, re.DOTALL)
        if m:
            try:
                return model.model_validate_json(m.group(1))
            except Exception:
                pass

        # 第三试：括号配对法 —— 从第一个 { 开始，数括号找配对的 }
        idx = raw.find('{')
        if idx != -1:
            depth = 0
            in_string = False
            escape = False
            for i in range(idx, len(raw)):
                ch = raw[i]
                if escape:
                    escape = False
                    continue
                if ch == '\\' and in_string:
                    escape = True
                    continue
                if ch == '"':
                    in_string = not in_string
                    continue
                if in_string:
                    continue
                if ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0:
                        candidate = raw[idx:i+1]
                        try:
                            return model.model_validate_json(candidate)
                        except Exception:
                            pass
                        break

        # 第四试：贪婪正则兜底 —— 从第一个 { 到最后一个 }
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            try:
                return model.model_validate_json(m.group(0))
            except Exception:
                pass

        # 都失败了
        raise LLMFormatError(
            f"无法从 LLM 返回中提取有效 JSON。返回内容：{raw[:200]}"
        )

    def _log_call(self, messages: list[dict], model: str,
                  raw: str, parsed: str, elapsed: float,
                  retry_count: int):
        """记录 LLM 调用日志（JSONL）"""
        # 提取用户输入（最后一条 user 消息）
        user_input = ""
        for msg in reversed(messages):
            if msg["role"] == "user":
                user_input = msg["content"][:200]
                break

        # 提取 Prompt 头（system 消息）
        prompt_head = ""
        for msg in messages:
            if msg["role"] == "system":
                prompt_head = msg["content"][:300]
                break

        entry = {
            "time": datetime.now().isoformat(),
            "model": model,
            "prompt_head": prompt_head,
            "user_input": user_input,
            "llm_raw": raw[:300],
            "parsed": parsed[:300],
            "elapsed_sec": round(elapsed, 2),
            "retry_count": retry_count,
        }

        today = datetime.now().strftime("%Y-%m-%d")
        log_file = self._log_dir / f"{today}.jsonl"
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
