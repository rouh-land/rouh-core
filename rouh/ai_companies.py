"""The AI companies a Rouh can be connected to, each a row of Settings, Connections, LLMs, and a page of
its own at `/anatomy/connections/ai/<id>`.

Petar, 26 December 2026: "LLMs (api and subscriptions of anthropic etc. - those should be the same style
as all other connections. once you click on them, then you get the details.)" Until that day their plans
stood in one block above the list, Subscriptions and keys, and their keys were on Models alone. Models
still has the keys: both pages draw the same rows from the same answer (`GET /api/settings/models`).

A company is its plan's sign-in, where it has one (`plan`: a card of `rouh/web/subscriptions.py`), and
the providers whose keys it holds (`keys`: ids of `rouh/providerkeys.py`). Adding one here gives it its
row, its page and its address, with no other change.
"""
from __future__ import annotations

_CLAUDE = '<path d="M12 3.5v17M4.6 7.75l14.8 8.5M19.4 7.75l-14.8 8.5"/>'
_CHATGPT = '<path d="M12 3.2l7.6 4.4v8.8L12 20.8l-7.6-4.4V7.6z"/><path d="M12 8l3.5 2v4L12 16l-3.5-2v-4z"/>'
_GEMINI = '<path d="M12 3c.6 5.4 3.6 8.4 9 9-5.4.6-8.4 3.6-9 9-.6-5.4-3.6-8.4-9-9 5.4-.6 8.4-3.6 9-9z"/>'
_GROK = '<path d="M5 19L19 5"/><path d="M16.7 9.5a5.8 5.8 0 0 1-7.4 7.4M7.2 14.6A5.8 5.8 0 0 1 14.6 7.2"/>'
_OPENROUTER = ('<circle cx="5.5" cy="12" r="2"/><circle cx="18.5" cy="6" r="2"/><circle cx="18.5" cy="18" r="2"/>'
               '<path d="M7.5 12h3.2c2.6 0 2.6-6 5.8-6M10.7 12c2.6 0 2.6 6 5.8 6"/>')
_SERVER = ('<rect x="4" y="4.5" width="16" height="6" rx="1.8"/><rect x="4" y="13.5" width="16" height="6" rx="1.8"/>'
           '<path d="M7.5 7.5h.01M7.5 16.5h.01"/>')

#: In the order they stand. `plan_does` is what the plan is for, `key_does` what the key is for.
COMPANIES: tuple[dict, ...] = (
    {"id": "claude", "name": "Claude", "icon": _CLAUDE, "plan": "claude", "keys": ("anthropic",),
     "about": "Anthropic's AI, on your Claude plan or a key",
     "plan_name": "Your Claude plan", "key_name": "Anthropic key",
     "plan_does": "Your chats and long jobs run on it at no cost per use.",
     "key_does": "Works without a plan, paid per use. With a plan, only phone calls and some chats need it."},
    {"id": "chatgpt", "name": "ChatGPT", "icon": _CHATGPT, "plan": "codex", "keys": ("openai",),
     "about": "OpenAI's AI, on your ChatGPT plan or a key",
     "plan_name": "Your ChatGPT plan", "key_name": "OpenAI key",
     "plan_does": "Long jobs in Codex, OpenAI's coding program, run on it at no cost per use.",
     "key_does": "For chats on OpenAI's models, paid per use."},
    {"id": "gemini", "name": "Gemini", "icon": _GEMINI, "plan": "", "keys": ("google",),
     "about": "Google's AI, on a key", "key_name": "Google key", "key_does": "Your chats answer on it."},
    {"id": "grok", "name": "Grok", "icon": _GROK, "plan": "", "keys": ("xai",),
     "about": "xAI's AI, on a key", "key_name": "xAI key", "key_does": "Your chats answer on it, paid per use."},
    {"id": "openrouter", "name": "OpenRouter", "icon": _OPENROUTER, "plan": "", "keys": ("openrouter",),
     "about": "Hundreds of other companies' models with one key", "key_name": "OpenRouter key",
     "key_does": "Name the models you want, and pick them on Models."},
    {"id": "own-server", "name": "Your own server", "icon": _SERVER, "plan": "", "keys": ("local", "local_pictures"),
     "about": "Models on a machine of yours, such as Ollama", "key_name": "Your own server",
     "key_does": "Any program that answers the way OpenAI's does, such as Ollama or LM Studio. "
                 "Its answers cost nothing each."},
)
IDS: tuple[str, ...] = tuple(c["id"] for c in COMPANIES)

__all__ = ["COMPANIES", "IDS"]
