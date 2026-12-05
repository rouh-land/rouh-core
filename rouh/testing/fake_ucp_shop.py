"""A stand-in for Shopify's catalog, a shop's UCP checkout, Shopify's token service and a card
tokenizer, so a world can buy through the checkout relay end to end and nothing real is bought.

Shopify has no sandbox for agents: a development store's test payments go only through its own
checkout page, and ``complete_checkout`` is closed until Shopify grants it. So the proof of
`rouh/shop_checkout.py` and `deploy/shop-relay/shop_relay.py` is this: the same wire, the shapes a
real shop answered with on 5 December 2026, kept in memory on this machine.

- ``POST /catalog/api/ucp/mcp``: ``search_catalog``, three products of a fictional shop,
  alpine-coffee.example, priced in EUR, with Shopify's own placeholder pictures.
- ``POST /shops/<shop>/api/ucp/mcp``: ``create_checkout``, ``get_checkout``,
  ``complete_checkout`` and ``cancel_checkout``. Shipping to Bulgaria is 12.95 EUR, elsewhere 6.90.
  ``complete_checkout`` pays only with a token the tokenizer gave for that very checkout, and only
  with a bearer token from ``/auth/access_token``; ``--ineligible`` answers it as Shopify does an
  agent it has not granted (``requires_escalation``, ``checkout_completion_ineligible``).
- ``POST /auth/access_token``: an hour's token for the client id ``standin`` and any secret.
- ``POST /tokenize``: a token for a card; 4000 0000 0000 0002 is declined. The card number is
  never kept: only its last four, for the log.
- ``GET /log``: what was asked, in order, for a test to read.

    python -m rouh.testing.fake_ucp_shop --port 8790 [--ineligible]
"""
from __future__ import annotations

import argparse
import json
import re
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SHOP = "alpine-coffee.example"
PICTURE = "https://cdn.shopify.com/s/files/1/0533/2089/files/placeholder-images-product-{n}_large.png"
PRODUCTS = [
    {"variant": "gid://shopify/ProductVariant/900001", "title": "Ceramic Pour-Over Dripper",
     "price": 2490, "n": 1, "about": "A white ceramic cone dripper for one or two cups."},
    {"variant": "gid://shopify/ProductVariant/900002", "title": "Glass Server 600 ml",
     "price": 1890, "n": 2, "about": "A heat-proof glass jug with measuring marks."},
    {"variant": "gid://shopify/ProductVariant/900003", "title": "Paper Filters, 100",
     "price": 590, "n": 3, "about": "Bleached cone filters for size 02 drippers."},
]
DECLINED = "4000000000000002"

LOG: list = []
CHECKOUTS: dict = {}
TOKENS: dict = {}
ACCESS: set = set()
INELIGIBLE = {"on": False}
_lock = threading.Lock()


def note(what: str, **detail) -> None:
    with _lock:
        LOG.append({"at": time.time(), "what": what, **detail})


def product(p: dict) -> dict:
    return {
        "id": "gid://shopify/p/" + p["variant"].rsplit("/", 1)[-1], "title": p["title"],
        "description": {"plain": p["about"]},
        "rating": {"value": 4.6, "scale_min": 1, "scale_max": 5, "count": 120},
        "media": [{"type": "image", "url": PICTURE.format(n=p["n"]), "alt_text": p["title"]}],
        "variants": [{
            "id": p["variant"], "title": "Default Title",
            "price": {"amount": p["price"], "currency": "EUR"},
            "availability": {"available": True},
            "seller": {"name": "Alpine Coffee", "url": f"https://{SHOP}"},
            "url": f"https://{SHOP}/products/{p['n']}",
            "checkout_url": f"https://{SHOP}/buy/{p['variant'].rsplit('/', 1)[-1]}:1",
            "fulfillment": {"methods": [{"type": "shipping", "options": [
                {"title": "Standard post (3-5 working days)",
                 "total": {"amount": 1295, "currency": "EUR"}}]}]},
        }],
    }


def shipping_for(country: str) -> int:
    return 1295 if country == "BG" else 690


def checkout_view(c: dict) -> dict:
    sub = sum(li["price"] * li["quantity"] for li in c["lines"])
    ship = shipping_for(c["destination"].get("address_country", ""))
    view = {
        "ucp": {"version": "2026-08-25", "status": "success", "payment_handlers": {
            "com.example.card_tokenizer": [{
                "id": "card_tokenizer", "version": "2026-08-25",
                "available_instruments": [{"type": "card"}],
                "config": {"endpoint": c["tokenizer"]}}]}},
        "id": c["id"], "currency": "EUR", "status": c["status"],
        "line_items": [{"id": f"line-{i}", "quantity": li["quantity"],
                        "item": {"id": li["id"], "title": li["title"], "price": li["price"]}}
                       for i, li in enumerate(c["lines"])],
        "totals": [{"type": "subtotal", "amount": sub}, {"type": "fulfillment", "amount": ship},
                   {"type": "total", "amount": sub + ship}],
        "fulfillment": {"methods": [{
            "id": "shipping", "type": "shipping", "selected_destination_id": "dest-1",
            "destinations": [{**c["destination"], "id": "dest-1"}],
            "groups": [{"id": "group-1", "selected_option_id": "post",
                        "options": [{"id": "post", "title": "Standard post (3-5 working days)",
                                     "totals": [{"type": "total", "amount": ship}]}]}]}]},
        "messages": c.get("messages") or [{
            "type": "warning", "code": "checkout_summary", "presentation": "disclosure",
            "content": f"**Pay €{(sub + ship) / 100:.2f} to complete your purchase?**"}],
        "continue_url": f"https://{SHOP}/cart/c/{c['id'].rsplit('/', 1)[-1]}",
    }
    if c.get("order"):
        view["order"] = c["order"]
    return view


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status: int, body: dict) -> None:
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def rpc(self, result: dict, *, error: bool = False) -> None:
        self.send(200, {"jsonrpc": "2.0", "id": 1, "result": {
            "structuredContent": result, "isError": error,
            "content": [{"type": "text", "text": json.dumps(result)}]}})

    def do_GET(self):
        if self.path.startswith("/log"):
            with _lock:
                return self.send(200, {"log": LOG})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0) or 0)
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            return self.send(400, {"error": "bad json"})
        if self.path == "/auth/access_token":
            if body.get("client_id") != "standin":
                return self.send(401, {"error": "unknown client"})
            token = "standin-" + uuid.uuid4().hex
            ACCESS.add(token)
            note("token")
            return self.send(200, {"access_token": token, "expires_in": 3600})
        if self.path == "/tokenize":
            cred = body.get("credential") or {}
            number = re.sub(r"\D", "", str(cred.get("number") or ""))
            checkout = str((body.get("binding") or {}).get("id") or "")
            note("tokenize", last4=number[-4:], checkout=checkout)
            if number == DECLINED or checkout not in CHECKOUTS:
                return self.send(402, {"error": "card declined"})
            token = "tok_" + uuid.uuid4().hex[:16]
            TOKENS[token] = checkout
            return self.send(200, {"token": token})
        m = re.match(r"^/(catalog|shops/([^/]+))/api/ucp/mcp$", self.path)
        if not m:
            return self.send(404, {"error": "not found"})
        params = body.get("params") or {}
        tool, args = params.get("name"), params.get("arguments") or {}
        profile = ((args.get("meta") or {}).get("ucp-agent") or {}).get("profile")
        if not profile:
            return self.send(200, {"jsonrpc": "2.0", "id": 1, "error": {
                "code": -32000, "message": "meta.ucp-agent.profile is required"}})
        if m.group(1) == "catalog":
            note("search", query=((args.get("catalog") or {}).get("query")))
            return self.rpc({"products": [product(p) for p in PRODUCTS],
                             "pagination": {"total_count": len(PRODUCTS)}})
        shop = m.group(2)
        bearer = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
        note(tool, shop=shop, profile=profile, bearer=bool(bearer),
             buyer_ip=self.headers.get("Shopify-Buyer-IP") or "")
        base = f"http://{self.headers.get('Host')}"
        if tool == "create_checkout":
            co = args.get("checkout") or {}
            lines = []
            for li in co.get("line_items") or []:
                found = next((p for p in PRODUCTS if p["variant"] == (li.get("item") or {}).get("id")), None)
                if found is None:
                    return self.rpc({"messages": [{"type": "error", "code": "invalid_variant",
                                                   "content": "That product is not sold here."}]},
                                    error=True)
                lines.append({"id": found["variant"], "title": found["title"],
                              "price": found["price"], "quantity": int(li.get("quantity") or 1)})
            dest = ((co.get("fulfillment") or {}).get("methods") or [{}])[0].get("destinations") or [{}]
            cid = f"gid://shopify/Checkout/{uuid.uuid4().hex[:20]}?key={uuid.uuid4().hex[:12]}"
            ready = bool((co.get("buyer") or {}).get("email") or (co.get("buyer") or {}).get("phone_number"))
            CHECKOUTS[cid] = {"id": cid, "lines": lines, "destination": dest[0],
                              "status": "ready_for_complete" if ready else "incomplete",
                              "tokenizer": base + "/tokenize",
                              "messages": None if ready else [{
                                  "type": "error", "code": "buyer_identity_contact_method_required",
                                  "content": "Missing a valid contact method.",
                                  "severity": "recoverable"}]}
            return self.rpc(checkout_view(CHECKOUTS[cid]))
        c = CHECKOUTS.get(str(args.get("id") or ""))
        if c is None:
            return self.rpc({"messages": [{"type": "error", "code": "not_found",
                                           "content": "No such checkout."}]}, error=True)
        if tool == "get_checkout":
            return self.rpc(checkout_view(c))
        if tool == "cancel_checkout":
            c["status"] = "canceled"
            return self.rpc(checkout_view(c))
        if tool == "complete_checkout":
            key = (args.get("meta") or {}).get("idempotency-key")
            if not key:
                return self.send(200, {"jsonrpc": "2.0", "id": 1, "error": {
                    "code": -32000, "message": "meta.idempotency-key is required"}})
            if c.get("order"):
                return self.rpc(checkout_view(c))
            if INELIGIBLE["on"] or bearer not in ACCESS:
                c["status"] = "requires_escalation"
                c["messages"] = [{"type": "error", "code": "checkout_completion_ineligible",
                                  "content": "This agent is not eligible to complete checkouts.",
                                  "severity": "requires_buyer_review"}]
                view = checkout_view(c)
                c["status"], c["messages"] = "ready_for_complete", None
                return self.rpc(view)
            inst = (((args.get("checkout") or {}).get("payment") or {}).get("instruments") or [{}])[0]
            token = ((inst.get("credential") or {}).get("token")) or ""
            if TOKENS.get(token) != c["id"] or re.search(r"\d{13,19}", json.dumps(inst)):
                c["messages"] = [{"type": "error", "code": "payment_declined",
                                  "content": "The payment was declined.", "severity": "recoverable"}]
                view = checkout_view(c)
                c["messages"] = None
                return self.rpc(view)
            c["status"] = "completed"
            c["order"] = {"id": "gid://shopify/Order/" + str(int(time.time())),
                          "permalink_url": f"https://{SHOP}/orders/{int(time.time())}"}
            note("paid", checkout=c["id"], last4=(inst.get("display") or {}).get("last_digits"))
            return self.rpc(checkout_view(c))
        return self.send(200, {"jsonrpc": "2.0", "id": 1, "error": {"code": -32601,
                                                                    "message": "no such tool"}})


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8790)
    p.add_argument("--ineligible", action="store_true")
    a = p.parse_args()
    INELIGIBLE["on"] = a.ineligible
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"stand-in UCP shop on http://127.0.0.1:{a.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
