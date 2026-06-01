from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from src.Plan.utils.io import dump_json, ensure_dir


class LLMPlanClient:
    def __init__(self, *, config: dict[str, Any], output_dir: Path) -> None:
        self.config = config
        self.output_dir = output_dir
        ensure_dir(self.output_dir)

    async def complete_json(
        self,
        *,
        task_name: str,
        messages: list[dict[str, str]],
    ) -> dict[str, Any]:
        llm_config = self.config.get("llm", {})
        provider = _required_string(llm_config, "provider").lower()
        api_style = _required_string(llm_config, "api_style").lower()
        model = _required_string(llm_config, "model")
        endpoint = _required_string(llm_config, "endpoint")
        api_key = _resolve_api_key(llm_config)

        request_payload = {
            "provider": provider,
            "api_style": api_style,
            "model": model,
            "endpoint": endpoint,
            "temperature": float(llm_config.get("temperature", 0.0)),
            "messages": messages,
        }
        dump_json(self.output_dir / f"{task_name}_llm_request.json", _redact_request(request_payload))

        if api_style != "openai_chat":
            raise RuntimeError(f"Unsupported LLM api_style: {api_style}")

        raw_response = self._post_chat_completion(
            endpoint=endpoint,
            api_key=api_key,
            payload={
                "model": model,
                "temperature": float(llm_config.get("temperature", 0.0)),
                "messages": messages,
            },
            timeout_seconds=int(llm_config.get("timeout_seconds", 60)),
            max_retries=int(llm_config.get("max_retries", 3)),
        )
        content = _extract_content(raw_response)
        raw_payload = {
            "provider": provider,
            "api_style": api_style,
            "model": model,
            "raw_response": raw_response,
            "content": content,
        }
        dump_json(self.output_dir / f"{task_name}_llm_raw_response.json", raw_payload)

        parsed = parse_json_from_text(content)
        dump_json(self.output_dir / f"{task_name}_llm_parsed_response.json", parsed)
        return parsed

    def _post_chat_completion(
        self,
        *,
        endpoint: str,
        api_key: str,
        payload: dict[str, Any],
        timeout_seconds: int,
        max_retries: int,
    ) -> dict[str, Any]:
        last_error = "provider_request_failed"
        for _ in range(max_retries + 1):
            try:
                request = urllib.request.Request(
                    url=endpoint,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {api_key}",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                    body = response.read().decode("utf-8")
                loaded = json.loads(body)
                if not isinstance(loaded, dict):
                    raise RuntimeError("Invalid provider response shape")
                return loaded
            except TimeoutError:
                last_error = "provider_timeout"
            except urllib.error.HTTPError as exc:
                last_error = f"http_error_{exc.code}"
            except Exception as exc:
                last_error = f"provider_request_failed: {exc}"
        raise RuntimeError(last_error)


def parse_json_from_text(text: str) -> dict[str, Any]:
    cleaned = strip_code_fence(text)
    candidate = extract_json_value(cleaned) or cleaned
    try:
        loaded = json.loads(candidate)
    except Exception as exc:
        raise RuntimeError(f"Invalid JSON output from LLM: {exc}") from exc
    if not isinstance(loaded, dict):
        raise RuntimeError("LLM JSON output must be an object")
    return loaded


def strip_code_fence(text: str) -> str:
    value = text.strip()
    if not value.startswith("```"):
        return value
    lines = value.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def extract_json_value(text: str) -> str | None:
    object_start = text.find("{")
    array_start = text.find("[")
    starts = [idx for idx in (object_start, array_start) if idx != -1]
    if not starts:
        return None
    start = min(starts)
    open_char = text[start]
    close_char = "}" if open_char == "{" else "]"
    end = text.rfind(close_char)
    if end <= start:
        return None
    return text[start : end + 1]


def _extract_content(response_json: dict[str, Any]) -> str:
    choices = response_json.get("choices", [])
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("LLM response has no choices")
    first = choices[0]
    if not isinstance(first, dict):
        raise RuntimeError("LLM response choice must be an object")
    message = first.get("message", {})
    if not isinstance(message, dict):
        raise RuntimeError("LLM response message must be an object")
    content = message.get("content", "")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("LLM response content is empty")
    return content


def _redact_request(payload: dict[str, Any]) -> dict[str, Any]:
    out = dict(payload)
    out["endpoint"] = str(out.get("endpoint", ""))
    return out


def _required_string(config: dict[str, Any], key: str) -> str:
    value = config.get(key)
    if not isinstance(value, str) or not value.strip():
        raise RuntimeError(f"Missing required llm config: {key}")
    return value.strip()


def _resolve_api_key(config: dict[str, Any]) -> str:
    api_key = config.get("api_key")
    api_key_env = config.get("api_key_env")

    if isinstance(api_key, str) and api_key.strip():
        return api_key.strip()

    if isinstance(api_key_env, str) and api_key_env.strip():
        env_value = os.getenv(api_key_env.strip())
        if not env_value:
            raise RuntimeError(f"Missing API key environment variable: {api_key_env.strip()}")
        return env_value

    raise RuntimeError("Missing required llm config: api_key or api_key_env")
