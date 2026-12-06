"""LLM providers: Gemini, OpenAI-compatible, Anthropic, Ollama, local HF, or none.

Every generation in PROSPECT goes through this module, so token counts, cost,
latency and failures are recorded uniformly and the evaluation harness can swap
models without touching product code.

Selection is controlled by ``PROSPECT_LLM``:

* ``gemini``      Google Gemini through ``google-genai`` (primary product model)
* ``openai``      any OpenAI-compatible ``/chat/completions`` endpoint
* ``openrouter``  OpenRouter's OpenAI-compatible endpoint
* ``anthropic``   Anthropic Messages API
* ``ollama``      a local Ollama server (T3 open-source alternative)
* ``hf``          an in-process Hugging Face causal LM
* ``none``        deterministic fallbacks only
* ``auto``        Gemini -> OpenAI-compatible -> OpenRouter -> Ollama -> HF -> none

A provider failure never takes the product down: ``generate`` returns an
``LLMResult`` with ``ok=False`` and empty text, and callers fall back to the
deterministic path.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass

from . import config, tracing


@dataclass
class LLMResult:
    text: str
    model: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    ok: bool = True
    error: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def parse_json(text: str) -> dict:
    """Extract the first JSON object, tolerating fences and trailing commas."""
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    start = text.find("{")
    if start == -1:
        raise ValueError("no JSON object in model output")
    depth, end = 0, -1
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end == -1:
        raise ValueError("unbalanced JSON in model output")
    blob = text[start:end]
    blob = re.sub(r",\s*([}\]])", r"\1", blob)
    return json.loads(blob)


def _price(model: str) -> dict:
    if model in config.PRICE:
        return config.PRICE[model]
    for key, value in config.PRICE.items():
        if key and key in model:
            return value
    return config.PRICE["local"]


def _post_json(url: str, body: dict, headers: dict, timeout: float) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


class BaseProvider:
    name = "base"
    model = ""

    def _call(
        self,
        prompt: str,
        system: str,
        max_tokens: int,
        json_mode: bool,
    ) -> tuple[str, int, int]:
        raise NotImplementedError

    def generate(
        self,
        prompt: str,
        system: str = "",
        max_tokens: int = config.HF_MAX_NEW_TOKENS,
        json_mode: bool = False,
    ) -> LLMResult:
        started = time.perf_counter()
        last_error = ""
        for attempt in range(max(0, config.LLM_MAX_RETRIES) + 1):
            try:
                text, tin, tout = self._call(prompt, system, max_tokens, json_mode)
                latency = (time.perf_counter() - started) * 1000
                price = _price(self.model)
                cost = tin / 1e6 * price["input"] + tout / 1e6 * price["output"]
                result = LLMResult(
                    text=text or "",
                    model=self.model,
                    provider=self.name,
                    input_tokens=int(tin),
                    output_tokens=int(tout),
                    cost_usd=round(cost, 6),
                    latency_ms=round(latency, 1),
                    ok=bool(text),
                )
                tracing.record(
                    kind="llm",
                    name="generate",
                    provider=self.name,
                    model=self.model,
                    latency_ms=result.latency_ms,
                    input_tokens=result.input_tokens,
                    output_tokens=result.output_tokens,
                    cost_usd=result.cost_usd,
                    ok=result.ok,
                    error="" if result.ok else "empty completion",
                    metadata={"json_mode": json_mode, "max_tokens": max_tokens},
                )
                return result
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < config.LLM_MAX_RETRIES:
                    time.sleep(min(6.0, 1.2 * (2**attempt)))
        latency = (time.perf_counter() - started) * 1000
        tracing.record(
            kind="llm",
            name="generate",
            provider=self.name,
            model=self.model,
            latency_ms=latency,
            ok=False,
            error=last_error,
            metadata={"json_mode": json_mode},
        )
        return LLMResult(
            text="",
            model=self.model,
            provider=self.name,
            latency_ms=round(latency, 1),
            ok=False,
            error=last_error,
        )


class GeminiProvider(BaseProvider):
    name = "gemini"

    def __init__(self, model: str = config.GEMINI_MODEL, api_key: str | None = None):
        from google import genai
        from google.genai import types

        self.types = types
        self.model = model
        self.client = genai.Client(api_key=api_key or config.GEMINI_API_KEY)

    def _call(self, prompt, system, max_tokens, json_mode):
        cfg = self.types.GenerateContentConfig(
            system_instruction=system or None,
            temperature=config.LLM_TEMPERATURE,
            max_output_tokens=max_tokens,
            response_mime_type="application/json" if json_mode else "text/plain",
        )
        resp = self.client.models.generate_content(
            model=self.model, contents=prompt, config=cfg
        )
        usage = getattr(resp, "usage_metadata", None)
        tin = int(getattr(usage, "prompt_token_count", 0) or 0)
        tout = int(getattr(usage, "candidates_token_count", 0) or 0)
        return (resp.text or ""), tin, tout


class OpenAICompatProvider(BaseProvider):
    """OpenAI, OpenRouter, vLLM, LM Studio or any compatible gateway."""

    name = "openai"

    def __init__(
        self,
        model: str = config.LLM_MODEL,
        api_key: str = config.LLM_API_KEY,
        base_url: str = config.LLM_BASE_URL,
        name: str = "openai",
    ):
        self.model = model
        self.api_key = api_key
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.name = name

    def _call(self, prompt, system, max_tokens, json_mode):
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": config.LLM_TEMPERATURE,
            "max_tokens": max_tokens,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if "openrouter.ai" in self.base_url:
            headers.update(
                {
                    "HTTP-Referer": "https://prospect.local",
                    "X-Title": "PROSPECT AI-4009",
                }
            )
        data = _post_json(
            f"{self.base_url}/chat/completions", body, headers, config.LLM_TIMEOUT
        )
        choices = data.get("choices") or []
        text = ""
        if choices:
            message = choices[0].get("message") or {}
            text = message.get("content") or ""
            if isinstance(text, list):
                text = "".join(part.get("text", "") for part in text if isinstance(part, dict))
        usage = data.get("usage") or {}
        return text, int(usage.get("prompt_tokens", 0) or 0), int(
            usage.get("completion_tokens", 0) or 0
        )


class AnthropicProvider(BaseProvider):
    name = "anthropic"

    def __init__(self, model: str = "claude-3-5-haiku-latest", api_key: str | None = None):
        self.model = model
        self.api_key = api_key or __import__("os").getenv("ANTHROPIC_API_KEY", "")

    def _call(self, prompt, system, max_tokens, json_mode):
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": config.LLM_TEMPERATURE,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            body["system"] = system
        data = _post_json(
            "https://api.anthropic.com/v1/messages",
            body,
            {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
            config.LLM_TIMEOUT,
        )
        text = "".join(
            block.get("text", "")
            for block in data.get("content", [])
            if block.get("type") == "text"
        )
        usage = data.get("usage") or {}
        return text, int(usage.get("input_tokens", 0) or 0), int(
            usage.get("output_tokens", 0) or 0
        )


class OllamaProvider(BaseProvider):
    name = "ollama"

    def __init__(self, model: str = config.OLLAMA_MODEL, host: str = config.OLLAMA_HOST):
        self.model = model
        self.host = host.rstrip("/")

    def _call(self, prompt, system, max_tokens, json_mode):
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": config.LLM_TEMPERATURE, "num_predict": max_tokens},
        }
        if json_mode:
            body["format"] = "json"
        data = _post_json(f"{self.host}/api/chat", body, {}, config.LLM_TIMEOUT)
        text = (data.get("message") or {}).get("content", "")
        return text, int(data.get("prompt_eval_count", 0) or 0), int(
            data.get("eval_count", 0) or 0
        )


class HFProvider(BaseProvider):
    name = "hf"

    def __init__(self, model_name: str | None = None):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        if model_name is None:
            model_name = config.HF_MODEL_GPU if self.device == "cuda" else config.HF_MODEL_CPU
        self.model = model_name
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        kwargs: dict = {"device_map": "auto" if self.device == "cuda" else None}
        if self.device == "cuda" and "7B" in model_name:
            from transformers import BitsAndBytesConfig

            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=torch.float16,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True,
            )
        else:
            kwargs["dtype"] = torch.float16 if self.device == "cuda" else torch.float32
        self.lm = AutoModelForCausalLM.from_pretrained(model_name, **kwargs)
        self.lm.eval()

    def _call(self, prompt, system, max_tokens, json_mode):
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        text = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self.tokenizer(text, return_tensors="pt").to(self.lm.device)
        with self.torch.inference_mode():
            out = self.lm.generate(
                **inputs,
                max_new_tokens=max_tokens,
                do_sample=config.LLM_TEMPERATURE > 0,
                temperature=max(config.LLM_TEMPERATURE, 0.01),
                top_p=0.9,
                repetition_penalty=1.05,
                pad_token_id=self.tokenizer.eos_token_id,
            )
        gen = out[0][inputs["input_ids"].shape[1] :]
        decoded = self.tokenizer.decode(gen, skip_special_tokens=True).strip()
        return decoded, int(inputs["input_ids"].shape[1]), int(gen.shape[0])


_PROVIDER: BaseProvider | None = None
_PROVIDER_TRIED = False
_LAST_ERROR = ""


def reset_provider() -> None:
    global _PROVIDER, _PROVIDER_TRIED, _LAST_ERROR
    _PROVIDER = None
    _PROVIDER_TRIED = False
    _LAST_ERROR = ""


def _ollama_available() -> bool:
    try:
        with urllib.request.urlopen(f"{config.OLLAMA_HOST.rstrip('/')}/api/tags", timeout=1.5):
            return True
    except Exception:  # noqa: BLE001
        return False


def _build(choice: str) -> BaseProvider | None:
    global _LAST_ERROR
    if choice == "gemini":
        if not config.GEMINI_API_KEY:
            _LAST_ERROR = "GEMINI_API_KEY is not set"
            return None
        try:
            return GeminiProvider()
        except Exception as exc:  # noqa: BLE001
            _LAST_ERROR = f"Gemini unavailable: {exc}"
            return None
    if choice == "openai":
        if not (config.LLM_API_KEY and config.LLM_BASE_URL):
            _LAST_ERROR = "PROSPECT_LLM_API_KEY / PROSPECT_LLM_BASE_URL are not set"
            return None
        return OpenAICompatProvider()
    if choice == "openrouter":
        if not config.OPENROUTER_API_KEY:
            _LAST_ERROR = "OPENROUTER_API_KEY is not set"
            return None
        return OpenAICompatProvider(
            model=config.OPENROUTER_MODEL,
            api_key=config.OPENROUTER_API_KEY,
            base_url=config.OPENROUTER_BASE_URL,
            name="openrouter",
        )
    if choice == "anthropic":
        import os

        if not os.getenv("ANTHROPIC_API_KEY"):
            _LAST_ERROR = "ANTHROPIC_API_KEY is not set"
            return None
        return AnthropicProvider()
    if choice == "ollama":
        if not _ollama_available():
            _LAST_ERROR = f"Ollama not reachable at {config.OLLAMA_HOST}"
            return None
        return OllamaProvider()
    if choice == "hf":
        try:
            return HFProvider()
        except Exception as exc:  # noqa: BLE001
            _LAST_ERROR = f"local model unavailable: {exc}"
            return None
    return None


def get_provider() -> BaseProvider | None:
    """Return a usable provider, or None so callers use deterministic fallbacks."""
    global _PROVIDER, _PROVIDER_TRIED, _LAST_ERROR
    if _PROVIDER_TRIED:
        return _PROVIDER
    _PROVIDER_TRIED = True
    choice = config.LLM_PROVIDER.lower().strip()
    if choice in ("none", "extractive", "offline", "deterministic"):
        return None
    order = (
        ["gemini", "openai", "openrouter", "ollama", "hf"]
        if choice == "auto"
        else [choice]
    )
    errors = []
    for candidate in order:
        provider = _build(candidate)
        if provider is not None:
            _PROVIDER = provider
            return provider
        if _LAST_ERROR:
            errors.append(_LAST_ERROR)
            _LAST_ERROR = ""
    _LAST_ERROR = "; ".join(errors)
    if choice != "auto" or errors:
        print(f"[llm] no model provider available: {_LAST_ERROR or 'disabled'}")
    return None


def provider_label() -> str:
    p = get_provider()
    return f"{p.name}:{p.model}" if p else "deterministic"


def provider_status() -> dict:
    """Describe configuration without downloading or loading a model."""
    return {
        "choice": config.LLM_PROVIDER,
        "gemini_key": bool(config.GEMINI_API_KEY),
        "openai_key": bool(config.LLM_API_KEY),
        "openrouter_key": bool(config.OPENROUTER_API_KEY),
        "anthropic_key": bool(__import__("os").getenv("ANTHROPIC_API_KEY")),
        "ollama": _ollama_available(),
        "last_error": _LAST_ERROR,
        "model": {
            "gemini": config.GEMINI_MODEL,
            "openai": config.LLM_MODEL,
            "openrouter": config.OPENROUTER_MODEL,
            "ollama": config.OLLAMA_MODEL,
        },
    }
