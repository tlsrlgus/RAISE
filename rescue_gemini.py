"""Gemini Developer API adapter. The application executes all tools itself."""
import json

import httpx
from google import genai
from google.genai import errors, types

from rescue_agent import ProviderError, RequestError

DEFAULT_MODEL = "gemini-3.5-flash-lite"

RESPONSE_TYPES = {"goal": ["goal", "clarify", "unsupported"], "action": ["tool", "final", "clarify"]}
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
TOOL_ARGS = {
    "query": STRING, "top_k": {"type": "integer"}, "goal_id": STRING,
    "max_budget": {"type": "integer"}, "excluded_parts": STRINGS, "pc_id": STRING,
    "upgrade_plan": GOAL_PROPERTIES["upgrade_plan"], "build_id": STRING, "rule_ids": STRINGS,
    "candidate_set_id": STRING, "result_id": STRING, "top_n": {"type": "integer"},
}
ACTION_PROPERTIES = {"tool": STRING, "args": {"type": "object", "additionalProperties": False,
                                              "properties": TOOL_ARGS},
                     "reason": STRING, "result_id": STRING, "summary": STRING}


class Gemini:
    def __init__(self, api_key, model=DEFAULT_MODEL):
        self.client = genai.Client(api_key=api_key, vertexai=False)
        self.model = model.removeprefix("models/")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.client.close()

    def __call__(self, instructions, payload, timeout, phase):
        properties = GOAL_PROPERTIES if phase == "goal" else ACTION_PROPERTIES
        schema = {"type": "object", "required": ["type"], "additionalProperties": False,
                  "properties": {"type": {"type": "string", "enum": RESPONSE_TYPES[phase]},
                                 "question": STRING, **properties}}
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
            if code == 400:
                raise ProviderError("Gemini가 요청을 거절했습니다. API 키와 모델 설정을 확인해 주세요.") from None
            raise ProviderError("Gemini API 응답 오류가 발생했습니다.", retryable=code in (408, 500, 502, 503, 504)) from None
        except (httpx.RequestError, TimeoutError):
            raise ProviderError("Gemini API 연결에 실패했거나 응답 시간이 초과됐습니다.", retryable=True) from None
        try:
            return json.loads(response.text or "")
        except (ValueError, TypeError):
            raise RequestError("INVALID_MODEL_JSON") from None
