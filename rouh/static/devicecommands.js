/* Devices: what Rouh may ask each device, and what it asked lately (`rouh/mobile_commands.py`, task 218, device
   commands, Petar 5 December 2026). Drawn into each phone card's slot (.dv-cmds-slot) by devicespage.js, and the
   saved places into #dvPlaces. Generic over the device's own catalog (GET /api/devices/phones/<id>/commands), so a
   Mac or a browser shows its own commands. Built from designs/device-commands/a-grants. */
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
  async function call(method, url, body) {
    if (window.DEVICES_FAKE) return window.DEVICES_FAKE(method, url, body);
    const r = await fetch(url, {
      method, credentials: "same-origin",
      headers: method === "GET" ? {} : { "Content-Type": "application/json", "X-CSRFToken": (document.cookie.match(/(?:^|; )rouh_csrftoken=([^;]+)/) || [])[1] || "" },
      body: method === "GET" ? undefined : JSON.stringify(body || {}),
    });
    let data = {};
    try { data = await r.json(); } catch (e) { data = {}; }
    if (!r.ok) throw new Error(data.error || "Rouh did not answer. Try again in a moment.");
    return data;
  }
  // Both files draw the section again every few seconds, from what the server says. Only what came out different is put
  // in the page: a list opened, a place being typed, the control with the focus and the place on the screen stay as the
  // person has them. `data-of` is what the parts' presses know and do not show (the device's name), so a new one counts.
  function sameAs(old, neu) {
    if (!old.isEqualNode(neu)) return false;
    // What is ticked is not in the markup: a switch that was not saved goes back to what the server has.
    if (old.nodeType !== 1) return true;
    const a = old.querySelectorAll("input[type=radio]"), b = neu.querySelectorAll("input[type=radio]");
    return [...a].every((x, i) => x.checked === b[i].checked);
  }
  function patch(host, kids) {
    const want = kids.flat().filter((k) => k !== null && k !== undefined && k !== false && k !== "")
      .map((k) => (k instanceof Node ? k : document.createTextNode(String(k))));
    want.forEach((neu, i) => {
      const old = host.childNodes[i];
      const part = neu.nodeType === 1 && neu.dataset.part;
      if (part) for (const kid of neu.children) kid.dataset.of = neu.dataset.of || "";
      if (!old) { host.append(neu); return; }
      // A card is the same card while it is the same device: its parts are looked at one by one.
      if (part && old.nodeType === 1 && old.dataset.part === part) {
        if (neu.classList.contains("dv-cmds-slot")) { old.dataset.of = neu.dataset.of || ""; return; }   // paint() fills it
        old.dataset.of = neu.dataset.of || "";
        old.setAttribute("aria-label", neu.getAttribute("aria-label") || "");
        patch(old, [...neu.childNodes]);
        return;
      }
      if (old.nodeType === 1 && old.tagName === "DETAILS" && neu.nodeType === 1 && old.className === neu.className) neu.open = old.open;
      if (sameAs(old, neu)) return;
      const at = document.activeElement, id = at && old.contains(at) ? at.id : "";
      old.replaceWith(neu);
      const again = id ? document.getElementById(id) : null;
      if (again) again.focus({ preventScroll: true });
    });
    while (host.childNodes.length > want.length) host.lastChild.remove();
  }
  const now = () => (window.DEVICES_NOW ? window.DEVICES_NOW() : Date.now() / 1000);
  function ago(t) {
    if (!t) return "";
    const s = Math.max(0, now() - t);
    if (s < 60) return "just now";
    if (s < 3600) { const m = Math.round(s / 60); return `${m} min ago`; }
    if (s < 86400) { const h = Math.round(s / 3600); return `${h} h ago`; }
    return new Date(t * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  }
  const ns = "http://www.w3.org/2000/svg";
  function shape(kind) {
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 12 12"); svg.setAttribute("aria-hidden", "true");
    const p = document.createElementNS(ns, kind === "good" ? "circle" : "path");
    if (kind === "good") { p.setAttribute("cx", "6"); p.setAttribute("cy", "6"); p.setAttribute("r", "5"); }
    else if (kind === "warn") p.setAttribute("d", "M6 1 11 11H1Z");
    else if (kind === "wait") p.setAttribute("d", "M6 1a5 5 0 1 0 0 10A5 5 0 0 0 6 1Zm0 2v3.5l2.5 1.5");
    else p.setAttribute("d", "M1 1h10v10H1Z");
    p.setAttribute(kind === "wait" ? "stroke" : "fill", "currentColor");
    if (kind === "wait") { p.setAttribute("fill", "none"); p.setAttribute("stroke-width", "1.6"); }
    svg.append(p);
    return svg;
  }
  const KIND = { done: "good", failed: "bad", refused: "bad", expired: "bad", timeout: "warn", declined: "warn" };
  const kindOf = (a) => (a.unreached ? "bad" : KIND[a.state] || "wait");
  const state = (a) => el("span", { class: `dv-state dv-${kindOf(a)}` }, shape(kindOf(a)), a.state_words);

  const cache = new Map();        // device id -> {catalog, grants, activity, modes}
  const openGrants = new Set();
  const openActs = new Set();
  const showAll = new Set();
  const SHOWN = 8;
  const FROM_HERE = "Asked from Devices";   // kept with the request, and not said again on every row of this very page
  const asking = new Map();       // device id -> {busy, said, kind}
  let places = [];
  let phonesSeen = [];

  function modeWords(c, m, p) {
    if (m === "off") return "Off";
    if (m === "allow") return "Allowed";
    return c.kind === "write" ? (p && p.platform === "macos" ? "On" : p && p.platform === "android" ? "Ask each time" : "Ask, with Face ID") : "Ask each time";
  }
  // A Mac's computer-use steps are kept in line with its apps' grants (Apps Rouh may use), never set one by one.
  const shownGroups = (d) => d.catalog.filter((g) => g.id !== "computer_use");
  function counts(d) {
    const n = { allow: 0, ask: 0, off: 0 };
    for (const g of d.catalog) for (const c of g.commands) n[d.grants[c.name] || "off"]++;
    return [n.allow && `${n.allow} allowed`, n.ask && `${n.ask} ask each time`, n.off && `${n.off} off`].filter(Boolean).join(", ");
  }

  async function load(p) {
    try {
      const d = await call("GET", `/api/devices/phones/${encodeURIComponent(p.id)}/commands`);
      cache.set(p.id, d);
      places = d.places || places;
    } catch (e) { cache.set(p.id, { error: e.message, catalog: [], grants: {}, activity: [] }); }
    paint(p);
    paintPlaces();
  }

  // What the card calls the device in its sentences: a browser and a Mac are not phones.
  const thing = (p) => (p.platform === "chrome" ? "browser" : p.platform === "macos" ? "Mac" : "phone");

  function paint(p) {
    const slot = document.querySelector(`.dv-cmds-slot[data-phone="${CSS.escape(p.id)}"]`);
    if (!slot) return;
    const d = cache.get(p.id);
    if (!d) { slot.replaceChildren(el("p", { class: "dv-dim", text: `Loading what Rouh may ask this ${thing(p)}...` })); return; }
    if (d.error) { slot.replaceChildren(el("p", { class: "dv-said-bad", role: "alert", text: d.error })); return; }
    const canAsk = d.catalog.some((g) => g.commands.some((c) => c.name === "device.status"));
    const parts = [canAsk ? askRow(p) : null, p.platform === "macos" ? appsBlock(p) : null,
      p.platform === "macos" ? touchBlock(p) : null, actsBlock(p, d), grantsBlock(p, d)].filter(Boolean);
    for (const x of parts) x.dataset.of = p.name;
    patch(slot, parts);
  }

  // --- a Mac's apps, for computer use (rouh/computer_use.py, task 219) ------------------------------------
  // Each app Off, Read only, or Read and act; the step-by-step command grants behind them are Rouh's to keep in
  // line with these, so they are not listed per command below.
  const apps = new Map();          // device id -> {apps, known, online, accessibility, asked, error}
  const openApps = new Set();
  const appsLoading = new Set();
  const GRANT = { off: "Off", read: "Read only", act: "Read and act" };
  async function loadApps(p, post) {
    try {
      const d = await call(post ? "POST" : "GET", `/api/devices/phones/${encodeURIComponent(p.id)}/apps${post ? "" : (p.online ? "?live=1" : "")}`, post);
      const was = apps.get(p.id) || {};
      // A grant set from the page keeps the running apps the Mac listed a moment ago.
      if (post && !d.apps.some((a) => a.running) && was.apps) for (const a of was.apps) if (a.running) {
        const row = d.apps.find((x) => x.app === a.app);
        if (row) row.running = true; else d.apps.push({ ...a, grant: "off" });
      }
      apps.set(p.id, d);
      return d;
    } catch (e) {
      if (post) throw e;
      apps.set(p.id, { error: e.message, apps: [], known: [] });
    } finally { if (!post) paint(p); }
  }
  async function setApp(p, a, grant, was) {
    try {
      await loadApps(p, { app: a.app, name: a.name, grant });
      paint(p);
      const s = document.getElementById(`dv-a-${p.id}-${a.app.replace(/[^a-z0-9]/gi, "-")}-${grant}`); if (s) s.focus();
      toast(`${a.name}: ${GRANT[grant].toLowerCase()} for Rouh on ${p.name}.`, () => setApp(p, a, was, grant));
    } catch (e) { toast(`Not saved: ${a.name} stays ${GRANT[was].toLowerCase()}. ${e.message}`); paint(p); }
  }
  function appsBlock(p) {
    const d = apps.get(p.id);
    if (!d && !appsLoading.has(p.id)) { appsLoading.add(p.id); loadApps(p).finally(() => appsLoading.delete(p.id)); }
    const rows = d ? d.apps : [];
    const allowed = rows.filter((a) => a.grant !== "off");
    // The names themselves while they fit, so the closed row already answers "which apps?".
    const count = !d ? "loading" : d.error ? "could not load" : !allowed.length ? "none yet"
      : allowed.length <= 3 ? allowed.map((a) => `${a.name} (${GRANT[a.grant].toLowerCase()})`).join(", ") : `${allowed.length} allowed`;
    const listed = new Set(rows.map((a) => a.app));
    const choices = d ? [...rows.filter((a) => a.grant === "off" && !a.never).map((a) => ({ app: a.app, name: a.name, running: a.running })),
      ...(d.known || []).filter((k) => !listed.has(k.app))] : [];
    const box = el("details", { class: "dv-perms dv-apps", open: openApps.has(p.id) },
      // The open state is kept at the press itself: a redraw between the press and the browser's later "toggle"
      // event (the list arriving from the Mac) used to close it again under the person's finger.
      el("summary", { onclick: () => {
        if (box.open) { openApps.delete(p.id); return; }
        openApps.add(p.id);
        // On a phone the row sits low on the screen: bring what opened into view, or only the arrow seems to move.
        requestAnimationFrame(() => {
          const now = document.querySelector(`.dv-cmds-slot[data-phone="${CSS.escape(p.id)}"] details.dv-apps`);
          if (now) now.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
        });
      } },
        "Apps Rouh may use ", el("span", { class: "dv-count", text: count })),
      !d ? el("p", { class: "dv-dim", text: "Loading the apps..." })
        : d.error ? el("p", { class: "dv-said-bad", role: "alert", text: d.error }) : [
        el("p", { class: "dv-perm-note dv-apps-lead", text: "Read only: Rouh may look at the app's windows. Read and act: it may also click and type there. Ask Rouh in any chat, such as \u201cOpen TextEdit and write my shopping list\u201d. Whether sending, deleting, submitting and saving over wait for your Touch ID is yours to set, below." }),
        d.online === false ? el("p", { class: "dv-dim", text: `${p.name} is not connected now. What you set here still counts: the Mac takes it the moment Rouh for Mac connects.` }) : null,
        d.accessibility === false ? el("p", { class: "dv-said-bad", role: "alert", text: "Rouh for Mac cannot see or press anything in apps yet. On the Mac: System Settings, Privacy & Security, Accessibility, turn on Rouh for Mac." }) : null,
        d.asked ? el("p", { class: "dv-dim", text: `The Mac did not list its running apps: ${d.asked}` }) : null,
        rows.length ? el("ul", { class: "dv-perm-list" }, ...rows.map((a) => {
          const id = `dv-a-${p.id}-${a.app.replace(/[^a-z0-9]/gi, "-")}`;
          const sub = a.never ? "Never Rouh's: you use it yourself" : a.running ? "Open on the Mac now" : "";
          return el("li", { class: "dv-perm" },
            el("div", { class: "dv-cmd-words", id: `${id}-l` }, a.name, sub ? el("span", { class: "dv-sub", text: sub }) : null),
            a.never ? el("span", { class: "dv-dim", text: "Off" }) : el("div", { class: "dv-seg", role: "radiogroup", "aria-labelledby": `${id}-l` },
              ...["off", "read", "act"].map((x) => el("span", { class: "dv-seg-item" },
                el("input", { type: "radio", name: id, id: `${id}-${x}`, value: x, checked: x === a.grant, onchange: () => setApp(p, a, x, a.grant) }),
                el("label", { for: `${id}-${x}`, text: GRANT[x] })))));
        })) : el("p", { class: "dv-dim dv-act-empty", text: "No app yet. The first time Rouh needs one, the Mac asks you: Read only, Read and act, or Don't allow. Or add one here." }),
        choices.length ? el("form", { class: "dv-app-add", onsubmit: (e) => {
            e.preventDefault();
            const pick = choices.find((c) => c.app === $(`#dv-add-${p.id}`).value);
            if (pick) setApp(p, pick, $(`#dv-add-g-${p.id}`).value, "off");
          } },
          el("label", { for: `dv-add-${p.id}`, text: "Add an app" }),
          el("select", { id: `dv-add-${p.id}` }, ...choices.map((c) => el("option", { value: c.app, text: c.running ? `${c.name} (open now)` : c.name }))),
          el("label", { for: `dv-add-g-${p.id}`, text: "Rouh may" }),
          el("select", { id: `dv-add-g-${p.id}` }, el("option", { value: "act", text: "Read and act" }), el("option", { value: "read", text: "Read only" })),
          el("button", { class: "dv-secondary", type: "submit" }, "Allow")) : null,
        el("p", { class: "dv-perm-note", text: "Keychain Access, System Settings, Terminal, password managers and banking apps can never be allowed. The Mac keeps its own signed copy of these and checks every step again." })]);
    return box;
  }

  // --- a Mac's Touch ID switches (rouh/computer_use.py, TOUCH_ID; Petar, 10 December 2026) ----------------
  // One switch for each kind of step that commits; paying always asks. The data comes with the apps' answer.
  const openTouch = new Set();
  const ONOFF = { on: "Touch ID", off: "No Touch ID" };
  async function setTouch(p, t, on) {
    try {
      const d = await call("POST", `/api/devices/phones/${encodeURIComponent(p.id)}/apps`, { touch_id: t.id, on });
      const was = apps.get(p.id) || {};
      apps.set(p.id, { ...was, touch_id: d.touch_id });
      paint(p);
      const s = document.getElementById(`dv-t-${p.id}-${t.id}-${on ? "on" : "off"}`); if (s) s.focus();
      toast(d.said || `${t.words}: saved.`, () => setTouch(p, t, !on));
    } catch (e) { toast(`Not saved: ${t.words} stays as it was. ${e.message}`); paint(p); }
  }
  function touchBlock(p) {
    const d = apps.get(p.id);
    const rows = (d && d.touch_id) || [];
    const off = rows.filter((t) => !t.on);
    const count = !d ? "loading" : d.error ? "could not load" : !rows.length ? "" :
      !off.length ? `on for all ${rows.length}: sending, deleting, paying and more` : `off for ${off.map((t) => t.words.toLowerCase().replace(/^changing /, "")).join(", ")}`;
    const box = el("details", { class: "dv-perms dv-touch", open: openTouch.has(p.id) },
      el("summary", {}, "When Rouh asks for your Touch ID ", el("span", { class: "dv-count", text: count })),
      !d ? el("p", { class: "dv-dim", text: "Loading..." }) : d.error ? el("p", { class: "dv-said-bad", role: "alert", text: d.error }) : [
        el("p", { class: "dv-perm-note dv-apps-lead", text: `One switch for each kind of step that cannot be taken back, such as sending a message. On: Rouh stops first and your Mac and phone ask for your Touch ID or Face ID. Off: Rouh does it as soon as you ask, still only in the apps you allowed above.` }),
        el("ul", { class: "dv-perm-list" }, ...rows.map((t) => {
          const id = `dv-t-${p.id}-${t.id}`;
          return el("li", { class: "dv-perm" },
            el("div", { class: "dv-cmd-words", id: `${id}-l` }, t.words, t.locked ? el("span", { class: "dv-sub", text: "Always asks: spending money is yours to approve" }) : null),
            t.locked ? el("span", { class: "dv-dim", text: "Touch ID" }) : el("div", { class: "dv-seg", role: "radiogroup", "aria-labelledby": `${id}-l` },
              ...["on", "off"].map((x) => el("span", { class: "dv-seg-item" },
                el("input", { type: "radio", name: id, id: `${id}-${x}`, value: x, checked: (x === "on") === t.on, onchange: () => setTouch(p, t, x === "on") }),
                el("label", { for: `${id}-${x}`, text: ONOFF[x] })))));
        })),
        el("p", { class: "dv-perm-note", text: "A switch turned off reaches the Mac at Rouh's next step there. Rouh for Mac 0.5.13 or newer takes it; an older one still asks for Touch ID every time." })]);
    box.addEventListener("toggle", () => { if (box.open) openTouch.add(p.id); else openTouch.delete(p.id); });
    return box;
  }

  function grantsBlock(p, d) {
    const groups = shownGroups(d);
    const box = el("details", { class: "dv-perms dv-cmds", open: openGrants.has(p.id) },
      el("summary", {}, p.platform === "macos" ? "What Rouh may ask: folders " : "What Rouh may ask ", el("span", { class: "dv-count", text: counts({ ...d, catalog: groups }) })),
      ...groups.map((g) => el("div", { class: "dv-cmd-group", role: "group", "aria-labelledby": `dv-cg-${p.id}-${g.id}` },
        el("h4", { id: `dv-cg-${p.id}-${g.id}`, text: g.words }),
        el("ul", { class: "dv-perm-list" }, ...g.commands.map((c) => {
          const id = `dv-c-${p.id}-${c.name.replace(/[^a-z0-9]/gi, "-")}`;
          const raw = d.grants[c.name] || "off";
          // On a Mac a change is allowed only through its Touch ID switch for folders (above): shown on its "ask" row.
          const m = c.kind === "write" && raw === "allow" ? "ask" : raw;
          const sub = c.kind === "write" ? (p.platform === "macos" ? (raw === "allow" ? "No Touch ID: you turned it off above" : "Needs your Touch ID, or Face ID on the phone") : "") : c.screen ? "Needs you on the phone: you take, pick or tap" : "";
          return el("li", { class: "dv-perm" },
            el("div", { class: "dv-cmd-words", id: `${id}-l` }, c.words, sub ? el("span", { class: "dv-sub", text: sub }) : null),
            el("div", { class: "dv-seg", role: "radiogroup", "aria-labelledby": `${id}-l` }, ...c.modes.map((x) => {
              const rid = `${id}-${x}`;
              return el("span", { class: "dv-seg-item" },
                el("input", { type: "radio", name: id, id: rid, value: x, checked: x === m, onchange: () => setMode(p, c, x, m) }),
                el("label", { for: rid, text: modeWords(c, x, p) }));
            })));
        })))),
      el("p", { class: "dv-perm-note", text: `Allowed ones can run in the background without asking. The ${thing(p)} keeps its own signed copy of these and refuses anything not allowed there${thing(p) === "phone" ? `; ${p.platform === "android" ? "Android" : "the iPhone"} also asks you the first time each one is used` : ""}.` }));
    box.addEventListener("toggle", () => { if (box.open) openGrants.add(p.id); else openGrants.delete(p.id); });
    return box;
  }

  function askRow(p) {
    const a = asking.get(p.id) || {};
    return el("div", { class: "dv-ask-row" },
      el("button", { class: "dv-secondary", type: "button", disabled: a.busy || p.state !== "paired", "aria-busy": a.busy ? "true" : null,
        onclick: () => askStatus(p) }, a.busy ? "Asking..." : "Ask for its status now"),
      el("p", { class: "dv-ask-said", "aria-live": "polite" }, a.said ? el("span", { class: `dv-state dv-${a.kind}` }, shape(a.kind), a.said)
        : p.push === false && !["macos", "chrome"].includes(p.platform) ? el("span", { class: "dv-dim", text: "Its notifications are off, so a request will not reach it until Rouh is opened on it." }) : ""));
  }

  function actsBlock(p, d) {
    const acts = d.activity || [];
    const today = acts.filter((a) => now() - (a.at || 0) < 86400).length;
    const last = acts[0];
    const all = showAll.has(p.id);
    const rows = all ? acts : acts.slice(0, SHOWN);
    const box = el("details", { class: "dv-perms dv-acts", open: openActs.has(p.id) },
      el("summary", {}, "What Rouh asked lately ", el("span", { class: "dv-count",
        text: last ? `${today} today; last: ${last.words.split(",")[0]}, ${last.state_words[0].toLowerCase()}${last.state_words.slice(1)}, ${ago(last.at)}${last.chat_title ? `, in the chat ${last.chat_title}` : ""}` : "nothing yet" })),
      acts.length ? el("ol", { class: `dv-act-list${all ? " dv-act-scroll" : ""}`, tabindex: all ? "0" : null,
        "aria-label": all ? `All ${acts.length} requests, scrolls inside` : null }, ...rows.map((x) => {
        const on = d.grants[x.name] && d.grants[x.name] !== "off" && x.state !== "approval";
        const c = { name: x.name, words: x.words, kind: x.kind };
        return el("li", { class: "dv-act" },
          el("div", { class: "dv-act-top" },
            el("span", { class: "dv-act-what", text: x.words || x.name }), state(x),
            el("time", { class: "dv-dim", datetime: new Date((x.at || 0) * 1000).toISOString(), text: ago(x.at) })),
          x.why && x.why !== FROM_HERE ? el("p", { class: "dv-act-why", text: x.why }) : null,
          (x.summary || x.error) ? el("p", { class: `dv-act-got${x.error ? " dv-bad-text" : ""}`, text: x.summary || x.error }) : null,
          x.extra && (x.extra.site || x.extra.title) ? el("p", { class: "dv-dim", text: [x.extra.title, x.extra.site].filter(Boolean).join(" - ") }) : null,
          x.state === "approval" && x.decision ? el("p", { class: "dv-dim", text: p.platform === "macos" ? `Decision ${x.decision}: approve it with Touch ID on the Mac, or Face ID on your phone.` : `Decision ${x.decision}: approve it in the notification on your phone${p.platform === "android" ? "" : ", with Face ID"}.` }) : null,
          (x.chat_path || x.task_path || on) ? el("div", { class: "dv-act-do" },
            // The chat it was asked from first: the work happens in the chat, and reaches a task through it.
            x.chat_path ? el("a", { class: "dv-act-task", href: x.chat_path }, `In the chat ${x.chat_title || ""}`.trim() + (x.task ? `, task ${x.task}` : "")) : null,
            x.task_path && !x.chat_path ? el("a", { class: "dv-act-task", href: x.task_path }, `Task ${x.task}${x.task_title ? `: ${x.task_title}` : ""}`) : null,
            on ? el("button", { class: "dv-quiet-btn", type: "button", title: `Rouh may no longer ${String(x.words || x.name).toLowerCase()} on this device`,
              onclick: () => setMode(p, c, "off", d.grants[x.name]) }, "Turn this off") : null) : null);
      })) : el("p", { class: "dv-dim dv-act-empty", text: p.platform === "chrome" ? "When Rouh asks this browser for anything - to read a page, click or type - each request shows here: when, why, and what came back."
        : `When Rouh asks this ${thing(p)} for anything - its status, a photo, a contact - each request shows here: when, why, and what came back.` }),
      acts.length > SHOWN ? el("button", { class: "dv-quiet-btn dv-more", type: "button", "aria-expanded": all ? "true" : "false",
        onclick: () => { if (all) showAll.delete(p.id); else showAll.add(p.id); paint(p); } }, all ? `Show the newest ${SHOWN}` : `Show all ${acts.length}`) : null);
    box.addEventListener("toggle", () => { if (box.open) openActs.add(p.id); else openActs.delete(p.id); });
    return box;
  }

  function toast(words, undo) {
    const t = $("#dvToast");
    if (!t) return;
    t.replaceChildren(el("span", { text: words }), undo ? el("button", { type: "button", class: "dv-quiet-btn", onclick: () => { t.hidden = true; undo(); } }, "Undo") : "");
    t.hidden = false;
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => { t.hidden = true; }, 6000);
  }

  async function setMode(p, c, mode, was) {
    try {
      await call("POST", `/api/devices/phones/${encodeURIComponent(p.id)}/command`, { command: c.name, mode });
      const d = cache.get(p.id); if (d) d.grants[c.name] = mode;
      paint(p);
      const s = document.getElementById(`dv-c-${p.id}-${c.name.replace(/[^a-z0-9]/gi, "-")}-${mode}`); if (s) s.focus();
      toast(`${c.words}: ${modeWords(c, mode, p).toLowerCase()} on ${p.name}.`, () => setMode(p, c, was, mode));
    } catch (e) { toast(`Not saved: ${c.words} stays ${modeWords(c, was, p).toLowerCase()}. ${e.message}`); paint(p); }
  }

  async function askStatus(p) {
    asking.set(p.id, { busy: true, said: `Asking ${p.name}; it has 25 seconds to answer...`, kind: "wait" });
    paint(p);
    try {
      const got = await call("POST", `/api/devices/phones/${encodeURIComponent(p.id)}/ask`, { command: "device.status", why: FROM_HERE });
      const c = got.command || {};
      const said = c.state === "done" ? c.summary
        : c.state === "refused" ? `Not asked: it is off for ${p.name}. Set it to Ask each time or Allowed below.`
        : c.unreached ? (p.platform === "macos" ? "Could not reach this Mac. Wake it or turn it on, open Rouh for Mac, then ask again."
          : p.platform === "chrome" ? "Could not reach this browser. Open Chrome with Rouh in Your Browser on, then ask again."
          : `Could not reach ${p.name}: its notification did not go out. Open Rouh on the phone.`)
        : c.state === "timeout" && thing(p) !== "phone" ? `No answer from ${p.name} in 25 seconds. Check that it is awake, then ask again.`
        : c.state === "timeout" ? `No answer in 25 seconds: ${p.platform === "android" ? "Android" : "iPhone"} may have held back the background wake. Rouh asked you with a notification on ${p.name} instead.`
        : c.state === "asked" ? `Asked on ${p.name}: tap Allow once there to answer.` : got.said;
      asking.set(p.id, { said, kind: c.state === "done" ? "good" : c.state === "refused" || c.unreached ? "bad" : "warn" });
    } catch (e) { asking.set(p.id, { said: e.message, kind: "bad" }); }
    await load(p);
  }

  // --- saved places --------------------------------------------------------------------------------------
  function paintPlaces() {
    const box = $("#dvPlaces");
    if (!box) return;
    // Arriving and leaving with the app closed is the iPhone's: Google Play lets an app of this kind watch no places.
    const live = phonesSeen.filter((p) => p.state === "paired" && p.platform !== "android");
    box.hidden = !live.length;
    if (!live.length) return;
    const list = places.length ? el("ul", { class: "dv-place-list" }, ...places.map((pl) => el("li", { class: "dv-place" },
      el("div", {}, el("p", { class: "dv-place-name", text: pl.name }),
        el("p", { class: "dv-dim", text: [`within ${pl.radius} m`, pl.since ? `${pl.state === "here" ? "Here" : "Left"} ${ago(pl.since)}` : "No arrive or leave yet"].join(" · ") })),
      el("button", { class: "dv-quiet-btn", type: "button", onclick: () => dropPlace(pl) }, "Remove"))))
      : el("p", { class: "dv-dim", text: "No places yet. Name one, such as Home or Office, and your device tells Rouh when you arrive or leave, even with the app closed." });
    patch(box, [
      el("h2", { id: "dvPlacesTitle", text: "Saved places" }),
      el("p", { class: "dv-dim", text: "Coordinates stay in this Rouh; only place names are ever said to anyone. The device needs Location: Always for this." }),
      list,
      el("form", { class: "dv-place-form", onsubmit: addPlace },
        el("label", { for: "dvPlName", text: "Name" }), el("input", { id: "dvPlName", required: true, maxlength: "60", placeholder: "Gym", autocomplete: "off" }),
        el("label", { for: "dvPlAt", text: "Latitude, longitude" }), el("input", { id: "dvPlAt", required: true, placeholder: "42.6977, 23.3219", inputmode: "decimal", autocomplete: "off" }),
        el("label", { for: "dvPlR", text: "Radius, metres" }), el("input", { id: "dvPlR", type: "number", min: "100", max: "2000", step: "50", value: "150" }),
        el("button", { class: "dv-secondary", type: "submit" }, "Add place")),
      places.length ? el("button", { class: "dv-secondary dv-send-places", type: "button", onclick: sendPlaces }, `Send ${places.length === 1 ? "this place" : `these ${Math.min(places.length, 20)} places`} to ${live.filter((p) => p.platform === "ios").map((p) => p.name).join(" and ") || "your iPhone"}`) : null]);
  }

  async function addPlace(e) {
    e.preventDefault();
    const at = ($("#dvPlAt").value || "").split(/[,\s]+/).filter(Boolean).map(Number);
    if (at.length !== 2 || at.some((x) => !Number.isFinite(x))) { toast("Write the place as latitude, longitude, such as 42.6977, 23.3219."); return; }
    try {
      const got = await call("POST", "/api/devices/places", { name: $("#dvPlName").value, lat: at[0], lon: at[1], radius: Number($("#dvPlR").value) || 150 });
      places = got.places || places;
      paintPlaces();
      e.target.reset();
      toast("Place saved. Send it to the phone so it watches it.");
    } catch (err) { toast(err.message); }
  }
  async function dropPlace(pl) {
    try {
      const got = await call("POST", "/api/devices/places", { drop: pl.id });
      places = got.places || [];
      paintPlaces();
      toast(`${pl.name} removed.`, async () => { await call("POST", "/api/devices/places", pl); places.push(pl); paintPlaces(); });
    } catch (err) { toast(err.message); }
  }
  async function sendPlaces() {
    const live = phonesSeen.filter((p) => p.state === "paired");
    for (const p of live.filter((x) => x.platform === "ios")) {
      try { await call("POST", `/api/devices/phones/${encodeURIComponent(p.id)}/ask`, { command: "location.watch", why: "Watch your saved places" }); }
      catch (err) { toast(err.message); return; }
      load(p);
    }
    toast("Sent. The phone asks to watch them; if it is off on the phone, the request shows under What Rouh asked lately.");
  }

  // What devicespage.js calls after it draws the phone cards.
  window.RouhDeviceCommands = {
    patch,
    fill(phones) {
      phonesSeen = phones || [];
      for (const p of phonesSeen) {
        if (p.state !== "paired") continue;
        if (cache.has(p.id)) paint(p); else { paint(p); load(p); }
      }
      paintPlaces();
    },
    refresh() { for (const p of phonesSeen) if (p.state === "paired") { if (p.platform === "macos") apps.delete(p.id); load(p); } },
  };
})();
