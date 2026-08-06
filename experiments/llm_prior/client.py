"""大模型先验：为 MCTS 提供动作概率先验，辅助策略初始化与扩展排序。

通过调用远程大模型 API，根据当前博弈状态生成防守动作的先验概率分布，
作为 MCTS UCB 公式中策略先验项的输入。

API 来源：实验平台 (http://aigw.dlut.edu.cn/v1)
可用模型：Qwen3-8B / Qwen3-32B / GLM-4.6 等

使用方式：
    from experiments.llm_prior.client import make_llm_prior_fn

    prior_fn = make_llm_prior_fn(model="Qwen3-8B")
    # prior_fn(state, attacker_action, defender_action) -> float ∈ (0,1)
"""

from __future__ import annotations

import json
import math
import os
import time
from typing import Callable, Optional

import openai

# ---------------------------------------------------------------------------
# 默认配置
# ---------------------------------------------------------------------------

DEFAULT_BASE_URL = "http://aigw.dlut.edu.cn/v1"
DEFAULT_API_KEY  = os.environ.get("LLM_API_KEY", "") or "sk-PLEASE_REPLACE_WITH_YOUR_KEY"  # 内部共享 Key 通过环境变量注入；占位符仅用于本地无环境变量调试
DEFAULT_MODEL    = "Qwen3.5-35B-A3B"   # 手册推荐：性价比最高，~3.1s
DEFAULT_TIMEOUT  = 60.0                # 精简后响应更快，超时缩短


# ---------------------------------------------------------------------------
# 动作空间（与 IntrusionGame 保持一致）
# ---------------------------------------------------------------------------

DEFENDER_ACTIONS = [
    "observe",
    "alert",
    "block",
    "isolate",
    "raise_threshold",
    "reassign_resources",
]

SYSTEM_PROMPT = """\
你是一个网络安全防守决策模型。根据状态 JSON 输出一个 JSON：
{"sentiment":"calm"|"alert"|"critical","recommended_action":"observe"|"alert"|"block"|"isolate"|"raise_threshold"|"reassign_resources","confidence":0.0~1.0}
**不要输出思考过程，不要 markdown 代码块，直接输出 JSON。**"""


# ---------------------------------------------------------------------------
# OpenAI 兼容客户端（支持自定义 base_url）
# ---------------------------------------------------------------------------

_client: Optional[openai.OpenAI] = None


def get_client() -> openai.OpenAI:
    global _client
    if _client is None:
        api_key  = os.environ.get("LLM_API_KEY", DEFAULT_API_KEY)
        base_url = os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL)
        _client = openai.OpenAI(api_key=api_key, base_url=base_url, timeout=DEFAULT_TIMEOUT)
    return _client


# ---------------------------------------------------------------------------
# 核心 API
# ---------------------------------------------------------------------------

def get_llm_decision(
    state_dict: dict,
    model: str = DEFAULT_MODEL,
    temperature: float = 0.3,
    max_retries: int = 2,
) -> dict:
    """给定博弈状态，调用大模型返回防守决策。

    Parameters
    ----------
    state_dict : dict
        博弈状态的字典表示，包含 phase, alerts, detection_prob 等字段。
    model : str
        模型名称，如 "Qwen3-8B"、"Qwen3-32B"。
    temperature : float
        生成温度，越低越确定性。
    max_retries : int
        最大重试次数（网络错误时自动重试）。

    Returns
    -------
    dict
        包含 sentiment, recommended_action, confidence, reasoning 字段。
    """
    client = get_client()
    user_content = json.dumps(state_dict, ensure_ascii=False)

    for attempt in range(max_retries + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user",   "content": user_content},
                ],
                temperature=temperature,
                max_tokens=128,  # 精简：响应 ~50 tokens，128 足够
            )

            # 调试信息
            choice = response.choices[0]
            raw_content = choice.message.content
            finish_reason = choice.finish_reason
            print(f"[LLM Prior] model={response.model}, finish_reason={finish_reason}, "
                  f"content_len={len(raw_content) if raw_content else 0}")

            if not raw_content:
                print(f"[LLM Prior] 空响应！完整 choice: {choice}")
                raise ValueError(f"API 返回空内容 (finish_reason={finish_reason})")

            content = raw_content.strip()

            # 移除 markdown 代码块包装
            if content.startswith("```"):
                lines = content.splitlines()
                content = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])

            # Qwen3-8B 等模型会输出 <think>...</think> 思考链
            if "<think>" in content:
                end_tag = content.find("</think>")
                if end_tag != -1:
                    # 有闭合标签：去掉思考部分，取后面的内容
                    content = content[end_tag + len("</think>"):].strip()
                else:
                    # 思考链未闭合（max_tokens 不够）：尝试从末尾提取 JSON
                    print("[LLM Prior] 思考链未闭合，尝试从响应中提取 JSON...")
                    # 找最后一个 '{' 作为 JSON 起点
                    brace_idx = content.rfind("{")
                    if brace_idx != -1:
                        content = content[brace_idx:].strip()

            result = json.loads(content)
            for field in ("sentiment", "recommended_action", "confidence"):
                if field not in result:
                    raise ValueError(f"LLM 返回缺少字段 {field}: {result}")
            return result

        except openai.RateLimitError as e:
            # 429 限流：手册建议等待 5s 后重试
            if attempt < max_retries:
                wait = 5
                print(f"[LLM Prior] 429 限流 (attempt {attempt+1})，{wait}s 后重试...")
                time.sleep(wait)
                continue
            print(f"[LLM Prior] 429 限流重试耗尽: {e}")
            return _fallback_decision()

        except (openai.APITimeoutError, openai.APIConnectionError) as e:
            if attempt < max_retries:
                wait = 2 ** attempt
                print(f"[LLM Prior] 网络错误 (attempt {attempt+1})，{wait}s 后重试: {e}")
                time.sleep(wait)
                continue
            print(f"[LLM Prior] API 调用失败已达最大重试次数: {e}")
            return _fallback_decision()

        except openai.APIStatusError as e:
            # 其他 HTTP 错误（401, 403, 500 等）
            print(f"[LLM Prior] HTTP {e.status_code}: {e.message}")
            return _fallback_decision()

        except (json.JSONDecodeError, ValueError, KeyError) as e:
            print(f"[LLM Prior] 解析失败，回退到默认决策: {e}")
            return _fallback_decision()

    return _fallback_decision()


def _fallback_decision() -> dict:
    """API 调用完全失败时的默认决策。"""
    return {
        "sentiment":          "alert",
        "recommended_action": "alert",
        "confidence":         0.5,
        "reasoning":         "API不可用，使用默认决策",
    }


# ---------------------------------------------------------------------------
# MCTS 策略先验接口
# ---------------------------------------------------------------------------

def make_policy_prior_from_llm(
    model: str = DEFAULT_MODEL,
    cache: bool = True,
) -> Callable:
    """构建 MCTS policy_prior 函数。

    Parameters
    ----------
    model : str
        使用的模型名称。
    cache : bool
        是否缓存相同状态的 LLM 结果（减少 API 调用）。

    Returns
    -------
    callable
        函数签名：(state, attacker_action, defender_action) -> float
        返回值 ∈ (0, 1)，越大表示该动作越可能被 LLM 推荐。
    """
    _cache: dict = {} if cache else None

    def policy_prior(
        state,
        attacker_action,
        defender_action,
    ) -> float:
        # 将 State 转换为 dict
        state_dict = {
            "phase":             state.phase,
            "alerts":            state.alerts,
            "detection_prob":    float(state.detection_prob),
            "defender_budget":   float(state.defender_budget),
            "attacker_budget":   float(state.attacker_budget),
        }

        # 缓存键
        cache_key = (
            state.phase,
            state.alerts,
            round(float(state.detection_prob), 2),
            round(float(state.defender_budget), 1),
            round(float(state.attacker_budget), 1),
        )

        if cache and cache_key in _cache:
            decision = _cache[cache_key]
        else:
            decision = get_llm_decision(state_dict, model=model)
            if cache:
                _cache[cache_key] = decision

        # 将 LLM 决策转换为 (0,1) 之间的先验
        recommended = decision["recommended_action"]
        confidence  = float(decision.get("confidence", 0.5))

        if defender_action.name == recommended:
            return min(0.9, 0.3 + 0.6 * confidence)
        elif defender_action.name == "observe":
            return 0.2 + 0.1 * (1 - confidence)
        else:
            return 0.05 + 0.1 * (1 - confidence)

    return policy_prior


def make_llm_prior_fn(model: str = DEFAULT_MODEL) -> Callable:
    """make_policy_prior_from_llm 的别名（更直观的命名）。"""
    return make_policy_prior_from_llm(model=model)


__all__ = [
    "get_llm_decision",
    "make_policy_prior_from_llm",
    "make_llm_prior_fn",
]
