"""What the stand-in for OpenAI refuses, in the real API's own words.

A request to the Responses API (`refuses`: a field of Anthropic's own, a model it does not have, a
namespace under a reserved name, a tool output with no call in front of it), to the Images API
(`_picture_refuses`) and to the Decisions API (`_decision_refuses`), the models, sizes and names each
knows, and `_error`, the shape every refusal has. Used by the routes in `fake_openai.py` and
`fake_openai_pictures.py`.
"""
from __future__ import annotations

import re

from fastapi.responses import JSONResponse

MODEL = "gpt-6-luna"
#: The small models Synapse asks for a structured answer, as its decision model (`numbers.decision_model`):
#: automatic recall's reading of each message (`autorecall.ask`). They take no reasoning effort.
SMALL_MODELS = ("gpt-4.1-mini", "gpt-4.1-nano")

EFFORTS = ("none", "low", "medium", "high", "xhigh", "max")
DESCRIPTION_MAX = 1024
_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
#: The namespace names the real API refuses, asked of it one by one on
#: 26 September 2026: "Function 'web.look_into' is not allowed in reserved
#: namespace 'web'." `functions`, `container`, `mcp`, `tools`, `openai` and
#: every name Rouh uses now were accepted.
RESERVED = ("web", "browser", "python", "file_search", "computer", "image_gen",
            "multi_tool_use")
ANTHROPIC_FIELDS = ("system", "messages", "max_tokens", "input_schema", "cache_control",
                    "output_config", "thinking", "allowed_callers")


def _error(status: int, message: str, *, kind: str = "invalid_request_error",
           code: str | None = None, param: str | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={
        "error": {"message": message, "type": kind, "param": param, "code": code}})


def refuses(body: dict) -> tuple[int, str, str | None] | None:
    """What the real API would refuse in this request, or None."""
    stray = [k for k in ANTHROPIC_FIELDS if k in body]
    if stray:
        return 400, f"Unknown parameter: '{stray[0]}'.", "unknown_parameter"
    from ..config import OPENAI_CHOICES

    # Any of OpenAI's models on Rouh's list answers, as the real API does for a key that has them:
    # a blind comparison or a double call asks Smart's OpenAI model too (`rouh/modelvotes.py`).
    if body.get("model") != MODEL and body.get("model") not in SMALL_MODELS \
            and body.get("model") not in {m for m, _ in OPENAI_CHOICES}:
        return 404, f"The model `{body.get('model')}` does not exist or you do not have access to it.", "model_not_found"
    effort = (body.get("reasoning") or {}).get("effort", "medium")
    if effort not in EFFORTS:
        return 400, f"Invalid value: '{effort}'. Supported values are: {', '.join(EFFORTS)}.", "invalid_value"
    if effort != "none" and any(k in body for k in ("temperature", "top_p")):
        return 400, "Unsupported parameter: 'temperature' is not supported with this model.", "unsupported_parameter"
    deferred = False
    searching = False
    for n, tool in enumerate(body.get("tools") or []):
        if any(k in tool for k in ANTHROPIC_FIELDS):
            return 400, f"Unknown parameter: 'tools[{n}].{[k for k in ANTHROPIC_FIELDS if k in tool][0]}'.", "unknown_parameter"
        kind = tool.get("type")
        if kind == "web_search":
            continue
        if kind == "tool_search":
            searching = True
            continue
        inner = [tool]
        if kind == "namespace":
            if not _NAME.match(str(tool.get("name") or "")) or not tool.get("tools"):
                return 400, f"Invalid 'tools[{n}]': a namespace needs a name and tools.", "invalid_value"
            inner = tool["tools"]
            if tool["name"] in RESERVED:
                first = next((fn.get("name") for fn in inner if isinstance(fn, dict)), "")
                return 400, (f"Invalid Value: 'tools'. Function '{tool['name']}.{first}' is not "
                             f"allowed in reserved namespace '{tool['name']}'."), None
        elif kind != "function":
            return 400, f"Invalid value: '{kind}'. Supported values are: 'function', 'namespace', 'tool_search', 'web_search', ...", "invalid_value"
        for fn in inner:
            if fn.get("type") != "function":
                return 400, f"Invalid 'tools[{n}]': a namespace holds functions.", "invalid_value"
            if not _NAME.match(str(fn.get("name") or "")):
                return 400, f"Invalid 'tools[{n}].name': string does not match pattern.", "invalid_value"
            params = fn.get("parameters") or {}
            if params.get("type") != "object":
                return 400, f"Invalid schema for function '{fn.get('name')}': schema must be a JSON Schema of 'type: \"object\"'.", "invalid_function_parameters"
            deferred = deferred or bool(fn.get("defer_loading"))
    if deferred and not searching:
        return 400, "Deferred tools need a tool_search tool to load them.", "invalid_value"
    items = body.get("input") or []
    if isinstance(items, str):
        return None
    called: set[str] = set()
    searched: set[str] = set()
    reasoned = False
    for n, item in enumerate(items):
        if not isinstance(item, dict):
            return 400, f"Invalid 'input[{n}]'.", "invalid_type"
        if any(k in item for k in ("cache_control",)):
            return 400, f"Unknown parameter: 'input[{n}].cache_control'.", "unknown_parameter"
        kind = item.get("type") or ("message" if "role" in item else "")
        if kind == "reasoning":
            if not item.get("encrypted_content"):
                return 404, (f"Item with id '{item.get('id')}' not found. Items are not persisted "
                             "when `store` is set to false."), None
            reasoned = True
        elif kind == "function_call":
            if str(item.get("id") or "").startswith("fc_luna") and not reasoned:
                return 400, (f"Item '{item.get('id')}' of type 'function_call' was provided "
                             "without its required 'reasoning' item."), None
            called.add(str(item.get("call_id")))
        elif kind == "tool_search_call":
            if item.get("call_id"):
                searched.add(str(item["call_id"]))
        elif kind == "tool_search_output":
            if item.get("execution") == "client" and str(item.get("call_id")) not in searched:
                return 400, (f"No tool search call found for tool search output with call_id "
                             f"{item.get('call_id')}."), None
        elif kind == "function_call_output":
            if str(item.get("call_id")) not in called:
                return 400, (f"No tool call found for function call output with call_id "
                             f"{item.get('call_id')}."), None
        elif kind == "message":
            if item.get("role") == "user":
                reasoned = False
                for part in item.get("content") if isinstance(item.get("content"), list) else []:
                    if part.get("type") not in ("input_text", "input_image", "input_file"):
                        return 400, f"Invalid content type '{part.get('type')}' in a user message.", "invalid_value"
    return None


#: The GPT Image models, and the two that also draw `xhigh` and `max` and any
#: size in steps of 16.
IMAGE_MODELS = ("gpt-image-1", "gpt-image-1-mini", "gpt-image-1.5", "gpt-image-2",
                "gpt-image-2-2026-04-21", "gpt-image-2.5-sunburst",
                "gpt-image-2.5-sunburst-2026-09-08", "gpt-image-2.5-flare",
                "gpt-image-2.5-flare-2026-09-08", "chatgpt-image-latest")
ANY_SIZE = tuple(m for m in IMAGE_MODELS if m.startswith("gpt-image-2"))
FINEST = tuple(m for m in IMAGE_MODELS if m.startswith("gpt-image-2.5"))
STANDARD_SIZES = ("1024x1024", "1536x1024", "1024x1536")


def _picture_refuses(fields: dict) -> str | None:
    """What the real Images API would say to this, or None."""
    model = str(fields.get("model") or "")
    if model not in IMAGE_MODELS:
        return (f"Invalid value: '{model}'. Supported values are: "
                + ", ".join(f"'{m}'" for m in IMAGE_MODELS) + ".")
    if not str(fields.get("prompt") or "").strip():
        return "Missing required parameter: 'prompt'."
    size = str(fields.get("size") or "auto")
    if size != "auto" and size not in STANDARD_SIZES:
        found = re.fullmatch(r"(\d+)x(\d+)", size)
        if model not in ANY_SIZE or not found:
            return f"Invalid value: '{size}'. Supported values are: 'auto', " + ", ".join(
                f"'{s}'" for s in STANDARD_SIZES) + "."
        w, h = int(found.group(1)), int(found.group(2))
        if w % 16 or h % 16 or max(w, h) > 3840 or max(w, h) > 3 * min(w, h):
            return (f"Invalid size '{size}'. Width and height must both be divisible by 16, "
                    "at most 3840, and the aspect ratio between 1:3 and 3:1.")
    quality = str(fields.get("quality") or "auto")
    allowed = ("auto", "low", "medium", "high") + (("xhigh", "max") if model in FINEST else ())
    if quality not in allowed:
        return f"Invalid value: '{quality}'. Supported values are: " + ", ".join(
            f"'{q}'" for q in allowed) + "."
    if fields.get("background") == "transparent" and fields.get("output_format") == "jpeg":
        return "Transparent background is not supported for the jpeg output format."
    try:
        n = int(fields.get("n") or 1)
    except (TypeError, ValueError):
        n = 0
    if not 1 <= n <= 10:
        return "Invalid 'n': must be between 1 and 10."
    return None


DECISION_FIELDS = ("model", "input", "questions", "prompt_cache_key", "prompt_cache_options",
                   "safety_identifier")


def _decision_refuses(body: dict) -> str | None:
    """What the real Decisions API would refuse about a request, in its words, or None."""
    for key in body:
        if key not in DECISION_FIELDS:
            return f"Unknown parameter: '{key}'."
    if body.get("model") != MODEL:
        return f"The model '{body.get('model')}' is not supported by the Decisions API."
    questions = body.get("questions")
    if not isinstance(questions, list) or not 1 <= len(questions) <= 400:
        return "'questions' must have between 1 and 400 items."
    names = [q.get("name") for q in questions if isinstance(q, dict) and q.get("name") is not None]
    if len(set(names)) != len(names):
        return "Question names must be unique."
    for q in questions:
        kind = q.get("type") if isinstance(q, dict) else None
        if kind == "choice":
            values = [c.get("value") for c in q.get("choices") or [] if isinstance(c, dict)]
            if not 2 <= len(values) <= 255 or len(set(map(repr, values))) != len(values):
                return "Provide between 2 and 255 choices. Each choice must be unique."
        elif kind == "score":
            if not 2 <= len(q.get("levels") or []) <= 10:
                return "'levels' must have between 2 and 10 items."
        elif kind != "predicate":
            return f"Invalid value for 'questions[].type': {kind!r}."
        if "instructions" not in q:
            return "Missing required parameter: 'questions[].instructions'."
    return None
