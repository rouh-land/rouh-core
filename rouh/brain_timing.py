"""How long a turn took and what it loaded: the numbers kept in `spend`, and the same in one line for the log.

Every loop times its turn the same way (`rouh/brain.py`, `rouh/luna.py`, `rouh/compat.py`), so any two can be
compared.
"""
from __future__ import annotations


def timed(timing: dict, mode: str) -> dict:
    """How long a turn took to start answering, and what it loaded, for `spend`.

    `first_token` is from the turn's first request going out to the first
    thing streaming back, thinking included: what the model took. The other
    two are from the start of the turn, which is what the person waited:
    `first_text` to the first words on the screen and `first_word` to the
    first sentence handed to the voice. None where the turn never got there.
    """
    def ms(seconds):
        return None if seconds is None else int(round(seconds * 1000))

    loaded = list(dict.fromkeys(n for n in timing.get("loaded") or [] if n))
    return {"requests": int(timing.get("requests") or 0),
            "first_token_ms": ms(timing.get("first_token")),
            "first_text_ms": ms(timing.get("first_text")),
            "first_word_ms": ms(timing.get("first_word")),
            "tool_search": mode, "tools_loaded": loaded}


def said_timing(spent: dict) -> str:
    """The turn's numbers in one line for the log, so any two can be compared."""
    def secs(ms):
        return "-" if ms is None else f"{ms / 1000:.2f}s"

    return (f"model={spent.get('model')} search={spent.get('tool_search')} "
            f"requests={spent.get('requests')} "
            f"input={spent.get('input', 0):,} cache_read={spent.get('cache_read', 0):,} "
            f"cache_write={spent.get('cache_write', 0):,} output={spent.get('output', 0):,} "
            f"first_token={secs(spent.get('first_token_ms'))} "
            f"first_text={secs(spent.get('first_text_ms'))} "
            f"first_word={secs(spent.get('first_word_ms'))} "
            f"loaded={','.join(spent.get('tools_loaded') or []) or '-'}")
