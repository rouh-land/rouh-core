"""A stand-in for Shop's sign-in (accounts.shop.app) and Shop MCP (mcp.shop.com), so a world can sign in
with Shop and buy through `rouh/shop_mcp.py` end to end, and nothing real is bought.

The shapes are the ones the real Shop MCP answered with on 6 December 2026 (an anonymous
``create_checkout`` at a real shop), and its documents' (shop.dev/docs, mcp.shop.com/skill.md).

- ``GET /oauth/authorize``: a page with one button, Allow, which sends the browser to the
  ``redirect_uri`` with a code and the state, as Shop's sign-in does once the buyer agreed; Deny sends
  ``error=access_denied``. Only the client id ``standin-shop`` is known.
- ``POST /oauth/token``: the code (with its PKCE verifier) or a refresh token changed for tokens, only
  with the client's secret ``standin-secret`` in HTTP Basic. ``POST /oauth/revoke``.
- ``POST /`` (MCP, JSON-RPC ``tools/call``): ``get_account`` (Alex Example, one address in Sofia, Shop
  Pay with a Visa ending 4242), ``create_checkout``, ``update_checkout``, ``get_checkout`` and
  ``complete_checkout``, with a bearer token from ``/oauth/token``. A checkout at a shop needs a
  destination before it is ``ready_for_complete``; delivery is 6.90 in the item's currency.
  ``--ineligible`` answers ``complete_checkout`` as Shopify does a client it has not granted.
- ``GET /log``: what was asked, in order, for a check to read. Never a token.

    python -m rouh.testing.fake_shop_mcp --port 8792 [--ineligible]
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode

CLIENT_ID, CLIENT_SECRET = "standin-shop", "standin-secret"
ACCOUNT = {
    "buyer": {"first_name": "Alex", "last_name": "Example", "email": "alex@example.test"},
    "preferred_address_id": "addr-1",
    "addresses": [{"id": "addr-1", "type": "shipping_address", "first_name": "Alex", "last_name": "Example",
                   "street_address": "1 Example Street", "address_locality": "Sofia", "postal_code": "1000",
                   "address_country": "BG", "phone_number": "+359888000000"}],
    "payment_methods": [{"id": "saved-1", "display": {"brand": "visa", "last_digits": "4242"}, "preferred": True}],
    "spend_permissions": [],
}
PRICES = {"gid://shopify/ProductVariant/900001": ("Ceramic Pour-Over Dripper", 2490),
          "gid://shopify/ProductVariant/900002": ("Glass Server 600 ml", 1890),
          "gid://shopify/ProductVariant/900003": ("Paper Filters, 100", 690)}

LOCK = threading.Lock()
CODES: dict[str, dict] = {}
TOKENS: dict[str, float] = {}
REFRESH: set[str] = set()
CHECKOUTS: dict[str, dict] = {}
LOG: list[dict] = []
INELIGIBLE = False


def said(what: str, **detail) -> None:
    with LOCK:
        LOG.append({"at": time.time(), "what": what, **detail})


def _instrument() -> dict:
    return {"id": "saved-1", "handler_id": "shop_pay", "type": "shop_pay",
            "credential": {"type": "shop_token"}, "display": {"brand": "visa", "last_digits": "4242"}}


def _figure(c: dict) -> dict:
    """The checkout's totals, status and messages, worked out again from its lines and destination."""
    sub = 0
    for li in c["line_items"]:
        title, price = PRICES.get(li["item"]["id"], ("Item", 1000))
        li["item"].update(title=title, price=price)
        li["totals"] = [{"type": "subtotal", "amount": price * li["quantity"], "display_text": "Subtotal"},
                        {"type": "total", "amount": price * li["quantity"], "display_text": "Total"}]
        sub += price * li["quantity"]
    method = c["fulfillment"]["methods"][0]
    has_place = bool(method.get("destinations")) and bool(method.get("selected_destination_id"))
    ship = 690 if has_place else 0
    method["groups"] = ([{"id": "g1", "selected_option_id": "standard",
                          "options": [{"id": "standard", "title": "Standard delivery",
                                       "totals": [{"type": "total", "amount": 690}]}]}] if has_place else [])
    c["totals"] = [{"type": "subtotal", "amount": sub, "display_text": "Subtotal"}]
    if has_place:
        c["totals"].append({"type": "fulfillment", "amount": ship, "display_text": "Shipping"})
    c["totals"].append({"type": "total", "amount": sub + ship, "display_text": "Total"})
    if c.get("status") in ("completed", "complete_in_progress"):
        return c
    if has_place:
        c["status"] = "ready_for_complete"
        c["payment"] = {"instruments": [_instrument()]}
        lines = ", ".join(f"{li['quantity']} x {li['item']['title']}" for li in c["line_items"])
        c["messages"] = [{"type": "warning", "code": "checkout_summary", "presentation": "disclosure",
                          "content_type": "markdown",
                          "content": f"**Pay {(sub + ship) / 100:.2f} {c['currency']} to complete your purchase?** "
                                     f"{lines}. Shipping to {method['destinations'][0]['address_locality']}."}]
    else:
        c["status"] = "incomplete"
        c["payment"] = {"instruments": []}
        c["messages"] = [{"type": "error", "content_type": "plain", "code": "delivery_address_required",
                          "content": "A destination address is required in order to continue.",
                          "severity": "recoverable"}]
    return c


def _new_checkout(shop: str, body: dict) -> dict:
    cid = f"gid://shopify/Checkout/standin{secrets.token_hex(6)}?key={secrets.token_hex(8)}"
    lines = [{"id": f"gid://shopify/CartLine/{secrets.token_hex(4)}", "item": {"id": li["item"]["id"]},
              "quantity": int(li.get("quantity") or 1)} for li in body.get("line_items") or []]
    c = {"ucp": {"version": "2026-08-25"}, "id": cid, "currency": "EUR", "line_items": lines,
         "discounts": {"codes": [], "applied": []},
         "fulfillment": {"methods": [{"id": "c2hpcHBpbmc=", "type": "shipping",
                                      "line_item_ids": [li["id"] for li in lines], "destinations": [],
                                      "groups": []}]},
         "context": body.get("context") or {},
         "links": [{"type": "terms_of_service", "title": "Terms of Service",
                    "url": f"https://{shop}/policies/terms-of-service"},
                   {"type": "refund_policy", "title": "Refund Policy", "url": f"https://{shop}/policies/refund-policy"}],
         "continue_url": f"https://{shop}/cart/c/standin?key={secrets.token_hex(6)}",
         "expires_at": "2099-01-01T00:00:00Z", "_shop": shop}
    return _figure(c)


def _public(c: dict) -> dict:
    return {k: v for k, v in c.items() if not k.startswith("_")}


def tool(name: str, args: dict, token: str) -> tuple[dict, bool]:
    if name == "get_account":
        return json.loads(json.dumps(ACCOUNT)), False
    shop = str(args.get("shop") or "")
    if name == "create_checkout":
        c = _new_checkout(shop, args.get("checkout") or {})
        with LOCK:
            CHECKOUTS[c["id"]] = c
        said("create_checkout", shop=shop, status=c["status"])
        return _public(c), False
    c = CHECKOUTS.get(str(args.get("id") or ""))
    if c is None or c["_shop"] != shop:
        return {"messages": [{"type": "error", "code": "not_found", "content": "No such checkout."}]}, True
    if name == "get_checkout":
        return _public(c), False
    if name == "update_checkout":
        doc = args.get("checkout") or {}
        for key in ("ucp", "next", "signals", "attribution"):
            if key in doc:
                return {"messages": [{"type": "error", "code": "invalid", "content": f"{key} is response-only."}]}, True
        c["fulfillment"] = doc.get("fulfillment") or c["fulfillment"]
        c["context"] = doc.get("context") or c["context"]
        _figure(c)
        said("update_checkout", shop=shop, status=c["status"])
        return _public(c), False
    if name == "complete_checkout":
        inst = ((args.get("checkout") or {}).get("payment") or {}).get("instruments") or []
        said("complete_checkout", shop=shop, instruments=len(inst),
             selected=bool(inst and inst[0].get("selected")), total=c["totals"][-1]["amount"])
        if INELIGIBLE:
            c["status"] = "requires_escalation"
            c["messages"] = [{"type": "error", "code": "checkout_completion_ineligible",
                              "content": "This checkout must be completed by the buyer.", "severity": "requires_buyer_review"}]
            return _public(c), False
        if c["status"] != "ready_for_complete" or len(inst) != 1 or not inst[0].get("selected") \
                or inst[0].get("id") != "saved-1" or inst[0].get("credential") != {"type": "shop_token"}:
            return {"messages": [{"type": "error", "code": "invalid_payment", "content": "Not an offered instrument."}]}, True
        c["status"] = "completed"
        c["order"] = {"id": f"gid://shopify/Order/{secrets.randbelow(10**9)}", "label": "#1001"}
        c["messages"] = []
        return _public(c), False
    return {"messages": [{"type": "error", "code": "unknown_tool", "content": name}]}, True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send(self, status: int, body, kind="application/json", headers=None):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/log":
            with LOCK:
                return self.send(200, list(LOG))
        if path == "/oauth/authorize":
            q = {k: v[0] for k, v in parse_qs(query).items()}
            ok = (q.get("client_id") == CLIENT_ID and q.get("response_type") == "code"
                  and q.get("code_challenge_method") == "S256" and q.get("resource") == "https://mcp.shop.com"
                  and set((q.get("scope") or "").split()) == {"openid", "personal_agent"})
            said("authorize", ok=ok)
            if not ok:
                return self.send(400, b"<p>invalid_request</p>", "text/html")
            code = secrets.token_urlsafe(24)
            with LOCK:
                CODES[code] = {"challenge": q["code_challenge"], "redirect": q["redirect_uri"], "at": time.time()}
            back = q["redirect_uri"] + ("&" if "?" in q["redirect_uri"] else "?")
            allow = back + urlencode({"code": code, "state": q.get("state", "")})
            deny = back + urlencode({"error": "access_denied", "state": q.get("state", "")})
            page = (f"<!doctype html><title>Shop (stand-in)</title><h1>Sign in to Shop</h1>"
                    f"<p>Rouh wants to use your Shop account.</p>"
                    f"<a href='{html.escape(allow)}'>Allow</a> <a href='{html.escape(deny)}'>Deny</a>")
            return self.send(200, page.encode(), "text/html")
        return self.send(404, {"error": "not_found"})

    def do_POST(self):
        path = self.path.partition("?")[0]
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if path in ("/oauth/token", "/oauth/revoke"):
            basic = (self.headers.get("Authorization") or "").removeprefix("Basic ")
            try:
                cid, _, secret = base64.b64decode(basic).decode().partition(":")
            except ValueError:
                cid = secret = ""
            if (cid, secret) != (CLIENT_ID, CLIENT_SECRET):
                said(path.rsplit("/", 1)[1], ok=False, why="client")
                return self.send(401, {"error": "invalid_client"})
            form = {k: v[0] for k, v in parse_qs(raw.decode()).items()}
            if path == "/oauth/revoke":
                REFRESH.discard(form.get("token", ""))
                said("revoke", ok=True)
                return self.send(200, {})
            if form.get("grant_type") == "authorization_code":
                with LOCK:
                    held = CODES.pop(form.get("code", ""), None)
                verifier = form.get("code_verifier", "")
                want = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
                if held is None or held["challenge"] != want or held["redirect"] != form.get("redirect_uri"):
                    said("token", ok=False, why="grant")
                    return self.send(400, {"error": "invalid_grant", "error_description": "bad code"})
            elif form.get("grant_type") == "refresh_token":
                if form.get("refresh_token") not in REFRESH:
                    said("refresh", ok=False)
                    return self.send(400, {"error": "invalid_grant"})
            else:
                return self.send(400, {"error": "unsupported_grant_type"})
            access, refresh = "at_" + secrets.token_urlsafe(20), "rt_" + secrets.token_urlsafe(20)
            with LOCK:
                TOKENS[access] = time.time() + 3600
                REFRESH.add(refresh)
            said(form["grant_type"], ok=True)
            return self.send(200, {"access_token": access, "refresh_token": refresh, "expires_in": 3600,
                                   "token_type": "Bearer", "scope": "openid personal_agent"})
        if path == "/":
            token = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
            if token and TOKENS.get(token, 0) < time.time():
                return self.send(401, b"", headers={"WWW-Authenticate": 'Bearer scope="personal_agent"'})
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                return self.send(400, {"error": "bad_json"})
            params = body.get("params") or {}
            name = str(params.get("name") or "")
            if name == "get_account" and not token:
                return self.send(401, b"", headers={"WWW-Authenticate": 'Bearer scope="personal_agent"'})
            doc, bad = tool(name, params.get("arguments") or {}, token)
            result = {"structuredContent": doc, "content": [{"type": "text", "text": json.dumps(doc)}]}
            if bad:
                result["isError"] = True
            return self.send(200, {"jsonrpc": "2.0", "id": body.get("id"), "result": result})
        return self.send(404, {"error": "not_found"})


def main(argv=None) -> int:
    global INELIGIBLE
    p = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    p.add_argument("--port", type=int, default=8792)
    p.add_argument("--ineligible", action="store_true")
    a = p.parse_args(argv)
    INELIGIBLE = a.ineligible
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    server.daemon_threads = True
    print(f"Shop stand-in on http://127.0.0.1:{a.port}/ (sign-in at /oauth, MCP at /)", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
