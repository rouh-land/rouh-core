"""Puts the prototype together: the page's own scripts and sheets over an invented Notion, in one file with no network.
`build.py live` takes the scripts and the sheet Rouh serves; without it, this folder's, joined to the import's page as
the live one is."""
import base64, json, pathlib, re, runpy, sys
at = pathlib.Path(__file__).parent; code = at.parents[2]; live = code / "rouh/static"; own = "live" not in sys.argv
host = (live / "notionimport.js").read_text(); sheet = (live / "notionimport.css").read_text()
if own:
    host = (at / "host.js").read_text(); sheet = re.split(r"\n/\* ---- (?:what Rouh took it all to be|their own Notion, and what each page becomes)", sheet)[0] + (at / "page.css").read_text()
mine = (at / "page.js" if own else live / "notionread.js").read_text()
KIND = {"webp": "image/webp", "woff2": "font/woff2"}
sheet = re.sub(r'url\("(notionart/[\w-]+\.(webp|woff2))"\)', lambda m: f'url("data:{KIND[m[2]]};base64,{base64.b64encode((live / m[1]).read_bytes()).decode()}")', sheet)
def must(s, a, b):
    assert a in s, a
    return s.replace(a, b)
host = must(host, "if (window.parent === window) { location.replace('/notion'); return; }", "")
host = must(host, "const sheet = /** @type {HTMLLinkElement} */ (document.querySelector('link[rel=\"stylesheet\"]'));", "")
host = must(host, "ROOT.prepend(h('link', { rel: 'stylesheet', nonce: sheet.nonce, href: sheet.href, on: { load: () => tell('ready') } }));", "ROOT.prepend(h('style', { text: document.querySelector('style').textContent }));")
host = must(host, ".attachShadow({ mode: 'closed' })", "")
kinds = runpy.run_path(str(code / "rouh/notion_kinds.py"))["told"]()
(at / "index.html").write_text('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Your Notion, and what each page becomes</title><link rel="icon" href="data:,"><style>' + sheet +
    '</style></head><body><div id="notion"></div><script>window.MADE_UP_KINDS = ' + json.dumps(kinds, ensure_ascii=False) + ";</script><script>" + (at / "made-up.js").read_text() + "</script><script>" + mine + "</script><script>" + host + "</script></body></html>\n")
