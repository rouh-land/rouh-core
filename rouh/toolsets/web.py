"""The registry's tools that look something up outside: Reddit, an EU trade mark, and the provider's own web search,
web fetch and code execution.

`WebTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_lookup_tools` declares Rouh's own two
through the registry's `_own`, and `_provider_tools` adds the ones that run on Anthropic's side, which have no
handler; both are called in the registry's own order (`ToolRegistry._build`).
"""
from __future__ import annotations

import logging
from datetime import datetime

from .. import clock, rouhlinks

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class WebTools:
    """Tools that look something up on the web, Rouh's own and the provider's."""

    def _lookup_tools(self) -> None:
        """Reddit's posts, and an EU trade mark's own register."""
        # Reddit's posts, through its own API (`rouh/reddit.py`, task 191): a job's browser is
        # turned away by Reddit, Rouh's own HTTP (with the owner's Reddit app, if need be) is not.
        from .. import reddit

        self._own("reddit_search", reddit.DESCRIPTION, reddit.SCHEMA, self._reddit_search,
                  brief="Search Reddit posts, all of it or one subreddit")

        # An EU trade mark read from EUIPO's own register (`rouh/trade_marks.py`): eSearch plus and
        # TMview are JavaScript apps web_fetch reads as an empty page, their data is not.
        from .. import trade_marks

        self._own(trade_marks.TOOL_NAME, trade_marks.DESCRIPTION, trade_marks.SCHEMA,
                  self._eu_trade_mark,
                  brief="Where an EU trade mark stands, from EUIPO's register")

    def _provider_tools(self) -> None:
        """Web search, web fetch and code execution, which run inside the model's turn."""
        # Anthropic-side tools. No handler: they run inside the model's turn,
        # on Anthropic's own machines, which is where the network is.
        #
        # `allowed_callers` is the whole reason a search used to fail. A tool
        # may be callable by the model itself ("direct") or only by code
        # running inside the code execution sandbox, and the sandbox has no
        # way out to the network. Left unsaid, and with a code execution tool
        # of our own declared beside them, web_search and web_fetch arrived as
        # async functions inside that sandbox: every call came back a network
        # error and Rouh answered from memory instead. Asked for a hosting company's
        # current prices on 16 September 2026 it gave remembered numbers and
        # said so. Naming "direct" here is what makes them Rouh's own tools,
        # called straight from the turn alongside run_command and the rest.
        if self.cfg.enable_web_search:
            self._defs.append({
                "type": "web_search_20260209", "name": "web_search",
                "max_uses": 8, "allowed_callers": ["direct"],
            })
        if self.cfg.enable_web_fetch:
            fetch = {
                "type": "web_fetch_20260209", "name": "web_fetch",
                "max_uses": 8, "allowed_callers": ["direct"],
                # The page, cited, so what is said can be traced back to what
                # was read rather than to what was remembered.
                "citations": {"enabled": True},
            }
            # Rouh's own names: refused by Anthropic at once, never fetched
            # from outside, and answered by reading them inside Rouh instead
            # (`rouh/rouhlinks.py`, `rouh/fetchfallback.py`). Checked against
            # the real API on 6 October 2026, on Opus 5.5 and Sonnet 5: taken,
            # and the fetch comes back url_not_allowed without leaving.
            own = rouhlinks.blocked(self.cfg)
            if own:
                fetch["blocked_domains"] = own
            self._defs.append(fetch)
        # Code execution is off by default, and the reason is the paragraph
        # above. These two web tools already run code on Anthropic's side by
        # themselves, to sift a page before it reaches the answer. A second
        # execution environment declared next to them gives the model two
        # places to run code and it picks the wrong one. Rouh has a real
        # machine of its own for anything code does - run_command reads it and
        # delegate_task changes it - so nothing here needs the sandbox.
        # Turned on anyway - an old ROUH_CODE_EXEC=1 in someone's environment -
        # the web tools win and this one is dropped, loudly. Working search is
        # worth more than a sandbox nothing here asks for, and a setting left
        # over from before should not quietly take searching away again.
        if self.cfg.enable_code_exec:
            if self.cfg.enable_web_search or self.cfg.enable_web_fetch:
                log.warning(
                    "ROUH_CODE_EXEC is on, and web search or web fetch is on too. "
                    "Those already run code on Anthropic's side, and a second sandbox "
                    "beside them is what stopped searching from working, so code "
                    "execution is not being offered. Set ROUH_CODE_EXEC=0 to stop "
                    "seeing this, or turn both web tools off to get the sandbox back."
                )
            else:
                self._defs.append({"type": "code_execution_20260521", "name": "code_execution"})

    async def _eu_trade_mark(self, args, emit):
        """An EU trade mark read from EUIPO's register (`rouh/trade_marks.py`)."""
        from .. import trade_marks

        who = self.google.person() if self.google is not None else None
        today = datetime.now(clock.zone_of(who)).date().isoformat()
        said, _found = await trade_marks.answer(args or {}, today)
        return said

    async def _reddit_search(self, args, emit):
        """Posts on Reddit matching a query (`rouh/reddit.py`)."""
        from .. import reddit

        return await reddit.answer(args or {})
