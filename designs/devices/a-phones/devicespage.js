// SPDX-License-Identifier: Apache-2.0
// Devices: the person's phones with Rouh Mobile (devices.html, rouh/web/mobile.py, rouh/mobile.py, task 218).
// The page reads /api/devices/phones while it is open, and every two seconds only while a pairing waits for a phone.
// window.DEVICES_FAKE (the prototype in designs/devices/) stands in for the server with the same answers.
(function () {
  "use strict";

  const $ = (sel, root) => (root || document).querySelector(sel);
  const el = (tag, attrs, ...kids) => {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false)
      node.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    return node;
  };

  // --- the server, or the prototype's stand-in --------------------------------------------------
  // Every write carries Django's token: csrf.js, loaded first, adds it to each one.
  async function call(method, url, body) {
    if (window.DEVICES_FAKE) return window.DEVICES_FAKE(method, url, body);
    const r = await fetch(url, {
      method, credentials: "same-origin",
      headers: method === "GET" ? {} : { "Content-Type": "application/json" },
      body: method === "GET" ? undefined : JSON.stringify(body || {}),
    });
    let data = {};
    try { data = await r.json(); } catch (e) { data = {}; }
    if (!r.ok) throw new Error(data.error || "Rouh did not answer. Try again in a moment.");
    return data;
  }
  const now = () => (window.DEVICES_NOW ? window.DEVICES_NOW() : Date.now() / 1000);

  // --- words ---------------------------------------------------------------------------------------
  function ago(t) {
    if (!t) return "never";
    const s = Math.max(0, now() - t);
    if (s < 60) return "just now";
    if (s < 3600) { const m = Math.round(s / 60); return `${m} minute${m === 1 ? "" : "s"} ago`; }
    if (s < 86400) { const h = Math.round(s / 3600); return `${h} hour${h === 1 ? "" : "s"} ago`; }
    const d = new Date(t * 1000);
    return d.toLocaleDateString(undefined, { day: "numeric", month: "long", year: d.getFullYear() === new Date().getFullYear() ? undefined : "numeric" });
  }
  function day(t) {
    const d = new Date(t * 1000);
    return d.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
  }
  const kindOf = (p) => (p.platform === "ios" ? "iPhone" : p.platform === "android" ? "Android phone" : "phone");
  // "iPhone 16 Pro", or "iPhone" when the phone did not say its model; never "iPhone, iPhone 16 Pro".
  const modelOf = (p) => (p.model && p.model.toLowerCase().includes(kindOf(p).split(" ")[0].toLowerCase()) ? p.model
    : [kindOf(p), p.model].filter(Boolean).join(", "));
  const GRANT_SUB = {
    location: "Where the phone is, only when Rouh asks; you see each time it did",
    contacts: "For people who don't sync contacts with Google or iCloud",
    calendar: "For calendars that live only on the phone",
    camera: "Rouh asks for a photo; you take or pick it",
    clipboard: "Sent only when you press, never read on its own",
  };

  // --- shapes (state is never colour alone) ---------------------------------------------------------
  const ns = "http://www.w3.org/2000/svg";
  function shape(kind) {
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 12 12");
    svg.setAttribute("aria-hidden", "true");
    const p = document.createElementNS(ns, kind === "good" ? "circle" : "path");
    if (kind === "good") { p.setAttribute("cx", "6"); p.setAttribute("cy", "6"); p.setAttribute("r", "5"); }
    else if (kind === "warn") p.setAttribute("d", "M6 1 11 11H1Z");
    else p.setAttribute("d", "M1 1h10v10H1Z");
    p.setAttribute("fill", "currentColor");
    svg.append(p);
    return svg;
  }
  const state = (kind, words) => el("span", { class: `state ${kind}` }, shape(kind), words);
  function phoneGlyph() {
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor"); svg.setAttribute("stroke-width", "1.8");
    svg.innerHTML = '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>';
    return svg;
  }

  // --- what the page holds ---------------------------------------------------------------------------
  let DATA = { phones: [], grants: [], relay: {} };
  let pairing = null;       // {link, qr, expires_at, seconds, address}
  let renaming = null;      // a phone id
  let openPerms = new Set();
  let poll = null, tick = null;

  const live = () => DATA.phones.filter((p) => p.state === "paired");
  const waiting = () => DATA.phones.filter((p) => p.state === "waiting");
  const removed = () => DATA.phones.filter((p) => p.state === "revoked");

  function verdict() {
    const phones = live();
    const relay = DATA.relay || {};
    if (relay.last_error && (!relay.last_ok_at || relay.last_error_at > relay.last_ok_at) && phones.some((p) => p.push))
      return ["Notifications can't reach your phone right now. ", "They go to Telegram until the push relay answers again."];
    if (waiting().length) {
      const w = waiting()[0];
      return [`${w.name} asked to pair. `, "Confirm it below if it is yours."];
    }
    if (pairing && pairing.expires_at > now()) return ["Scan the code below with Rouh Mobile. ", "It works once, for 5 minutes."];
    if (pairing) return ["The code ran out before a phone used it. ", "Make a new one when your phone is ready."];
    if (!phones.length) return ["No phone is paired yet. ", "Add one to get Rouh's notifications and approve with Face ID or your fingerprint."];
    const off = phones.filter((p) => !p.push);
    if (off.length) {
      const p = off[0];
      return [`${p.name} doesn't get notifications. `, p.push_off_why || "Open Rouh Mobile on it and allow notifications."];
    }
    if (phones.length === 1) {
      const p = phones[0];
      return p.last_push_at ? [`${p.name} gets Rouh's notifications. `, `Last one ${ago(p.last_push_at)}.`]
      : [`${p.name} has notifications on. `, "None sent yet: send a test to see one arrive."];
    }
    return [`Your ${phones.length} phones get Rouh's notifications. `, "Each one below says when it was last seen."];
  }

  // --- drawing ---------------------------------------------------------------------------------------
  function draw() {
    const [loud, quiet] = verdict();
    const v = $("#verdict");
    v.replaceChildren(loud, el("span", { class: "quiet" }, quiet));
    // The pairing panel has its own actions while it is open: one primary button on the page.
    $("#addPhone").hidden = Boolean(waiting().length || pairing || renaming);
    drawPairing();
    drawPhones();
    drawTravel();
  }

  function drawPairing() {
    const box = $("#pairing");
    const asked = waiting()[0];
    if (!pairing && !asked) { box.hidden = true; box.replaceChildren(); return; }
    box.hidden = false;
    if (asked) {
      const left = Math.max(0, Math.round((asked.expires_at || 0) - now()));
      box.replaceChildren(
        el("h2", { id: "pairTitle", text: "A phone asked to pair" }),
        el("div", { class: "ask" },
          el("p", { class: "ask-title", text: asked.name }),
          el("dl", { class: "facts" },
            el("dt", { text: "Phone" }), el("dd", { text: modelOf(asked) }),
            el("dt", { text: "Asked" }), el("dd", { text: ago(asked.created_at) }),
            el("dt", { text: "Key print" }), el("dd", { class: "mono", text: asked.key_print }),
          ),
          el("p", { class: "clock-words", text: "If this is the phone in your hand, it shows the same key print in Rouh Mobile." }),
          el("div", { class: "pair-actions" },
            el("button", { class: "primary", type: "button", id: "confirmPhone", onclick: () => act(asked, "confirm", `${asked.name} is paired.`) }, "Confirm this phone"),
            el("button", { class: "secondary", type: "button", onclick: () => act(asked, "refuse", "Refused. That phone can't reach your Rouh.") }, "Refuse"),
          ),
          el("p", { class: "clock-words" }, "Refused by itself in ", el("strong", { text: clock(left) }), " if you do nothing."),
        ),
      );
      return;
    }
    const left = Math.max(0, Math.round(pairing.expires_at - now()));
    const gone = left <= 0;
    const qr = el("div", { class: gone ? "qr gone" : "qr", role: "img", "aria-label": gone ? "The code ran out" : "Pairing code for Rouh Mobile" });
    if (!gone) qr.innerHTML = pairing.qr;
    box.replaceChildren(
      el("h2", { id: "pairTitle", text: gone ? "This code ran out" : "Scan this with Rouh Mobile" }),
      el("div", { class: "pair-body" }, qr,
        el("div", { class: "pair-side" },
          gone
            ? el("p", { class: "clock-words", text: "A code works once, for 5 minutes, so nobody can use one left on the screen." })
            : el("ol", { class: "steps" },
                el("li", { text: "Open Rouh Mobile on your phone." }),
                el("li", { text: "Press Scan and point it at this code." }),
                el("li", { text: "Confirm the phone here when it shows up." })),
          gone ? null : el("div", { class: "clock" },
            el("p", { class: "clock-words", id: "clockWords" }, el("strong", { text: clock(left) }), " left. Waiting for your phone."),
            el("div", { class: "bar", "aria-hidden": "true" }, el("span", { style: `transform: scaleX(${left / pairing.seconds})` }))),
          el("div", { class: "pair-actions" },
            gone ? el("button", { class: "primary", type: "button", onclick: start }, "Make a new code")
                 : el("button", { class: "secondary", type: "button", onclick: stopPairing }, "Close")),
        )),
    );
  }

  const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

  function notifLine(p) {
    if (!p.push) return state("warn", p.push_off_why ? "Off: the phone's push address ran out" : "Off: not allowed on the phone yet");
    if (p.last_push_at && p.last_push_ok === false) return state("warn", `On, but the last one did not go (${ago(p.last_push_at)})`);
    return state("good", p.last_push_at ? `On, last one ${ago(p.last_push_at)}` : "On");
  }

  function drawPhones() {
    const list = $("#phoneList");
    const phones = live();
    $("#phonesTitle").textContent = phones.length === 1 ? "Your phone" : "Your phones";
    $("#phones").hidden = !phones.length;
    $("#empty").hidden = Boolean(phones.length || waiting().length || pairing);
    list.replaceChildren(...phones.map(phoneBlock));
    const gone = removed();
    $("#removed").hidden = !gone.length;
    $("#removedCount").textContent = `Removed (${gone.length})`;
    $("#removedList").replaceChildren(...gone.map((p) => el("li", { text: `${p.name}, removed on ${day(p.revoked_at)}` })));
  }

  function phoneBlock(p) {
    const on = DATA.grants.filter((g) => p.grants[g.id]).length;
    const perms = el("details", { class: "perms", open: openPerms.has(p.id) },
      el("summary", {}, "Permissions ", el("span", { class: "count", text: `${on} of ${DATA.grants.length} on` })),
      el("ul", { class: "perm-list" }, ...DATA.grants.map((g) => {
        const id = `g-${p.id}-${g.id}`;
        return el("li", { class: "perm" },
          el("label", { for: id }, g.words, el("span", { class: "sub", text: GRANT_SUB[g.id] || "" })),
          el("input", { type: "checkbox", role: "switch", class: "switch", id, checked: Boolean(p.grants[g.id]),
            onchange: (e) => grant(p, g, e.target.checked) }));
      })),
      el("p", { class: "perm-note", text: "The phone asks you too, the first time Rouh needs each one." }));
    perms.addEventListener("toggle", () => { if (perms.open) openPerms.add(p.id); else openPerms.delete(p.id); });
    const head = renaming === p.id
      ? el("form", { class: "rename", onsubmit: (e) => { e.preventDefault(); rename(p, $(`#name-${p.id}`).value); } },
          el("label", { for: `name-${p.id}`, text: "Name of this phone" }),
          el("input", { id: `name-${p.id}`, value: p.name, maxlength: "60", autocomplete: "off", required: true }),
          el("button", { class: "primary", type: "submit" }, "Save"),
          el("button", { class: "secondary", type: "button", onclick: () => { renaming = null; draw(); } }, "Cancel"))
      : el("div", {}, el("h3", { class: "phone-name", text: p.name }),
          el("p", { class: "phone-model", text: modelOf(p) }));
    return el("article", { class: "phone", "aria-label": p.name },
      el("div", { class: "phone-top" }, el("div", { class: "glyph" }, phoneGlyph()), head),
      el("dl", { class: "lines" },
        el("dt", { text: "Notifications" }), el("dd", {}, notifLine(p)),
        el("dt", { text: "Last seen" }), el("dd", { text: ago(p.last_seen_at) }),
        el("dt", { text: "Paired" }), el("dd", { text: p.paired_at ? day(p.paired_at) : "" })),
      renaming === p.id ? null : el("div", { class: "phone-actions" },
        el("button", { class: "secondary", type: "button", disabled: !p.push, title: p.push ? null : "Turn notifications on in Rouh Mobile first", onclick: () => test(p) }, "Send a test"),
        el("button", { class: "quiet-btn", type: "button", onclick: () => { renaming = p.id; draw(); $(`#name-${p.id}`).focus(); } }, "Rename"),
        el("button", { class: "quiet-btn", type: "button", onclick: () => askRemove(p) }, "Remove")),
      perms);
  }

  function drawTravel() {
    const relay = DATA.relay || {};
    const t = $("#travel");
    const down = relay.last_error && (!relay.last_ok_at || relay.last_error_at > relay.last_ok_at);
    t.hidden = !live().length;
    t.replaceChildren(
      "Notifications go through Rouh's push relay, the small service that hands them to Apple and Google. They are sealed on this Rouh for each phone, so the relay can't read them. ",
      down ? state("warn", `Not answering (last tried ${ago(relay.last_error_at)}); Telegram meanwhile.`)
           : relay.last_ok_at ? state("good", `Answered ${ago(relay.last_ok_at)}.`) : "");
  }

  // --- what a press does -------------------------------------------------------------------------------
  let toastTimer = null;
  function toast(words, undo) {
    const t = $("#toast");
    t.replaceChildren(el("p", { text: words }));
    if (undo) t.append(el("button", { type: "button", onclick: () => { hideToast(); undo(); } }, "Undo"));
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(hideToast, 6000);
  }
  function hideToast() { $("#toast").hidden = true; }

  async function load() {
    try {
      DATA = await call("GET", "/api/devices/phones");
      $("#loadSaid").hidden = true;
    } catch (e) {
      const s = $("#loadSaid"); s.textContent = e.message; s.hidden = false;
    }
    if (pairing && waiting().length) pairing = null;
    draw();
    keepPolling();
  }

  function keepPolling() {
    const wait = Boolean((pairing && pairing.expires_at > now()) || waiting().length);
    if (wait && !poll) poll = setInterval(() => { if (!document.hidden) load(); }, 2000);
    if (!wait && poll) { clearInterval(poll); poll = null; }
    if (wait && !tick) tick = setInterval(() => { if (pairing && pairing.expires_at <= now()) { draw(); keepPolling(); } else drawPairing(); }, 1000);
    if (!wait && tick) { clearInterval(tick); tick = null; drawPairing(); }
  }

  async function start() {
    try {
      pairing = await call("POST", "/api/devices/phones/add");
      draw();
      keepPolling();
      const t = $("#pairTitle"); if (t) { t.tabIndex = -1; t.focus(); }
    } catch (e) { toast(e.message); }
  }
  function stopPairing() { pairing = null; draw(); keepPolling(); $("#addPhone").focus(); }

  async function act(p, what, words, body) {
    try {
      await call("POST", `/api/devices/phones/${encodeURIComponent(p.id)}/${what}`, body);
      if (what === "confirm") pairing = null;
      toast(words);
      await load();
    } catch (e) { toast(e.message); }
  }
  async function grant(p, g, on) {
    try {
      await call("POST", `/api/devices/phones/${encodeURIComponent(p.id)}/grant`, { grant: g.id, on });
      await load();
      const sw = document.getElementById(`g-${p.id}-${g.id}`); if (sw) sw.focus();  // keep the keyboard's place
      toast(`${g.words}: ${on ? "on" : "off"} for ${p.name}.`, () => grant(p, g, !on));
    } catch (e) { toast(e.message); await load(); }
  }
  async function rename(p, name) {
    const old = p.name;
    renaming = null;
    try {
      await call("POST", `/api/devices/phones/${encodeURIComponent(p.id)}/rename`, { name });
      await load();
      toast(`Renamed to ${name.trim()}.`, () => rename({ ...p, name: name.trim() }, old));
    } catch (e) { toast(e.message); await load(); }
  }
  async function test(p) {
    try {
      const got = await call("POST", `/api/devices/phones/${encodeURIComponent(p.id)}/test`);
      toast(got.sent ? `Sent. ${p.name} should show "Test from Rouh" within a few seconds.`
                     : "It did not go: the push relay did not take it. Rouh will try Telegram for real notifications.");
      await load();
    } catch (e) { toast(e.message); }
  }
  function askRemove(p) {
    const d = $("#removeSheet");
    $("#removeTitle").textContent = `Remove ${p.name}?`;
    $("#removeGo").onclick = async () => { d.close(); await act(p, "revoke", `${p.name} is removed. To use it again, pair it again.`); };
    d.showModal();
    $("#removeCancel").focus();
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("#addPhone").addEventListener("click", start);
    $("#removeCancel").addEventListener("click", () => $("#removeSheet").close());
    document.addEventListener("visibilitychange", () => { if (!document.hidden && poll) load(); });
    load();
  });
})();
