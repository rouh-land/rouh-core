# States: the page that does not exist yet

MUST
1. A long address (120 characters, many slashes) on a phone: wraps, never sideways scroll.
2. An address with nothing to make a title of (/123/%%%): the title field starts as "A new page", still editable.
3. After the press: confirmation with the number and the link; the button cannot be pressed twice.
4. The press fails (signed out meanwhile, server error): one sentence and the button again.
5. An address under /api/: never this page (JSON 404 stays).

SHOULD
- An empty title: the button says why it waits.
