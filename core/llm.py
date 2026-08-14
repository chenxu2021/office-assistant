"""LLM 客户端抽象 —— OpenAI 兼容协议（DeepSeek 等）。

设计要点：
- 依赖注入：Planner 只依赖 chat() 接口，测试用假客户端，不真调网络；
- 密钥只从环境变量读取（DEEPSEEK_API_KEY），永不落盘；
- openai SDK 惰性导入：未安装时给出明确提示（P1 依赖安装时补充）。
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass
class LLMResponse:
    content: str
    raw: Any = None


class LLMClient(Protocol):
    def chat(self, messages: list[dict], json_mode: bool = False) -> LLMResponse: ...


class OpenAICompatClient:
    def __init__(
        self,
        base_url: str = "https://api.deepseek.com",
        model: str = "deepseek-chat",
        api_key_env: str = "DEEPSEEK_API_KEY",
    ) -> None:
        self._base_url = base_url
        self._model = model
        self._api_key = os.environ.get(api_key_env, "")

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    def chat(self, messages: list[dict], json_mode: bool = False) -> LLMResponse:
        if not self.configured:
            raise RuntimeError(f"LLM 未配置：请设置环境变量 {self._model and 'DEEPSEEK_API_KEY'}")
        try:
            from openai import OpenAI
        except ImportError as e:
            raise RuntimeError("openai SDK 未安装：P1 依赖安装时补充（uv add openai）") from e
        client = OpenAI(api_key=self._api_key, base_url=self._base_url)
        kwargs: dict = {"model": self._model, "messages": messages}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        resp = client.chat.completions.create(**kwargs)
        return LLMResponse(content=resp.choices[0].message.content or "", raw=resp)
