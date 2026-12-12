"""Private, direct-use EXAONE client. Message history lives only for one task."""
import json
import logging
from uuid import uuid4
import threading
import time

import httpx

from rescue_agent import ProviderError, retry_delay


LIMIT_HEADERS = [f"x-{window}-rate-limit{suffix}" for window in ("second", "minute", "day")
                 for suffix in ("", "-remaining")] + ["retry-after", "retry-after-ms"]
_active = threading.Lock()
_pacing = threading.Lock()
logger = logging.getLogger("streamlit.rescue.exaone")
_next_request = 0.0


class Exaone:
    def __init__(self, api_key, model="k-exaone", *, effort="max", max_tokens=32768,
                 temperature=1.0, transport=None):
        if model != "k-exaone" or effort not in ("max", "high", "low") or not 1 <= max_tokens < 1048576:
            raise ValueError("Invalid EXAONE configuration")
        self.client = httpx.Client(base_url="https://api.exaone.ai/v1/",
                                   headers={"Authorization": "Bearer " + api_key}, transport=transport)
        self.options = dict(model=model, temperature=temperature, top_p=0.95, max_tokens=max_tokens,
                            reasoning_effort=effort, chat_template_kwargs={"preserve_thinking": True})
        self.messages = []
        self.metrics = []
        self.trace = uuid4().hex[:10]
        self.progress = None
        self.phase = "probe"
        self.sent_observations = 0

    def notify(self, event):
        if self.progress:
            self.progress(len(self.metrics), self.phase, event)

    def __enter__(self):
        if not _active.acquire(blocking=False):
            self.client.close()
            raise ProviderError("EXAONE에서 이전 상담을 처리하고 있어요. 완료 후 다시 보내주세요.")
        return self

    def __exit__(self, *exc):
        try:
            self.messages.clear()
            self.client.close()
        finally:
            _active.release()

    def read_stream(self, response, end, started, metric):
        chunks = []
        reasoning = []
        finish = None
        usage = {}
        for line in response.iter_lines():
            if time.monotonic() >= end:
                raise TimeoutError
            if self.progress and time.monotonic() - started >= metric.get("next_update", 5):
                self.notify("receiving")
                metric["next_update"] = time.monotonic() - started + 5
            if not line.startswith("data:"):
                continue
            encoded = line[5:].strip()
            if encoded == "[DONE]":
                break
            event = json.loads(encoded)
            if "first_seconds" not in metric:
                metric["first_seconds"] = round(time.monotonic() - started, 3)
                self.notify("receiving")
            if event.get("usage"):
                usage = event["usage"]
            for choice in event.get("choices", []):
                delta = choice.get("delta") or {}
                if delta.get("tool_calls"):
                    raise ProviderError("EXAONE 도구 요청 형식을 확인해 주세요.")
                chunks.append(delta.get("content") or "")
                reasoning.append(delta.get("reasoning_content") or "")
                finish = choice.get("finish_reason") or finish
        if not finish:
            raise ProviderError("EXAONE 응답이 중단됐습니다.")
        message = dict(content="".join(chunks), reasoning_content="".join(reasoning))
        return dict(usage=usage, choices=[dict(message=message, finish_reason=finish)])

    def request(self, messages, timeout, **options):
        global _next_request
        end = time.monotonic() + timeout
        with _pacing:
            delay = max(0, _next_request - time.monotonic())
            if time.monotonic() + delay >= end:
                raise TimeoutError
            time.sleep(delay)
            _next_request = time.monotonic() + 1
        started = time.monotonic()
        metric = {}
        self.metrics.append(metric)
        self.notify("waiting")
        logger.info("run=%s call=%d phase=%s start", self.trace, len(self.metrics), self.phase)
        try:
            with self.client.stream("POST", "chat/completions", timeout=min(60, max(.01, end - started)),
                                    json={**self.options, "messages": messages, **options}) as response:
                metric["status"] = response.status_code
                if response.status_code == 200:
                    if "text/event-stream" in response.headers.get("content-type", ""):
                        data = self.read_stream(response, end, started, metric)
                    else:
                        response.read()
                        data = response.json()
        except (httpx.TimeoutException, TimeoutError):
            step = "조건 확인" if self.phase == "goal" else "도구 선택"
            state = "응답 생성 중" if "first_seconds" in metric else "첫 응답 대기 중"
            raise ProviderError(f"EXAONE {len(self.metrics)}번째 호출({step})에서 {state} "
                                f"{time.monotonic()-started:.0f}초가 지나 중단했어요.") from None
        except httpx.RequestError:
            raise ProviderError("EXAONE 연결 실패", retryable=True) from None
        except (ValueError, TypeError, AttributeError):
            raise ProviderError("EXAONE 응답 형식 오류", retryable=True) from None
        finally:
            metric["seconds"] = round(time.monotonic() - started, 3)
            logger.info("run=%s call=%d status=%s first=%s elapsed=%s", self.trace, len(self.metrics),
                        metric.get("status"), metric.get("first_seconds"), metric["seconds"])
        headers = response.headers
        code = response.status_code
        metric.update(status=code, limits={name: headers.get(name) for name in LIMIT_HEADERS})
        if code == 429:
            daily = headers.get("x-day-rate-limit-remaining") == "0"
            delay = retry_delay(headers)
            with _pacing:
                _next_request = max(_next_request, time.monotonic() + delay)
            raise ProviderError("EXAONE 일일 한도 소진" if daily else "EXAONE 호출 한도 초과",
                                retryable=not daily, delay=delay)
        if code in (401, 403):
            raise ProviderError("EXAONE 키 만료 여부와 접근 권한을 확인해 주세요.")
        if code != 200:
            raise ProviderError(f"EXAONE HTTP {code}", retryable=code >= 500 or code == 408)
        try:
            usage = data.get("usage") or {}
            metric.update(input=usage.get("prompt_tokens"), output=usage.get("completion_tokens"),
                          reasoning=usage.get("reasoning_tokens", (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")))
            choice = data["choices"][0]
            if choice["finish_reason"] == "length":
                raise ProviderError("EXAONE 출력 한도에 도달했습니다.")
            if choice["finish_reason"] not in ("stop", "tool_calls"):
                raise ProviderError("EXAONE 응답이 중단됐습니다.", retryable=True)
            return choice["message"]
        except (ValueError, TypeError, AttributeError, KeyError, IndexError):
            raise ProviderError("EXAONE 응답 형식 오류", retryable=True) from None

    def __call__(self, instructions, payload, timeout, phase):
        # Resend the assistant turns and the corresponding observations in order.
        content = dict(payload)
        if phase == "goal" and payload.get("task") == "assembly":
            # Preserve the listing-to-model mapping for explicit purchase requests.
            content["purchase_options"] = {
                slot: [{k: v for k, v in row.items() if k != "name"} for row in rows]
                for slot, rows in payload.get("purchase_options", {}).items()
            }
            content["output_fields"] = ["mode", "game_id", "target_level", "budget_krw", "unlimited_budget",
                                        "owned_inventory", "ownership_quotes", "change_quotes", "owned_bios",
                                        "locked_options", "purchase_conditions", "price_kind", "top_n",
                                        "compatibility_plan", "runtime_profile", "consulting"]
        if phase == "action":
            instructions += """
현재 사용 가능한 도구 중 결과를 기다리지 않고 결정할 수 있는 독립 행동이 여러 개면 한 번에 묶어라.
{"type":"batch","actions":[도구 행동 객체, 도구 행동 객체]} 형식이다. 각 객체에 type=tool, tool, arguments, reason을 넣는다.
검색 시 남은 주제의 핵심 단어를 모아 한 번에 검색한다. 판단은 간결하게 한다."""
            content["observations"] = []
            for observation in payload["observations"][self.sent_observations:]:
                data = dict(observation.get("data") or {}) if isinstance(observation, dict) else {}
                if "hits" in data:
                    data["hits"] = [dict(topic=hit["topic"], passage=hit["passage"],
                                         evidence=[(r["rule_id"], r["value"], r["unit"]) for r in hit["evidence"]])
                                    for hit in data["hits"]]
                content["observations"].append(dict(observation, data=data) if isinstance(observation, dict) else observation)

        turn = {"role": "user", "content": json.dumps(content, ensure_ascii=False)}
        system = {"role": "system", "content": instructions + "\nJSON 객체 하나만 출력한다."}
        self.phase = phase
        message = self.request([system, *self.messages, turn], timeout,
                               stream=True, stream_options={"include_usage": True})
        try:
            if message.get("tool_calls"):
                raise ProviderError("JSON 모드에서 지원하지 않는 도구 호출입니다.")
            answer = message["content"].split("</think>")[-1].strip()
            action = json.loads(answer)
            if not isinstance(action, dict):
                raise ValueError
        except (TypeError, ValueError, KeyError, AttributeError):
            raise ProviderError("EXAONE JSON 응답 오류", retryable=True) from None
        assistant = {k: message[k] for k in ("content", "reasoning_content") if k in message}
        self.messages.extend([turn, {"role": "assistant", **assistant}])
        self.sent_observations = len(payload.get("observations", []))
        return action
