"""Keep the tests off the running assistant's data.

`test_session.py` asked for a throwaway database with `os.environ.setdefault`,
which does nothing when the variable is already set - and on the server it
always is, because systemd hands every process `ROUH_DATA_DIR` pointing at the
live one. So the suite either wrote to the assistant's own database or, when it
could not, failed five tests with "attempt to write a readonly database" and
told you nothing about the code.

A conftest is imported before any test module, and therefore before anything
imports `rouh.config` and reads this. Setting it here rather than asking each
test file to remember is the point: a test can only reach the real database by
deliberately undoing this.
"""
from __future__ import annotations

import os

from rouh.testing import scratchenv

# Nothing of the live Rouh is inherited: not its data, its keys, the one program's socket, the Telegram bot
# or anything added since. A throwaway database is reached by its socket's folder (`rouh/testing/postgres.py`),
# so only one named that way is let through, never a live one's address.
_folder = scratchenv.enter(database=os.environ.get("ROUH_DB_HOST", "").startswith("/"))
(_folder / "data").mkdir(exist_ok=True)
os.environ.setdefault("ROUH_DELEGATE", "0")


def pytest_configure(config):
    """Run every async test, not only the ones someone remembered to mark.

    pytest-asyncio's default mode runs a coroutine test only when it carries
    ``@pytest.mark.asyncio``, and skips the rest with a warning at the end of
    a long run that nobody reads. On 14 September 2026 twelve tests, in
    test_tree.py among others, had been skipped that way on the laptop and on
    the server since they were written. "auto" runs them all.
    """
    if config.pluginmanager.hasplugin("asyncio") and hasattr(config.option, "asyncio_mode"):
        config.option.asyncio_mode = "auto"
