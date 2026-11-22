"""LLM providers: Gemini (primary), local Hugging Face (Qwen), or none.

Every generation in PROSPECT goes through this module, so token counts, cost
and latency are recorded uniformly and the evaluation harness can swap models.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass

from . import config


@dataclass
class LLMResult:
    text: str
    model: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0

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


class BaseProvider:
    name = "base"
    model = ""

    def generate(
        self,
        prompt: str,
        system: str = "",
        max_tokens: int = config.HF_MAX_NEW_TOKENS,
        json_mode: bool = False,
    ) -> LLMResult:
        raise NotImplementedError


class GeminiProvider(BaseProvider):
    name = "gemini"

    def __init__(self, model: str = config.GEMINI_MODEL, api_key: str | None = None):
        from google import genai
        from google.genai import types

        self.types = types
        self.model = model
        self.client = genai.Client(api_key=api_key or config.GEMINI_API_KEY)

    def generate(self, prompt, system="", max_tokens=config.HF_MAX_NEW_TOKENS, json_mode=False):
        t0 = time.perf_counter()
        cfg = self.types.GenerateContentConfig(
            system_instruction=system or None,
            temperature=config.LLM_TEMPERATURE,
            max_output_tokens=max_tokens,
            response_mime_type="application/json" if json_mode else "text/plain",
        )
        resp = self.client.models.generate_content(
            model=self.model, contents=prompt, config=cfg
        )
        latency = (time.perf_counter() - t0) * 1000
        usage = getattr(resp, "usage_metadata", None)
        tin = int(getattr(usage, "prompt_token_count", 0) or 0)
        tout = int(getattr(usage, "candidates_token_count", 0) or 0)
        price = config.PRICE.get(self.model, config.PRICE["local"])
        cost = tin / 1e6 * price["input"] + tout / 1e6 * price["output"]
        return LLMResult(
            text=resp.text or "",
            model=self.model,
            provider=self.name,
            input_tokens=tin,
            output_tokens=tout,
            cost_usd=round(cost, 6),
            latency_ms=round(latency, 1),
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

    def generate(self, prompt, system="", max_tokens=config.HF_MAX_NEW_TOKENS, json_mode=False):
        t0 = time.perf_counter()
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
        latency = (time.perf_counter() - t0) * 1000
        return LLMResult(
            text=decoded,
            model=self.model,
            provider=self.name,
            input_tokens=int(inputs["input_ids"].shape[1]),
            output_tokens=int(gen.shape[0]),
            cost_usd=0.0,
            latency_ms=round(latency, 1),
        )


_PROVIDER: BaseProvider | None = None
_PROVIDER_TRIED = False


def get_provider() -> BaseProvider | None:
    """Return a usable provider, or None so callers can use deterministic fallbacks."""
    global _PROVIDER, _PROVIDER_TRIED
    if _PROVIDER_TRIED:
        return _PROVIDER
    _PROVIDER_TRIED = True
    choice = config.LLM_PROVIDER.lower()
    if choice in ("auto", "gemini") and config.GEMINI_API_KEY:
        try:
            _PROVIDER = GeminiProvider()
            return _PROVIDER
        except Exception as exc:  # noqa: BLE001
            print(f"[llm] Gemini unavailable: {exc}")
            if choice == "gemini":
                return None
    if choice in ("auto", "hf", "local"):
        try:
            _PROVIDER = HFProvider()
            return _PROVIDER
        except Exception as exc:  # noqa: BLE001
            print(f"[llm] local model unavailable: {exc}")
    return None


def provider_label() -> str:
    p = get_provider()
    return f"{p.name}:{p.model}" if p else "deterministic"
