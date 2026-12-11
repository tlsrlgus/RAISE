"""Gemini Developer API adapter. The application executes all tools itself."""
import json

import httpx
from google import genai
from google.genai import errors, types

from rescue_agent import ProviderError

DEFAULT_MODEL = "gemini-3.5-flash-lite"

STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}
GOAL_PROPERTIES = {
    "mode": {"type": "string", "enum": ["optimize", "price_compare", "compatibility"]},
    "game_id": {"type": ["string", "null"]},
    "target_level": {"type": ["string", "null"]},
    "budget_krw": {"type": ["integer", "null"]},
    "unlimited_budget": {"type": "boolean"},
    "pc_ids": STRINGS, "excluded_parts": STRINGS,
    "upgrade_plan": {"type": "object", "additionalProperties": STRING},
    "top_n": {"type": "integer"},
}
NULLABLE_TEXT = {"type": ["string", "null"]}
ASSEMBLY_PROPERTIES = {
    **{k: v for k, v in GOAL_PROPERTIES.items() if k not in ("pc_ids", "excluded_parts", "upgrade_plan")},
    "owned_inventory": {"type": "object", "additionalProperties": NULLABLE_TEXT},
    "locked_options": {"type": "object", "additionalProperties": NULLABLE_TEXT},
    "purchase_conditions": {"type": "object", "additionalProperties": {"type": ["array", "null"], "items": STRING}},
    "compatibility_plan": {"type": "object", "additionalProperties": STRING},
    "runtime_profile": {"type": ["object", "null"], "additionalProperties": STRING},
    "owned_bios": NULLABLE_TEXT,
    "game_id": {"type": "string", "enum": ["valorant", "fortnite"]},
    "target_level": {"type": "string", "enum": ["minimum", "recommended", "high"]},
    "price_kind": {"type": "string", "enum": ["bundle", "gpu", "ram", "storage", "psu", "case"]},
}


class Gemini:
    def __init__(self, api_key, model=DEFAULT_MODEL):
        self.client = genai.Client(api_key=api_key, vertexai=False)
        self.model = model.removeprefix("models/")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.client.close()

    def __call__(self, instructions, payload, timeout, phase):
        if phase == "goal":
            types_allowed = ["goal", "clarify", "unsupported"]
            properties = {"question": STRING, **(ASSEMBLY_PROPERTIES if payload.get("task") == "assembly"
                                                else GOAL_PROPERTIES)}
        elif payload["final_ready"]:
            types_allowed = ["final"]
            properties = {}
        else:
            tools_allowed = payload["available_tools"]
            types_allowed = ["tool", "clarify"]
            properties = {"question": STRING, "tool": {"type": "string", "enum": tools_allowed}}
        schema = {"type": "object", "required": ["type"], "additionalProperties": False,
                  "properties": {"type": {"type": "string", "enum": types_allowed}, **properties}}
        config = types.GenerateContentConfig(
            system_instruction=instructions,
            response_mime_type="application/json",
            response_json_schema=schema,
            temperature=0.2,
            max_output_tokens=2048,
            http_options=types.HttpOptions(timeout=max(1, int(timeout * 1000)),
                                          retry_options=types.HttpRetryOptions(attempts=1)),
        )
        if self.model.startswith("gemini-2.5"):
            config.thinking_config = types.ThinkingConfig(thinking_budget=0)
        try:
            response = self.client.models.generate_content(
                model=self.model, contents=json.dumps(payload, ensure_ascii=False), config=config)
        except errors.APIError as exc:
            code = exc.code
            if code == 429:
                raise ProviderError("Gemini API 사용 한도에 도달했습니다. AI Studio에서 할당량을 확인해 주세요.",
                                    retryable=True) from None
            if code in (401, 403):
                raise ProviderError("Gemini API 키 또는 프로젝트 권한을 확인해 주세요.") from None
            if code == 404:
                raise ProviderError("현재 프로젝트에서 이 모델에 접근할 수 없습니다. GEMINI_MODEL 설정을 확인해 주세요.") from None
            if code == 503:
                raise ProviderError("Gemini 서비스가 일시적으로 응답하지 않습니다 (HTTP 503).",
                                    retryable=True) from None
            if code == 400:
                raise ProviderError("Gemini가 요청을 거절했습니다. API 키와 모델 설정을 확인해 주세요.") from None
            raise ProviderError("Gemini API 응답 오류가 발생했습니다.", retryable=code in (408, 500, 502, 503, 504)) from None
        except (httpx.RequestError, TimeoutError):
            raise ProviderError("Gemini API 연결에 실패했거나 응답 시간이 초과됐습니다.", retryable=True) from None
        try:
            return json.loads(response.text or "")
        except (ValueError, TypeError):
            raise ProviderError("Gemini가 완전한 응답을 반환하지 않았습니다.", retryable=True) from None
