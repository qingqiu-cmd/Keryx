"""Curated LLM provider presets for Keryx.

Keryx already speaks the OpenAI Chat Completions protocol.  These presets
make the common providers discoverable and give each one a stable base URL,
API-style hint and API-key environment variable.  They are hints, not a
promise that every model name is current: always override the model when the
provider announces a newer identifier.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LLMProvider:
    id: str
    label: str
    base_url: str
    default_model: str = ""
    api_style: str = "openai"
    api_key_envs: tuple[str, ...] = ()
    local_api_key: str = ""
    docs_url: str = ""
    notes: str = ""
    notes_zh: str = ""


PROVIDERS: dict[str, LLMProvider] = {
    "openai": LLMProvider(
        "openai",
        "OpenAI",
        "https://api.openai.com/v1",
        "gpt-4o-mini",
        api_key_envs=("KERYX_OPENAI_API_KEY", "OPENAI_API_KEY"),
        docs_url="https://platform.openai.com/docs/api-reference",
        notes="Direct OpenAI endpoint; often needs a VPN/proxy from mainland China.",
        notes_zh="OpenAI 直连端点；从中国大陆访问通常需要 VPN 或代理。",
    ),
    "deepseek": LLMProvider(
        "deepseek",
        "DeepSeek",
        "https://api.deepseek.com/v1",
        "deepseek-chat",
        api_key_envs=("KERYX_DEEPSEEK_API_KEY", "DEEPSEEK_API_KEY"),
        docs_url="https://api-docs.deepseek.com/",
        notes="OpenAI-compatible endpoint; the current API also documents newer model names.",
        notes_zh="OpenAI 兼容端点；模型名以 DeepSeek 官方当前文档为准。",
    ),
    "openrouter": LLMProvider(
        "openrouter",
        "OpenRouter",
        "https://openrouter.ai/api/v1",
        "openrouter/free",
        api_key_envs=("KERYX_OPENROUTER_API_KEY", "OPENROUTER_API_KEY"),
        docs_url="https://openrouter.ai/docs/quickstart",
        notes="One key for many vendors; some models are free, paid models use account credit.",
        notes_zh="一个 Key 可访问多家模型；部分模型免费，付费模型使用账户余额。",
    ),
    "anthropic": LLMProvider(
        "anthropic",
        "Anthropic Claude",
        "https://api.anthropic.com/v1",
        "claude-sonnet-4-5",
        api_style="anthropic",
        api_key_envs=("KERYX_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"),
        docs_url="https://platform.claude.com/docs/en/api/messages",
        notes="Uses the Messages API, not Chat Completions; model identifiers change over time.",
        notes_zh="使用 Anthropic Messages API，不是 Chat Completions；模型标识可能更新。",
    ),
    "gemini": LLMProvider(
        "gemini",
        "Google Gemini",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "gemini-2.5-flash",
        api_key_envs=("KERYX_GEMINI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"),
        docs_url="https://ai.google.dev/gemini-api/docs/openai",
        notes="Google's OpenAI-compatible endpoint; often needs a VPN/proxy from mainland China.",
        notes_zh="Google 的 OpenAI 兼容端点；从中国大陆访问通常需要 VPN 或代理。",
    ),
    "siliconflow": LLMProvider(
        "siliconflow",
        "SiliconFlow",
        "https://api.siliconflow.cn/v1",
        "Qwen/Qwen3-Coder-480B-A35B-Instruct",
        api_key_envs=("KERYX_SILICONFLOW_API_KEY", "SILICONFLOW_API_KEY"),
        docs_url="https://docs.siliconflow.cn/",
        notes="OpenAI-compatible; hosted Qwen/DeepSeek model identifiers may change.",
        notes_zh="OpenAI 兼容；托管的 Qwen/DeepSeek 模型标识可能更新。",
    ),
    "dashscope": LLMProvider(
        "dashscope",
        "Alibaba DashScope / Qwen",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "qwen-plus",
        api_key_envs=("KERYX_DASHSCOPE_API_KEY", "DASHSCOPE_API_KEY"),
        docs_url="https://help.aliyun.com/zh/model-studio/",
        notes="OpenAI-compatible mode; model names follow Alibaba Model Studio.",
        notes_zh="OpenAI 兼容模式；模型名遵循阿里云百炼。",
    ),
    "moonshot": LLMProvider(
        "moonshot",
        "Moonshot Kimi",
        "https://api.moonshot.cn/v1",
        "kimi-k2.5",
        api_key_envs=("KERYX_MOONSHOT_API_KEY", "MOONSHOT_API_KEY"),
        docs_url="https://platform.moonshot.cn/docs",
        notes="OpenAI-compatible; use the Kimi model id currently shown in your account.",
        notes_zh="OpenAI 兼容；使用 Kimi 控制台当前显示的模型 ID。",
    ),
    "zhipu": LLMProvider(
        "zhipu",
        "Zhipu GLM",
        "https://open.bigmodel.cn/api/paas/v4",
        "glm-4-flash",
        api_key_envs=("KERYX_ZHIPU_API_KEY", "ZHIPU_API_KEY"),
        docs_url="https://docs.bigmodel.cn/",
        notes="OpenAI-compatible v4 API; current GLM model ids should be set explicitly.",
        notes_zh="OpenAI 兼容 v4 API；请显式填写当前 GLM 模型 ID。",
    ),
    "groq": LLMProvider(
        "groq",
        "Groq",
        "https://api.groq.com/openai/v1",
        "llama-3.3-70b-versatile",
        api_key_envs=("KERYX_GROQ_API_KEY", "GROQ_API_KEY"),
        docs_url="https://console.groq.com/docs/openai",
        notes="OpenAI-compatible; may need a VPN/proxy from mainland China.",
        notes_zh="OpenAI 兼容；从中国大陆访问可能需要 VPN 或代理。",
    ),
    "together": LLMProvider(
        "together",
        "Together AI",
        "https://api.together.xyz/v1",
        "meta-llama/Llama-3.3-70B-Instruct-Turbo",
        api_key_envs=("KERYX_TOGETHER_API_KEY", "TOGETHER_API_KEY"),
        docs_url="https://docs.together.ai/docs/openai-api-compatibility",
        notes="OpenAI-compatible; hosted model ids should be checked in your account.",
        notes_zh="OpenAI 兼容；托管模型 ID 请以账户控制台为准。",
    ),
    "mistral": LLMProvider(
        "mistral",
        "Mistral AI",
        "https://api.mistral.ai/v1",
        "mistral-large-latest",
        api_key_envs=("KERYX_MISTRAL_API_KEY", "MISTRAL_API_KEY"),
        docs_url="https://docs.mistral.ai/api/",
        notes="OpenAI-compatible; may need a VPN/proxy from mainland China.",
        notes_zh="OpenAI 兼容；从中国大陆访问可能需要 VPN 或代理。",
    ),
    "xai": LLMProvider(
        "xai",
        "xAI",
        "https://api.x.ai/v1",
        "grok-3-mini",
        api_key_envs=("KERYX_XAI_API_KEY", "XAI_API_KEY"),
        docs_url="https://docs.x.ai/docs/api-reference",
        notes="OpenAI-compatible; may need a VPN/proxy from mainland China.",
        notes_zh="OpenAI 兼容；从中国大陆访问可能需要 VPN 或代理。",
    ),
    "ollama": LLMProvider(
        "ollama",
        "Ollama (local)",
        "http://127.0.0.1:11434/v1",
        "qwen2.5-coder:3b",
        local_api_key="ollama",
        docs_url="https://docs.ollama.com/openai",
        notes="Local OpenAI-compatible server; no API key required, the placeholder is accepted by Keryx.",
        notes_zh="本地 OpenAI 兼容服务；不需要 API Key，占位密钥会被接受。",
    ),
    "lmstudio": LLMProvider(
        "lmstudio",
        "LM Studio (local)",
        "http://127.0.0.1:1234/v1",
        "local-model",
        local_api_key="lmstudio",
        docs_url="https://lmstudio.ai/docs/app/api/endpoints/openai",
        notes="Start the local server; the placeholder key is accepted by Keryx.",
        notes_zh="启动本地服务即可；占位密钥会被接受。",
    ),
    "vllm": LLMProvider(
        "vllm",
        "vLLM (local)",
        "http://127.0.0.1:8001/v1",
        "local-model",
        local_api_key="local",
        docs_url="https://docs.vllm.ai/en/latest/serving/openai_compatible_server.html",
        notes="Local OpenAI-compatible server; use the served model name.",
        notes_zh="本地 OpenAI 兼容服务；请填写实际服务的模型名。",
    ),
}


def get_provider(provider_id: str | None) -> LLMProvider | None:
    if not provider_id:
        return None
    return PROVIDERS.get(str(provider_id).strip().lower())


def provider_catalog(settings) -> list[dict]:
    """Return safe provider metadata for /api/health (never API key values)."""
    catalog = []
    for preset in PROVIDERS.values():
        key = settings.llm_provider_keys.get(preset.id) if hasattr(settings, "llm_provider_keys") else ""
        if not key and preset.local_api_key:
            key = preset.local_api_key
        same_host = False
        try:
            from urllib.parse import urlparse

            same_host = urlparse(settings.llm_base_url).hostname == urlparse(preset.base_url).hostname
        except Exception:
            same_host = False
        if not key and same_host:
            key = settings.llm_api_key
        catalog.append(
            {
                "id": preset.id,
                "label": preset.label,
                "base_url": preset.base_url,
                "default_model": preset.default_model,
                "api_style": preset.api_style,
                "api_key_envs": list(preset.api_key_envs),
                "docs_url": preset.docs_url,
                "configured": bool(str(key or "").strip()),
                "notes": preset.notes,
            }
        )
    return catalog
