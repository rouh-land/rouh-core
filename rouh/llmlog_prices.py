"""What one call to a model cost, from the usage it reported."""
from __future__ import annotations

from .llmlog_context import FAL, LOCAL, OPENAI, OPENROUTER, is_image_endpoint


def priced(usage, model: str, provider: str, endpoint: str) -> float | None:
    """What one call cost, from the usage it reported, priced by the model standard in use
    (`rouh/costs.py`): a picture by its picture tokens, OpenAI's Decisions API by its input
    alone (`costs.decision_cost`), anything else by its tokens and web searches. Nothing for a
    call with no usage, or on a model priced nowhere."""
    from . import costs

    if not usage:
        return None
    if provider == LOCAL:
        return 0.0                     # a model on your own server costs nothing per call
    if provider == FAL:
        # A submit to the queue is priced by the caller (`priced_by_caller`), a picture asked at
        # once by the picture.
        if isinstance(usage.get("usd"), (int, float)):
            return float(usage["usd"])
        return costs.fal_image_cost(usage, model)
    if provider == OPENROUTER and isinstance(usage.get("reported_cost"), (int, float)):
        return float(usage["reported_cost"])     # OpenRouter says what each answer cost
    if is_image_endpoint(endpoint):
        return costs.image_cost(usage, model)
    if provider == OPENAI and str(endpoint or "").rstrip("/").endswith("/decisions"):
        return costs.decision_cost(usage, model)
    got = costs.request_cost(usage, model)
    if got is not None and str(endpoint or "").rstrip("/").endswith("/batches"):
        # Asked through OpenAI's Batch API (`synapse/openai_batch.py`), at its discount.
        return float(got) * float(usage.get("discount") or 0.5)
    return got
