"""
Qwen3-8B 本地推理服务 (HuggingFace Transformers + FastAPI)
兼容 OpenAI API 格式，直接复用现有 client.py

启动命令：
    python -m experiments.llm_prior.api_server

环境变量：
    export LLM_API_KEY="local"
    export LLM_BASE_URL="http://localhost:8000/v1"
"""

import os
import sys
import json
import time
import torch
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from transformers import AutoTokenizer, AutoModelForCausalLM

# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------
MODEL_PATH = "/root/autodl-tmp/models/Qwen3-8B/models/Qwen--Qwen3-8B/snapshots/master"
DEFAULT_MODEL = "Qwen/Qwen3-8B"
MAX_TOKENS = 256           # JSON 输出足够，缩短生成时间
TEMPERATURE = 0.3          # 决策场景：低温度、更确定性
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
ENABLE_THINKING = False    # 关闭 Qwen3 思考模式（关键提速 3-5 倍）

# Qwen3 ChatML 特殊 token
IM_START_ID = None        # <|im_start|>
IM_END_ID = None          # <|im_end|>
IM_END_STR = "<|im_end|>" # 实际值（避免显示问题）

# ---------------------------------------------------------------------------
# 全局变量
# ---------------------------------------------------------------------------
tokenizer = None
model = None


# ---------------------------------------------------------------------------
# FastAPI 应用
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    global tokenizer, model, IM_START_ID, IM_END_ID
    print(f"[启动] 加载模型: {MODEL_PATH}", flush=True)
    print(f"[启动] 设备: {DEVICE}", flush=True)
    print(f"[启动] 思考模式: {'开启' if ENABLE_THINKING else '关闭'}", flush=True)

    try:
        tokenizer = AutoTokenizer.from_pretrained(
            MODEL_PATH,
            trust_remote_code=True,
            local_files_only=True,
        )
        model = AutoModelForCausalLM.from_pretrained(
            MODEL_PATH,
            trust_remote_code=True,
            local_files_only=True,
            torch_dtype=torch.float16 if DEVICE == "cuda" else torch.float32,
            device_map="auto" if DEVICE == "cuda" else "cpu",
        )
        # 缓存特殊 token id
        IM_START_ID = tokenizer.convert_tokens_to_ids("<|im_start|>")
        IM_END_ID = tokenizer.convert_tokens_to_ids(IM_END_STR)
        print(f"[启动] 模型加载完成！im_end_id={IM_END_ID}", flush=True)
    except Exception as e:
        print(f"[启动] 模型加载失败: {e}", flush=True)
        sys.exit(1)

    yield
    print("[关闭] 清理资源...", flush=True)


app = FastAPI(
    title="Qwen3-8B Local API",
    version="2.0.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# 请求模型
# ---------------------------------------------------------------------------
class Message(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    model: str
    messages: list[Message]
    temperature: float | None = TEMPERATURE
    max_tokens: int | None = MAX_TOKENS
    stream: bool | None = False
    top_p: float | None = 1.0


# ---------------------------------------------------------------------------
# 路由
# ---------------------------------------------------------------------------
@app.get("/v1/models")
async def list_models():
    """列出可用模型（兼容 OpenAI API）"""
    return {
        "object": "list",
        "data": [{
            "id": DEFAULT_MODEL,
            "object": "model",
            "created": 1700000000,
            "owned_by": "local",
        }]
    }


@app.post("/v1/chat/completions")
async def chat_completions(request: ChatCompletionRequest):
    """聊天补全接口（兼容 OpenAI API）"""
    if model is None or tokenizer is None:
        raise HTTPException(status_code=503, detail="Model not loaded")

    # 构造消息列表
    messages = [{"role": msg.role, "content": msg.content} for msg in request.messages]

    # 使用 Qwen3 ChatML 模板，关闭思考模式
    prompt = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=ENABLE_THINKING,  # 关闭思考提速 3-5 倍
    )

    # 生成
    with torch.no_grad():
        inputs = tokenizer(prompt, return_tensors="pt").to(DEVICE)
        outputs = model.generate(
            **inputs,
            max_new_tokens=request.max_tokens or MAX_TOKENS,
            temperature=request.temperature or TEMPERATURE,
            top_p=request.top_p or 1.0,
            do_sample=request.temperature and request.temperature > 0,
            pad_token_id=tokenizer.eos_token_id,
            eos_token_id=IM_END_ID,
            use_cache=True,
        )

    # 解码生成的 token
    generated_ids = outputs[0][inputs.input_ids.shape[1]:]

    # Qwen3 关闭思考时输出简洁；开启时含有  块需截取之后
    if not ENABLE_THINKING:
        content = tokenizer.decode(generated_ids, skip_special_tokens=True).strip()
    else:
        full_text = tokenizer.decode(generated_ids, skip_special_tokens=False)
        marker = "  "  # fallback
        idx = full_text.find(marker)
        content = (full_text[idx + len(marker):] if idx >= 0 else full_text).strip()

    return {
        "id": f"chatcmpl-{int(time.time())}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": request.model or DEFAULT_MODEL,
        "choices": [{
            "index": 0,
            "message": {
                "role": "assistant",
                "content": content,
            },
            "finish_reason": "stop",
        }],
        "usage": {
            "prompt_tokens": len(inputs.input_ids[0]),
            "completion_tokens": len(generated_ids),
            "total_tokens": len(outputs[0]),
        }
    }


@app.get("/health")
async def health():
    """健康检查"""
    return {
        "status": "ok",
        "model_loaded": model is not None,
        "device": DEVICE,
        "thinking_mode": ENABLE_THINKING,
    }


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "experiments.llm_prior.api_server:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        workers=1,
    )
