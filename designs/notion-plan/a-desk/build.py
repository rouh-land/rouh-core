"""Puts the prototype together: the page's own script and sheet over the invented export, in one file with no network."""
import base64, pathlib, re, sys
at = pathlib.Path(__file__).parent
live = at.parents[2] / "rouh/static"
js, css = ((live / "notionimport.js", live / "notionimport.css") if "live" in sys.argv else (at / "page.js", at / "page.css"))
script, sheet = js.read_text(), css.read_text()
KIND = {"webp": "image/webp", "woff2": "font/woff2"}
sheet = re.sub(r'url\("(notionart/[\w-]+\.(webp|woff2))"\)', lambda m: f'url("data:{KIND[m[2]]};base64,{base64.b64encode((live / m[1]).read_bytes()).decode()}")', sheet)
script = script.replace("if (window.parent === window) { location.replace('/notion'); return; }", "").replace(
    "const sheet = /** @type {HTMLLinkElement} */ (document.querySelector('link[rel=\"stylesheet\"]'));", "").replace(
    "ROOT.prepend(h('link', { rel: 'stylesheet', nonce: sheet.nonce, href: sheet.href, on: { load: () => tell('ready') } }));",
    "ROOT.prepend(h('style', { text: document.querySelector('style').textContent }));").replace(
    ".attachShadow({ mode: 'closed' })", "")
snaps = ["data:image/webp;base64," + base64.b64encode((at / f"snap-{i}.webp").read_bytes()).decode() for i in range(4)]
script = re.sub(r"const picture = .*", lambda m: "const SNAPS = " + repr(snaps) + "; const picture = (imp, n) => SNAPS[n % 4];", script, count=1)
(at / "index.html").write_text('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Import from Notion</title><style>' + sheet +
    '</style></head><body><div id="notion"></div><script>' + (at / "made-up.js").read_text() + "</script><script>" + script + "</script></body></html>\n")
