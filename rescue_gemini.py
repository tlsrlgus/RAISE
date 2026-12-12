"""Gemini 3.5 Flash-Lite: bounded structured decisions, no provider-side tools."""
import json
from time import monotonic

import httpx
from google import genai
from google.genai import errors, types

from rescue_decisions import INTENT, INTENT_PROMPT
from rescue_agent import ProviderError, retry_delay
from rescue_context import compact_goal, compact_action
from rescue_goal_contract import ASSEMBLY_PROPERTIES, GOAL_CONTRACT_PROMPT

DEFAULT_MODEL = "gemini-3.5-flash-lite"
STRING = {"type": "string"}
INTEGER = {"type": "integer"}
STRINGS = {"type": "array", "items": STRING}
NULLABLE_TEXT = {"type": ["string", "null"]}
GOAL_PROPERTIES = {
    "mode": {"type": "string", "enum": ["optimize", "price_compare", "compatibility"]},
    "game_id": NULLABLE_TEXT, "target_level": NULLABLE_TEXT,
    "budget_krw": {"type": ["integer", "null"]}, "unlimited_budget": {"type": "boolean"},
    "pc_ids": STRINGS, "excluded_parts": STRINGS,
    "upgrade_plan": {"type": "object", "additionalProperties": STRING}, "top_n": INTEGER,
}



def obj(properties, required=("type",)):
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


def enum(*items):
    return {"type": "string", "enum": list(items)}



def schema_for(payload, phase):
    if phase == "dialogue":
        return obj({"type": enum("dialogue"), "message": STRING}, ("type", "message"))
    if phase == "goal":
        properties = ASSEMBLY_PROPERTIES if payload.get("task") == "assembly" else GOAL_PROPERTIES
        fields = {"type": enum("goal", "clarify", "unsupported"), "question": STRING, **properties}
        if payload.get("task") == "assembly":
            fields.pop("consulting", None)
            fields["intent"] = INTENT
        return obj(fields)
    if "comparison_options" in payload:
        options = payload["comparison_options"]
        select = {"type": enum("final"),
                  "choice": {"type": "integer", "minimum": 1, "maximum": len(options)}}
        if not payload["available_tools"]:
            return obj(select, ("type", "choice"))
        search = {"type": enum("tool"), "tool": enum("search_documents"),
                  "arguments": obj({"query": STRING, "top_k": INTEGER}, ("query", "top_k")),
                  "reason": STRING}
        if not options:
            return obj(search, tuple(search))
        return {"anyOf": [obj(select, ("type", "choice")), obj(search, tuple(search))]}
    if payload.get("decisions"):
        variants = [obj({"type": enum("clarify", "partial", "propose"), "question": STRING},
                        ("type", "question"))]
        if payload["final_ready"]:
            variants.append(obj({"type": enum("final"), "reference": enum(payload["result_reference"]),
                                 "focus": enum("cost", "reuse", "compatibility", "limitations", "alternatives")},
                                ("type", "reference", "focus")))
        allowed = payload["available_tools"]
        if allowed:
            fields = {"query": STRING, "top_k": INTEGER, "focus": STRING, "target": INTEGER, "top_n": INTEGER}
            names = {k for name in allowed for k in payload["tool_schemas"][name]}
            arguments = obj({k: v for k, v in fields.items() if k in names}, ())
            single = obj({"type": enum("tool"), "tool": enum(*allowed), "arguments": arguments,
                          "reason": STRING}, ("type", "tool", "arguments", "reason"))
            variants.append(single)
            if len(allowed) > 1:
                variants.append(obj({"type": enum("batch"), "actions": {
                    "type": "array", "items": single, "minItems": 2, "maxItems": 3}}, ("type", "actions")))
        # A rejected, unsupported assertion cannot be reissued as a question.
        last = (payload.get("observations") or [{}])[-1]
        if len(variants) > 1 and last.get("error") == "INVALID_QUESTION":
            variants = variants[1:]
        return {"anyOf": variants}
    if payload["final_ready"]:
        return obj({"type": enum("final")})
    allowed = list(dict.fromkeys(payload["available_tools"]))
    if not allowed:
        return obj({"type": enum("clarify"), "question": STRING}, ("type", "question"))
    if "tool_schemas" not in payload:
        return obj({"type": enum("tool", "clarify"), "tool": enum(*allowed), "question": STRING})
    possible = {"query": STRING, "top_k": INTEGER, "focus": STRING, "target": INTEGER, "top_n": INTEGER}
    names = {k for name in allowed for k in payload["tool_schemas"][name]}
    args = obj({k: v for k, v in possible.items() if k in names}, ())
    single = {"tool": enum(*allowed), "arguments": args, "reason": STRING}
    item = obj({"type": enum("tool"), **single}, ("type", "tool", "arguments", "reason"))
    fields = {"type": enum("tool", "clarify", "batch") if len(allowed) > 1 else enum("tool", "clarify"),
              **single, "question": STRING}
    if len(allowed) > 1:
        fields["actions"] = {"type": "array", "items": item, "minItems": 2, "maxItems": 3}
    return obj(fields)


class Gemini:
    supports_dialogue = True
    decision_protocol = True

    def __init__(self, api_key, model=DEFAULT_MODEL, *, temperature=0.2, max_tokens=2048, thinking_level="minimal"):
        if model.removeprefix("models/") != DEFAULT_MODEL:
            raise ValueError("This adapter only uses Gemini 3.5 Flash-Lite")
        if thinking_level not in ("minimal", "low", "medium", "high") or not 256 <= max_tokens <= 8192:
            raise ValueError("Invalid Gemini settings")
        self.model = DEFAULT_MODEL
        self.temperature, self.max_tokens, self.thinking_level = temperature, max_tokens, thinking_level
        self.metrics = []
        self.progress = None
        self.client = genai.Client(api_key=api_key, vertexai=False)
        self.last_key = None
        self.last_failed = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.client.close()

    def notify(self, phase, event):
        if self.progress:
            self.progress(len(self.metrics), phase, event)

    def __call__(self, instructions, payload, timeout, phase):
        data = compact_goal(payload) if phase == "goal" else (dict(payload) if phase == "dialogue" else compact_action(payload))
        schema = schema_for(data, phase)
        if phase == "goal" and data.get("task") == "assembly":
            instructions += "\n" + GOAL_CONTRACT_PROMPT + "\n" + INTENT_PROMPT
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        key = (phase, instructions, body)
        recovery = bool(data.get("goal_repair")) or (self.last_failed and self.last_key == key) or (phase == "action" and
            bool(data.get("observations")) and data["observations"][-1].get("ok") is False)
        level = "low" if recovery and self.thinking_level == "minimal" else self.thinking_level
        cap = min(8192, self.max_tokens * (2 if recovery else 1))
        if phase == "dialogue":
            cap, level = min(cap, 512), "minimal"
        self.last_key, self.last_failed = key, True
        config = types.GenerateContentConfig(
            system_instruction=instructions,
            response_mime_type="application/json", response_json_schema=schema,
            temperature=self.temperature, max_output_tokens=cap,
            thinking_config=types.ThinkingConfig(thinking_level=level.upper()),
            http_options=types.HttpOptions(timeout=max(1, int(timeout * 1000)),
                                          retry_options=types.HttpRetryOptions(attempts=1)),
        )
        metric = dict(phase=phase, thinking_level=level, request_chars=len(body), system_chars=len(instructions),
                      input=None, output=None, reasoning=None, first_text_seconds=None, first_chunk_seconds=None)
        self.metrics.append(metric)
        started = monotonic()
        self.notify(phase, "waiting")
        chunks = []
        finish = None
        stream = None
        try:
            stream = self.client.models.generate_content_stream(model=self.model, contents=body, config=config)
            for chunk in stream:
                elapsed = monotonic() - started
                if elapsed >= timeout:
                    raise TimeoutError
                if metric["first_chunk_seconds"] is None:
                    metric["first_chunk_seconds"] = round(elapsed, 3)
                    self.notify(phase, "receiving")
                usage = getattr(chunk, "usage_metadata", None)
                if usage is not None:
                    for field, attr in (("input", "prompt_token_count"), ("output", "candidates_token_count"), ("reasoning", "thoughts_token_count")):
                        val = getattr(usage, attr, None)
                        if val is not None:
                            metric[field] = val
                for candidate in (getattr(chunk, "candidates", None) or [])[:1]:
                    reason = getattr(candidate, "finish_reason", None)
                    if reason is not None:
                        finish = getattr(reason, "value", reason)
                    for part in (getattr(getattr(candidate, "content", None), "parts", None) or []):
                        text = getattr(part, "text", None)
                        if text and not getattr(part, "thought", False):
                            if metric["first_text_seconds"] is None:
                                metric["first_text_seconds"] = round(elapsed, 3)
                            chunks.append(text)
            if monotonic() - started >= timeout:
                raise TimeoutError
            if finish == "MAX_TOKENS":
                raise ProviderError("Gemini 출력 한도에 도달했습니다.", retryable=True, delay=0)
            if finish != "STOP":
                raise ProviderError("Gemini 응답이 정상 종료되지 않았습니다.")
            answer = json.loads("".join(chunks))
            if not isinstance(answer, dict):
                raise ValueError("not an object")
            # Only fix absent optional clarify fields, never invent tool arguments.
            if phase == "action" and "tool_schemas" in data and answer.get("type") == "clarify":
                answer.setdefault("arguments", {})
                answer.setdefault("reason", "필요한 사용자 조건 확인")
            self.last_failed = False
            return answer
        except errors.APIError as exc:
            code = exc.code
            metric["http_status"] = code
            if code == 429:
                headers = getattr(getattr(exc, "response", None), "headers", {}) or {}
                daily = "perday" in str(exc).replace("_", "").lower()
                raise ProviderError("Gemini API 사용 한도에 도달했습니다. AI Studio 할당량을 확인해 주세요.", retryable=not daily, delay=retry_delay(headers)) from None
            if code in (401, 403, 404):
                raise ProviderError("Gemini API 키 또는 모델 접근 권한을 확인해 주세요.") from None
            if code == 400:
                raise ProviderError("Gemini 요청 또는 설정이 거절되었습니다 (HTTP 400).") from None
            raise ProviderError(f"Gemini 서비스 응답 오류 (HTTP {code}).", retryable=code in (500, 502, 503, 504)) from None
        except (httpx.TimeoutException, TimeoutError):
            raise ProviderError("Gemini 응답 시간이 초과되었습니다.") from None
        except httpx.RequestError:
            raise ProviderError("Gemini 연결에 실패했습니다.", retryable=True) from None
        except (ValueError, TypeError):
            raise ProviderError("Gemini JSON 응답이 완전하지 않습니다.", retryable=True, delay=0) from None
        finally:
            close = getattr(stream, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass  # cleanup must not hide the original result/error
            metric["seconds"] = round(monotonic() - started, 3)
