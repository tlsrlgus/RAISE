"""Gemini 3.5 Flash-Lite: bounded structured decisions, no provider-side tools."""
import json
from math import isfinite
import re
from queue import Empty, SimpleQueue
from threading import Event, Lock, Thread
from time import monotonic, sleep

import httpx
from google import genai
from google.genai import errors, types

from rescue_decisions import INTENT, INTENT_PROMPT
from rescue_dialogue import UI_SCHEMA, UI_PROMPT
from rescue_agent import ProviderError, retry_delay
from rescue_context import compact_goal, compact_action
from rescue_goal_contract import CONTRACT_SLOTS, SLOTS, ASSEMBLY_PROPERTIES, GOAL_CONTRACT_PROMPT, INTEGER, NULLABLE_TEXT, STRING, enum

DEFAULT_MODEL = "gemini-3.5-flash-lite"
REQUEST_INTERVAL_SECONDS = 1.0
MIN_GEMINI_SERVER_TIMEOUT_SECONDS = 10
_request_lock = Lock()
_next_request_at = 0.0
STRINGS = {"type": "array", "items": STRING}
GOAL_PROPERTIES = {
    "mode": {"type": "string", "enum": ["optimize", "price_compare", "compatibility"]},
    "game_id": NULLABLE_TEXT, "target_level": NULLABLE_TEXT,
    "budget_krw": {"type": ["integer", "null"]}, "unlimited_budget": {"type": "boolean"},
    "pc_ids": STRINGS, "excluded_parts": STRINGS,
    "upgrade_plan": {"type": "object", "additionalProperties": STRING}, "top_n": INTEGER,
}



def _wait_for_request_slot(timeout):
    """Pace Gemini calls across turns and sessions in this process."""
    global _next_request_at
    deadline = monotonic() + timeout
    while True:
        with _request_lock:
            now = monotonic()
            delay = max(0.0, _next_request_at - now)
            if delay >= deadline - now:
                raise ProviderError("Gemini 응답 시간이 초과되었습니다.")
            if delay == 0:
                _next_request_at = now + REQUEST_INTERVAL_SECONDS
                return deadline - now
        sleep(delay)


def _record_request_end():
    global _next_request_at
    with _request_lock:
        _next_request_at = monotonic() + REQUEST_INTERVAL_SECONDS


def _quota_retry_delay(error):
    headers = getattr(error.response, "headers", {}) or {}
    fallback = retry_delay(headers)
    body = error.details if isinstance(error.details, dict) else {}
    body = body.get("error", body)
    details = body.get("details") if isinstance(body, dict) else None
    for item in details if isinstance(details, list) else ():
        if not isinstance(item, dict) or item.get("@type") != "type.googleapis.com/google.rpc.RetryInfo":
            continue
        duration = item.get("retryDelay")
        if isinstance(duration, str) and re.fullmatch(r"\d+(?:\.\d+)?s", duration):
            seconds = float(duration[:-1])
            if isfinite(seconds):
                return max(fallback, seconds)
    return fallback


def obj(properties, required=("type",)):
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


ACTION_FIELDS = {"query": STRING, "top_k": INTEGER, "focus": STRING, "target": INTEGER, "top_n": INTEGER}


def tool_fields(allowed, schemas):
    names = {field for tool in allowed for field in schemas[tool]}
    arguments = obj({key: value for key, value in ACTION_FIELDS.items() if key in names}, ())
    return {"tool": enum(*allowed), "arguments": arguments, "reason": STRING}


def schema_for(payload, phase):
    if phase == "dialogue":
        return obj({"type": enum("dialogue"), "message": STRING, "ui": UI_SCHEMA}, ("type", "message"))
    if phase == "goal":
        if payload.get("task") != "assembly":
            return obj({"type": enum("goal", "clarify", "unsupported"), "question": STRING, **GOAL_PROPERTIES})
        slots = set(payload.get("part_slots", SLOTS))
        def scope(schema):
            if isinstance(schema, list):
                return [scope(value) for value in schema]
            if not isinstance(schema, dict):
                return schema
            scoped = {k: scope(v) for k,v in schema.items()}
            if "properties" in scoped:
                scoped["properties"] = {k:v for k,v in scoped["properties"].items()
                                        if k not in CONTRACT_SLOTS or k in slots}
            if "enum" in scoped:
                scoped["enum"] = [v for v in scoped["enum"] if v not in CONTRACT_SLOTS or v in slots]
            return scoped
        fields = {key: scope(value) for key, value in ASSEMBLY_PROPERTIES.items() if key != "consulting"}
        variants = [obj({"type": enum("goal"), **fields, "intent": scope(INTENT), "ui": UI_SCHEMA}, ("type", "intent"))]
        retry_execution = ((payload.get("goal_repair") or {}).get("code") == "INVALID_DEFERRED_EXECUTION"
                           and (payload.get("previous_goal") or {}).get("mode") in
                           ("optimize", "price_compare", "compatibility"))
        if not payload.get("registered_game_mentions") and not retry_execution:
            variants.extend([
                obj({"type": enum("general_diagnosis"), "game": STRING, "symptom_quote": STRING,
                     "message": {**STRING, "maxLength": 350}, "ui": UI_SCHEMA}, ("type", "game", "message")),
                obj({"type": enum("general_purchase"), "game": STRING,
                     "message": {**STRING, "maxLength": 350}, "ui": UI_SCHEMA}, ("type", "game", "message")),
            ])
        variants.extend([
            obj({"type": enum("unsupported") if retry_execution else enum("conversation", "unsupported"), "message": {**STRING, "maxLength": 350}, "ui": UI_SCHEMA},
                ("type", "message")),
        ])
        return {"anyOf": variants}
    if "comparison_options" in payload:
        options = payload["comparison_options"]
        select = {"type": enum("final"),
                  "choice": {"type": "integer", "minimum": 1, "maximum": len(options)}, "message": STRING}
        if not payload["available_tools"]:
            return obj(select, ("type", "choice"))
        search = {"type": enum("tool"), "tool": enum("search_documents"),
                  "arguments": obj({"query": STRING, "top_k": INTEGER}, ("query", "top_k")),
                  "reason": STRING}
        if not options:
            return obj(search, tuple(search))
        return {"anyOf": [obj(select, ("type", "choice")), obj(search, tuple(search))]}
    if payload.get("execute_required"):
        if payload["final_ready"]:
            return obj({"type": enum("final"), "reference": enum(payload["result_reference"]),
                        "message": STRING}, ("type", "reference", "message"))
        count = payload["candidate_count"]
        args = {
            "filter_hardware": {"focus": enum("all", *payload.get("part_slots", SLOTS))},
            "search_documents": {"query": {**STRING, "minLength": 1, "maxLength": 500},
                                 "top_k": {**INTEGER, "minimum": 1, "maximum": 5}},
            "optimize_upgrade": {},
            "check_compatibility": {"target": {**INTEGER, "enum": [0 if payload.get("goal", {}).get("mode") == "compatibility" else 1]}},
            "draw_comparison": {"top_n": {**INTEGER, "minimum": 1, "maximum": count}},
        }
        variants = [
            obj({"type": enum("tool"), "tool": enum(tool), "arguments": obj(args[tool], args[tool]),
                 "reason": {**STRING, "maxLength": 140}}, ("type", "tool", "arguments", "reason"))
            for tool in payload["available_tools"]
        ]
        if len(variants) == 1:
            return variants[0]
        batch = obj({"type": enum("batch"), "actions": {"type": "array",
                    "items": {"anyOf": variants}, "minItems": 2, "maxItems": len(variants)}}, ("type", "actions"))
        return {"anyOf": [*variants, batch]}
    if payload.get("decisions"):
        variants = [obj({"type": enum("clarify", "partial", "propose"), "question": STRING, "ui": UI_SCHEMA},
                        ("type", "question"))]
        if payload["final_ready"]:
            variants.append(obj({"type": enum("final"), "reference": enum(payload["result_reference"]),
                                 "message": STRING},
                                ("type", "reference", "message")))
        allowed = payload["available_tools"]
        if allowed:
            fields = tool_fields(allowed, payload["tool_schemas"])
            single = obj({"type": enum("tool"), **fields}, ("type", "tool", "arguments", "reason"))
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
    single = tool_fields(allowed, payload["tool_schemas"])
    item = obj({"type": enum("tool"), **single}, ("type", "tool", "arguments", "reason"))
    fields = {"type": enum("tool", "clarify", "batch") if len(allowed) > 1 else enum("tool", "clarify"),
              **single, "question": STRING}
    if len(allowed) > 1:
        fields["actions"] = {"type": "array", "items": item, "minItems": 2, "maxItems": 3}
    return obj(fields)


class Gemini:
    supports_dialogue = True
    decision_protocol = True
    adaptive_dialogue = True

    def __init__(self, api_key, model=DEFAULT_MODEL, *, temperature=0.2, max_tokens=2048, thinking_level="high"):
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

    def _stream(self, body, config, phase, timeout):
        """Keep Streamlit updates on its script thread even during a blocking network read."""
        def request():
            return self.client.models.generate_content_stream(model=self.model, contents=body, config=config)

        if self.progress is None:
            yield from request()
            return

        events, cancelled = SimpleQueue(), Event()

        def receive():
            source = None
            try:
                source = request()
                for chunk in source:
                    if cancelled.is_set():
                        return
                    events.put(("chunk", chunk))
            except Exception as exc:
                events.put(("error", exc))
            finally:
                try:
                    close = getattr(source, "close", None)
                    if callable(close):
                        close()
                finally:
                    events.put(("end", None))

        started = monotonic()
        Thread(target=receive, name="gemini-stream", daemon=True).start()
        try:
            while True:
                try:
                    kind, value = events.get(timeout=1)
                except Empty:
                    elapsed = monotonic() - started
                    if elapsed >= timeout:
                        raise TimeoutError
                    self.notify(phase, ("waiting", int(elapsed)))
                    continue
                if kind == "end":
                    return
                if kind == "error":
                    raise value
                yield value
        finally:
            cancelled.set()

    def __call__(self, instructions, payload, timeout, phase):
        data = compact_goal(payload) if phase == "goal" else (dict(payload) if phase == "dialogue" else compact_action(payload))
        schema = schema_for(data, phase)
        if phase == "goal" and data.get("task") == "assembly":
            instructions += "\n" + GOAL_CONTRACT_PROMPT + "\n" + INTENT_PROMPT
        if phase == "dialogue" or (phase == "goal" and data.get("task") == "assembly") or (phase == "action" and data.get("decisions") and not data.get("execute_required") and "comparison_options" not in data):
            instructions += "\n" + UI_PROMPT
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        key = (phase, instructions, body)
        recovery = bool(data.get("goal_repair")) or (self.last_failed and self.last_key == key) or (phase == "action" and
            bool(data.get("observations")) and data["observations"][-1].get("ok") is False)
        level = "low" if recovery and self.thinking_level == "minimal" else self.thinking_level
        cap = min(8192, self.max_tokens * (2 if recovery else 1))
        if phase == "dialogue":
            cap, level = min(cap, 512), "minimal"
        self.last_key, self.last_failed = key, True
        timeout = _wait_for_request_slot(timeout)
        # Keep the local time budget while honoring Gemini's server-side minimum.
        headers = ({"X-Server-Timeout": str(MIN_GEMINI_SERVER_TIMEOUT_SECONDS)}
                   if timeout < MIN_GEMINI_SERVER_TIMEOUT_SECONDS else None)
        config = types.GenerateContentConfig(
            system_instruction=instructions,
            response_mime_type="application/json", response_json_schema=schema,
            temperature=self.temperature, max_output_tokens=cap,
            thinking_config=types.ThinkingConfig(thinking_level=level.upper()),
            http_options=types.HttpOptions(timeout=max(1, int(timeout * 1000)), headers=headers,
                                          retry_options=types.HttpRetryOptions(attempts=1)),
        )
        metric = dict(phase=phase, thinking_level=level, request_chars=len(body), system_chars=len(instructions),
                      input=None, output=None, reasoning=None, first_text_seconds=None, first_chunk_seconds=None)
        self.metrics.append(metric)
        started = monotonic()
        self.notify(phase, "waiting")
        chunks = []
        last_update = 0.0
        finish = None
        stream = None
        try:
            stream = self._stream(body, config, phase, timeout)
            for chunk in stream:
                before = len(chunks)
                elapsed = monotonic() - started
                if elapsed >= timeout:
                    raise TimeoutError
                if metric["first_chunk_seconds"] is None:
                    metric["first_chunk_seconds"] = round(elapsed, 3)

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
                if len(chunks) > before:
                    metric["received"] = metric.get("received", 0) + 1
                    if metric["received"] == 1 or elapsed - last_update >= 0.12 or finish:
                        # Only allowlisted JSON field names become public progress labels.
                        fields = re.findall(r'"(game_targets|game_id|budget_krw|ownership_quotes|owned_inventory|intent|question|arguments|reference|focus)"\s*:', "".join(chunks)[-1024:])
                        self.notify(phase, ("receiving", metric["received"], fields[-1] if fields else ""))
                        last_update = elapsed
            if monotonic() - started >= timeout:
                raise TimeoutError
            if finish == "MAX_TOKENS":
                raise ProviderError("Gemini 출력 한도에 도달했습니다.", retryable=True, delay=0, cause="output")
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
                daily = "perday" in re.sub(r"[_\s]+", "", str(exc).lower())
                raise ProviderError("Gemini API 사용 한도에 도달했습니다. AI Studio 할당량을 확인해 주세요.",
                                    retryable=not daily, delay=_quota_retry_delay(exc), cause="quota") from None
            if code in (401, 403, 404):
                raise ProviderError("Gemini API 키 또는 모델 접근 권한을 확인해 주세요.") from None
            if code == 400:
                raise ProviderError("Gemini 요청 또는 설정이 거절되었습니다 (HTTP 400).") from None
            raise ProviderError(f"Gemini 서비스 응답 오류 (HTTP {code}).", retryable=code in (500, 502, 503, 504),
                                cause="overload" if code == 503 else "service") from None
        except (httpx.TimeoutException, TimeoutError):
            raise ProviderError("Gemini 응답 시간이 초과되었습니다.") from None
        except httpx.RequestError:
            raise ProviderError("Gemini 연결에 실패했습니다.", retryable=True) from None
        except (ValueError, TypeError):
            raise ProviderError("Gemini JSON 응답이 완전하지 않습니다.", retryable=True, delay=0, cause="json") from None
        finally:
            close = getattr(stream, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass  # cleanup must not hide the original result/error
            _record_request_end()
            metric["seconds"] = round(monotonic() - started, 3)
