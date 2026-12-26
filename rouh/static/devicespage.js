// SPDX-License-Identifier: Apache-2.0
// Anatomy, Connections, Devices: the person's phones with Rouh Mobile (rouh/web/mobile.py, rouh/mobile.py, task 218),
// at /anatomy/connections/devices. A section of Anatomy inside Rouh's own page since 5 December 2026 (step 218-13),
// drawn into #dvPage; until then a page of its own at /devices, which now sends on here.
// Anatomy tells it when it shows and when it is left (`settingsPages` in app/runs.js, window.RouhDevices): it reads
// /api/devices/phones while it shows, every two seconds while a pairing waits for a phone, and every five while a
// device that stays online (a browser, a Mac, a robot) is listed, so its Now line follows its socket.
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
    if (r.status === 401) { location.href = "/login"; return {}; }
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
  const kindOf = (p) => (p.platform === "ios" ? "iPhone" : p.platform === "android" ? "Android phone"
    : p.platform === "macos" ? "Mac" : p.platform === "chrome" ? "Chrome" : "phone");
  // A phone is reached by push and has the phone's permissions; a Mac (Rouh for Mac) keeps a line open
  // to Rouh instead, and its folders are chosen on the Mac itself.
  const isPhone = (p) => p.platform === "ios" || p.platform === "android";
  // "a Mac" / "a phone", and the app that shows the key print.
  const noun = (p) => (p.platform === "macos" ? "Mac" : p.platform === "chrome" ? "browser" : isPhone(p) ? "phone" : "device");
  const appOf = (p) => (p.platform === "macos" ? "Rouh for Mac" : p.platform === "chrome" ? "Rouh in Your Browser" : "Rouh Mobile");
  // "iPhone 16 Pro", or "iPhone" when the phone did not say its model; never "iPhone, iPhone 16 Pro".
  // An iPhone says its model as Apple's code ("iPhone15,3"); people know it by its name.
  const IPHONES = {
    "iPhone12,1": "iPhone 11", "iPhone12,3": "iPhone 11 Pro", "iPhone12,5": "iPhone 11 Pro Max", "iPhone12,8": "iPhone SE (2nd generation)",
    "iPhone13,1": "iPhone 12 mini", "iPhone13,2": "iPhone 12", "iPhone13,3": "iPhone 12 Pro", "iPhone13,4": "iPhone 12 Pro Max",
    "iPhone14,4": "iPhone 13 mini", "iPhone14,5": "iPhone 13", "iPhone14,2": "iPhone 13 Pro", "iPhone14,3": "iPhone 13 Pro Max",
    "iPhone14,6": "iPhone SE (3rd generation)", "iPhone14,7": "iPhone 14", "iPhone14,8": "iPhone 14 Plus",
    "iPhone15,2": "iPhone 14 Pro", "iPhone15,3": "iPhone 14 Pro Max", "iPhone15,4": "iPhone 15", "iPhone15,5": "iPhone 15 Plus",
    "iPhone16,1": "iPhone 15 Pro", "iPhone16,2": "iPhone 15 Pro Max",
    "iPhone17,1": "iPhone 16 Pro", "iPhone17,2": "iPhone 16 Pro Max", "iPhone17,3": "iPhone 16", "iPhone17,4": "iPhone 16 Plus", "iPhone17,5": "iPhone 16e",
  };
  const modelOf = (p) => IPHONES[p.model] || (p.model && p.model.toLowerCase().includes(kindOf(p).split(" ")[0].toLowerCase()) ? p.model
    : [kindOf(p), p.model].filter(Boolean).join(", "));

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
  const state = (kind, words) => el("span", { class: `dv-state dv-${kind}` }, shape(kind), words);
  function phoneGlyph() {
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor"); svg.setAttribute("stroke-width", "1.8");
    svg.innerHTML = '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>';
    return svg;
  }

  // --- what the page holds ---------------------------------------------------------------------------
  let DATA = { phones: [], grants: [], relay: {} };
  let copiedAt = 0, copyFailed = false;         // when Copy pairing code was last pressed, so the button says Copied
  let pairing = null;       // {link, qr, expires_at, seconds, address}
  let renaming = null;      // a phone id
  let poll = null, tick = null;
  // A device that stays online (the Chrome extension, Rouh for Mac) comes and goes on its own: its socket
  // opens a moment after Confirm, and closes when the browser does. While one is listed and the section is
  // on the screen, its "Now" line is read again every few seconds, so it never says what was true a minute ago.
  let watch = null;
  const WATCH_MS = 5000;
  let open = false;           // whether Anatomy shows this section now

  // --- Rouh Mobile's own web view (task 218, step 218-23: pairing on the same phone) ---------------
  // In the app there is no second screen to scan: the code's rouh://pair link is opened by the app itself,
  // which pairs, then brings this page back with ?confirm=<its id> to be confirmed here. After a Confirm (or
  // Refuse) the page hands back to the app with rouh://paired. The address asked is read from the page's own
  // navigation, since Anatomy may have tidied the address bar by the time this runs.
  const inApp = /RouhMobile\//.test(navigator.userAgent || "") || Boolean(window.DEVICES_IN_APP);
  const asked = (() => {
    let href = location.href;
    try { const nav = performance.getEntriesByType("navigation")[0]; if (nav && nav.name) href = nav.name; } catch (e) { /* the address bar */ }
    try { const q = new URL(href, location.href).searchParams; return { pair: q.get("pair") === "phone", confirm: q.get("confirm") || "" }; }
    catch (e) { return { pair: false, confirm: "" }; }
  })();
  let selfPair = inApp && asked.pair;   // make a code and open it in the app, once
  let tidy = null;                       // {id, name}: the phone just confirmed here, before handing back
  const backToApp = (id, refused) => {
    const to = `rouh://paired?device=${encodeURIComponent(id)}${refused ? "&refused=1" : ""}`;
    if (window.DEVICES_GO) window.DEVICES_GO(to); else location.href = to;
  };

  const live = () => DATA.phones.filter((p) => p.state === "paired");
  const waiting = () => DATA.phones.filter((p) => p.state === "waiting");
  const removed = () => DATA.phones.filter((p) => p.state === "revoked");

  function verdict() {
    const phones = live();
    const relay = DATA.relay || {};
    if (relay.last_error && (!relay.last_ok_at || relay.last_error_at > relay.last_ok_at) && phones.some((p) => isPhone(p) && p.push))
      return ["Notifications can't reach your phone right now. ", "The service that hands them to Apple and Google is not answering, so they go to Telegram meanwhile. Nothing for you to do: each new one tries the phone again."];
    if (waiting().length) {
      const w = waiting()[0];
      return [`${w.name} asked to pair. `, "Confirm it below if it is yours."];
    }
    if (pairing && pairing.expires_at > now() && inApp) return ["Pairing this phone with your Rouh. ", "The code works once, for 5 minutes."];
    if (pairing && pairing.expires_at > now()) return ["Scan the code below with Rouh Mobile, open it in Rouh for Mac, or copy it as the pairing code for Rouh in Your Browser. ", "It works once, for 5 minutes."];
    if (pairing) return ["The code ran out before a device used it. ", "Make a new one when your device is ready."];
    if (!phones.length) return ["No device is paired yet. ", "Press Add device to start."];
    const off = phones.filter((p) => isPhone(p) && !p.push);
    if (off.length) {
      const p = off[0];
      return [`${p.name} doesn't get notifications. `, p.push_off_why || "Open Rouh Mobile on it and allow notifications."];
    }
    if (phones.length === 1 && !isPhone(phones[0])) {
      const p = phones[0];
      if (p.platform === "macos") return p.online
        ? [`${p.name} is connected. `, "Rouh reaches the folders you connect in Rouh for Mac and the apps you allow below."]
        : [`Rouh can't reach ${p.name} right now. `, "It is still paired, and connects by itself once it is awake."];
      return [`${p.name} is paired. `, p.platform === "chrome"
        ? `Rouh works only in its own tab group there, and asks before it submits or pays. ${p.online ? "Online now." : `Last seen ${ago(p.last_seen_at)}.`}`
        : `Rouh reaches the folders you connect in Rouh for Mac and the apps you allow below. ${p.online ? "Connected now." : `Last seen ${ago(p.last_seen_at)}.`}`];
    }
    if (phones.length === 1) {
      const p = phones[0];
      return p.last_push_at ? [`${p.name} gets Rouh's notifications. `, `Last one ${ago(p.last_push_at)}.`]
      : [`${p.name} has notifications on. `, "None sent yet: send a test to see one arrive."];
    }
    return [`Your ${phones.length} devices are paired. `, "Each one below says when it was last seen."];
  }

  // Put in only what came out different (devicecommands.js), so a redraw never moves or closes what the person has.
  const patch = (host, kids) => (window.RouhDeviceCommands ? window.RouhDeviceCommands.patch(host, kids)
    : host.replaceChildren(...kids.filter((k) => k !== null && k !== undefined && k !== "")));

  // --- drawing ---------------------------------------------------------------------------------------
  function draw() {
    const [loud, quiet] = verdict();
    const v = $("#dvVerdict");
    patch(v, [loud, el("span", { class: "dv-quiet" }, quiet)]);
    // The pairing panel has its own actions while it is open: one primary button on the page.
    $("#dvAdd").hidden = Boolean(waiting().length || pairing || renaming || tidy);
    drawPairing();
    drawPhones();
    drawTravel();
    drawRobot();
  }

  // --- a robot of their own (rouh/web/robotchat.py) ----------------------------------------------------
  // What it needs and Connect a robot; then, until its program runs, the steps on the robot; then the robot.
  // The program is handed over as a file with this Rouh's address and the robot's key in it.
  let ROBOT = null;             // {robots: [{name, chat, starter, waiting, online, last_used_at}], voice, here_only}
  const robot = () => (ROBOT && (ROBOT.robots.find((r) => !r.waiting) || ROBOT.robots[0])) || null;

  function drawRobot() {
    const box = $("#dvRobot");
    box.hidden = !ROBOT;
    if (!ROBOT) return;
    const r = robot();
    const novoice = ROBOT.voice ? null : el("p", { class: "dv-robot-words" },
      state("warn", "Rouh's voice is off."), " A robot can't hear or speak without it. ",
      el("a", { href: "/anatomy/connections/keys" }, "Add an ElevenLabs key"));
    patch(box, [el("h2", { id: "dvRobotTitle", text: r && !r.waiting ? "Your robot" : r ? "Finish on the robot" : "Make a robot from a Raspberry Pi" }),
      el("div", { class: "dv-phone", "data-part": r ? (r.waiting ? "robot-steps" : "robot-here") : "robot-none" },
        novoice, ...(!r ? robotNone() : r.waiting ? robotSteps(r) : robotHere(r)))]);
  }

  // Opened at 127.0.0.1 with no web address, Rouh can be found by nothing but its own computer: the address first.
  const robotNone = () => [
    el("p", { class: "dv-robot-words" }, "Talk to Rouh in the room, and it answers out loud. You need a Raspberry Pi, or any other Linux computer, with a microphone, a speaker and a keyboard: you press Enter on it to talk."),
    ROBOT.here_only ? el("p", { class: "dv-robot-words" }, state("warn", "First, Rouh needs a web address."), " Connecting it to rouh.land, on the page Your Rouh, gives it one.") : null,
    el("p", { class: "dv-robot-words dv-dim" }, "Wheels, a head or a camera take a program you write yourself."),
    el("div", { class: "dv-pair-actions" },
      ROBOT.here_only ? el("a", { class: "dv-secondary dv-robot-address", href: "/anatomy/your-rouh" }, "Open Your Rouh") : null,
      el("button", { class: `${ROBOT.here_only ? "dv-quiet-btn" : "dv-secondary"} dv-robot-connect`, type: "button", onclick: connectRobot },
        ROBOT.here_only ? "Make Rouh's own computer the robot" : "Connect a robot")),
  ];

  const robotSteps = (r) => [
    el("ol", { class: "dv-steps" },
      el("li", {}, "Get ", el("code", { text: "rouh-robot.py" }), " onto ", ROBOT.here_only ? "the computer Rouh runs on" : "the robot",
        ": copy it from your downloads, or open this page in the robot's own browser and press Download a new file. It holds the robot's key, so keep it to yourself."),
      el("li", {}, "Open a terminal there (the window for typing commands), in the file's folder. Install what the robot needs to hear and speak:",
        el("pre", { class: "dv-robot-code", text: "sudo apt install -y python3-websocket alsa-utils" }), "Then start it:",
        el("pre", { class: "dv-robot-code", text: "python3 rouh-robot.py" })),
      el("li", { text: "Press Enter, say something, and press Enter again. Rouh answers out loud." })),
    el("p", { class: "dv-robot-words dv-dim", text: "Waiting for the robot to connect." }),
    el("div", { class: "dv-pair-actions" },
      el("button", { class: "dv-secondary dv-robot-connect", type: "button", onclick: connectRobot }, "Download a new file"),
      el("button", { class: "dv-quiet-btn dv-robot-off", type: "button", onclick: () => robotOff(r, "The downloaded file no longer works.") }, "Cancel this robot")),
  ];

  const robotHere = (r) => [
    el("p", { class: "dv-robot-words" }, r.online ? state("good", "Connected") : state("warn", "Not connected"),
      r.online ? null : el("span", { class: "dv-dim", text: ` It last connected ${ago(r.last_used_at)}.${r.starter ? " Run rouh-robot.py on it to bring it back." : ""}` })),
    el("div", { class: "dv-phone-actions" },
      el("a", { class: "dv-secondary dv-robot-chat", href: `/chat/${encodeURIComponent(r.chat)}` }, "Open Robot Chat"),
      el("button", { class: "dv-quiet-btn dv-robot-off", type: "button", onclick: () => askRobotOff(r) }, "Disconnect")),
  ];

  async function connectRobot() {
    try {
      const got = await call("POST", "/api/robot/connect", { origin: location.origin });
      const a = el("a", { href: URL.createObjectURL(new Blob([got.file], { type: "text/x-python" })), download: "rouh-robot.py" });
      document.body.append(a);
      a.click();
      setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
      toast("Downloaded rouh-robot.py. Only this newest file works.");
      await load();
      const t = $("#dvRobotTitle"); if (t) { t.tabIndex = -1; t.focus(); }
    } catch (e) { toast(e.message); }
  }

  async function robotOff(r, words) {
    try {
      await call("POST", "/api/robot/off", { name: r.name });
      if (words) toast(words);
      await load();
      const t = $("#dvRobotTitle"); if (t) { t.tabIndex = -1; t.focus(); }
    } catch (e) { toast(e.message); }
  }

  function askRobotOff(r) {
    askSheet("Disconnect the robot?", r.starter
      ? "It stops hearing and speaking at once. Robot Chat stays in your chats. To use it again, connect it again with a new file."
      : "It stops hearing and speaking at once. Robot Chat stays in your chats. It was connected with a key made on Rouh's own computer, and it needs a new key to come back.",
      "Disconnect", () => robotOff(r));
  }

  function drawPairing() {
    const box = $("#dvPairing");
    if (tidy) { box.hidden = false; drawTidy(box); return; }
    const asked = waiting().find((p) => p.id === wantConfirm()) || waiting()[0];
    if (!pairing && !asked) { box.hidden = true; box.replaceChildren(); return; }
    box.hidden = false;
    if (asked) {
      const left = Math.max(0, Math.round((asked.expires_at || 0) - now()));
      box.replaceChildren(
        el("h2", { id: "dvPairTitle", text: `A ${noun(asked)} asked to pair` }),
        el("div", { class: "dv-ask" },
          el("p", { class: "dv-ask-title", text: asked.name }),
          el("dl", { class: "dv-facts" },
            el("dt", { text: noun(asked)[0].toUpperCase() + noun(asked).slice(1) }), el("dd", { text: modelOf(asked) }),
            el("dt", { text: "Asked" }), el("dd", { text: ago(asked.created_at) }),
            el("dt", { text: "Key print" }), el("dd", { class: "dv-mono", text: asked.key_print }),
          ),
          el("p", { class: "dv-clock-words", text: `If this is your ${noun(asked)}, it shows the same key print in ${appOf(asked)}.` }),
          el("div", { class: "dv-pair-actions" },
            el("button", { class: "dv-primary", type: "button", id: "dvConfirmPhone", onclick: () => act(asked, "confirm", `${asked.name} is paired.`) }, `Confirm this ${noun(asked)}`),
            el("button", { class: "dv-secondary", type: "button", id: "dvRefusePhone", onclick: () => act(asked, "refuse", `Refused. That ${noun(asked)} can't reach your Rouh.`) }, "Refuse"),
          ),
          el("p", { class: "dv-clock-words" }, "Refused by itself in ", el("strong", { text: clock(left) }), " if you do nothing."),
        ),
      );
      return;
    }
    const left = Math.max(0, Math.round(pairing.expires_at - now()));
    const gone = left <= 0;
    if (inApp) { drawSelfPair(box, left, gone); return; }
    const qr = el("div", { class: gone ? "dv-qr dv-gone" : "dv-qr", role: "img", "aria-label": gone ? "The code ran out" : "Pairing code for Rouh Mobile" });
    if (!gone) qr.innerHTML = pairing.qr;
    box.replaceChildren(
      el("h2", { id: "dvPairTitle", text: gone ? "This code ran out" : "Pair a device" }),
      el("div", { class: "dv-pair-body" }, qr,
        el("div", { class: "dv-pair-side" },
          gone
            ? el("p", { class: "dv-clock-words", text: "A code works once, for 5 minutes, so nobody can use one left on the screen." })
            : el("ol", { class: "dv-steps" },
                el("li", { text: "On a phone, open Rouh Mobile." }),
                el("li", { text: "Press Scan and point it at this code." }),
                el("li", { text: "Confirm the phone here when it shows up." })),
          // A Mac cannot scan its own screen: Rouh for Mac takes the same code as a link.
          gone ? null : el("div", { class: "dv-mac" },
            el("p", { class: "dv-clock-words" }, el("strong", { text: "On a Mac or in Chrome: " }),
              "press Open in Rouh for Mac, or Copy pairing code and paste it into the Pairing code box of the Chrome extension, Rouh in Your Browser. No extension yet? ",
              el("a", { href: "https://chromewebstore.google.com/detail/mdnnbhklljckkblibednngkgcambhepi", target: "_blank", rel: "noopener" }, "Install it"), ", then come back: the code lasts 5 minutes."),
            el("div", { class: "dv-pair-actions" },
              el("a", { class: "dv-secondary", id: "dvOpenMac", href: pairing.link }, "Open in Rouh for Mac"),
              el("button", { class: "dv-secondary", type: "button", id: "dvCopyLink", onclick: copyLink }, now() - copiedAt < 4 ? (copyFailed ? "Could not copy" : "Copied") : "Copy pairing code"))),
          gone ? null : el("div", { class: "dv-clock" },
            el("p", { class: "dv-clock-words", id: "dvClockWords" }, el("strong", { text: clock(left) }), " left. Waiting for your phone, Mac or browser."),
            el("div", { class: "dv-bar", "aria-hidden": "true" }, el("span", { style: `transform: scaleX(${left / pairing.seconds})` }))),
          el("div", { class: "dv-pair-actions" },
            gone ? el("button", { class: "dv-primary", type: "button", onclick: start }, "Make a new code")
                 : el("button", { class: "dv-secondary", type: "button", onclick: stopPairing }, "Close")),
        )),
    );
  }

  // In the app: no code to scan, the phone pairs itself through the code's link.
  function drawSelfPair(box, left, gone) {
    box.replaceChildren(
      el("h2", { id: "dvPairTitle", text: gone ? "This code ran out" : "Pair this phone" }),
      el("div", { class: "dv-pair-side" },
        el("p", { class: "dv-clock-words", text: gone
          ? "A code works once, for 5 minutes. Make a new one to pair this phone."
          : "This phone pairs itself: Rouh Mobile takes the code, shows a key print, and comes back here for you to confirm it." }),
        gone ? null : el("div", { class: "dv-clock" },
          el("p", { class: "dv-clock-words", id: "dvClockWords" }, el("strong", { text: clock(left) }), " left.")),
        el("div", { class: "dv-pair-actions" },
          gone ? el("button", { class: "dv-primary", type: "button", onclick: start }, "Make a new code")
               : el("a", { class: "dv-primary", id: "dvPairThis", href: pairing.link }, "Pair this phone"),
          gone ? null : el("button", { class: "dv-secondary", type: "button", onclick: stopPairing }, "Close"))),
    );
  }

  // In the app, after Confirm: the person's other phones, to remove the ones they no longer use (a new or lost
  // phone), then back to the app.
  function drawTidy(box) {
    const others = live().filter((p) => isPhone(p) && p.id !== tidy.id);
    box.replaceChildren(
      el("h2", { id: "dvPairTitle", text: `${tidy.name} is paired` }),
      el("p", { class: "dv-clock-words", text: !others.length ? "No other phone is paired now. Press Done to go back to Rouh."
        : others.length === 1 ? "Remove your other phone if you no longer use it. A removed phone signs out of Rouh and gets no more notifications."
        : "Remove the phones you no longer use. A removed phone signs out of Rouh and gets no more notifications." }),
      !others.length ? null : el("ul", { class: "dv-tidy" }, ...others.map((p) => el("li", {},
        el("div", {}, el("p", { class: "dv-ask-title", text: p.name }),
          el("p", { class: "dv-clock-words", text: `${modelOf(p)}. Last seen ${ago(p.last_seen_at)}.` })),
        el("button", { class: "dv-secondary", type: "button", onclick: () => askRemove(p) }, "Remove")))),
      el("div", { class: "dv-pair-actions" },
        el("button", { class: "dv-primary", type: "button", id: "dvTidyDone", onclick: () => { const id = tidy.id; tidy = null; backToApp(id, false); } }, "Done")),
    );
  }

  const wantConfirm = () => asked.confirm;

  const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

  function notifLine(p) {
    if (!p.push) return state("warn", p.push_off_why ? "Off: the phone's push address ran out" : "Off: not allowed on the phone yet");
    // Allowed on the phone, but the service that delivers them is down (the line at the top says so): never a green On.
    const relay = DATA.relay || {};
    if (relay.last_error && (!relay.last_ok_at || relay.last_error_at > relay.last_ok_at))
      return state("warn", "Allowed on the phone, but not reaching it right now (see the top of this page)");
    if (p.last_push_at && p.last_push_ok === false) return state("warn", `On, but the last one did not go (${ago(p.last_push_at)})`);
    return state("good", p.last_push_at ? `On, last one ${ago(p.last_push_at)}` : "On");
  }

  function drawPhones() {
    const list = $("#dvPhoneList");
    const phones = live();
    $("#dvPhonesTitle").textContent = phones.every(isPhone) ? (phones.length === 1 ? "Your phone" : "Your phones")
      : (phones.length === 1 ? `Your ${noun(phones[0])}` : "Your devices");
    $("#dvPhones").hidden = !phones.length;
    $("#dvEmpty").hidden = Boolean(phones.length || waiting().length || pairing);
    patch(list, phones.map(phoneBlock));
    const gone = removed();
    $("#dvRemoved").hidden = !gone.length;
    $("#dvRemovedCount").textContent = `Removed (${gone.length})`;
    patch($("#dvRemovedList"), gone.map((p) => el("li", { text: `${p.name}, removed on ${day(p.revoked_at)}` })));
    if (window.RouhDeviceCommands) window.RouhDeviceCommands.fill(phones);
  }

  function phoneBlock(p) {
    if (!isPhone(p)) return deviceBlock(p);
    // What Rouh may ask this phone, per command, and what it asked lately: drawn by devicecommands.js (task 218,
    // device commands, 5 December 2026), in place of the five on/off permissions.
    const perms = el("div", { class: "dv-cmds-slot", "data-phone": p.id, "data-part": `cmds-${p.id}` });
    const head = renaming === p.id
      ? el("form", { class: "dv-rename", onsubmit: (e) => { e.preventDefault(); rename(p, $(`#dv-name-${p.id}`).value); } },
          el("label", { for: `dv-name-${p.id}`, text: "Name of this phone" }),
          el("input", { id: `dv-name-${p.id}`, value: p.name, maxlength: "60", autocomplete: "off", required: true }),
          el("button", { class: "dv-primary", type: "submit" }, "Save"),
          el("button", { class: "dv-secondary", type: "button", onclick: () => { renaming = null; draw(); } }, "Cancel"))
      : el("div", {}, el("h3", { class: "dv-phone-name", text: p.name }),
          el("p", { class: "dv-phone-model", text: modelOf(p) }));
    return el("article", { class: "dv-phone", "aria-label": p.name, "data-part": p.id, "data-of": p.name },
      el("div", { class: "dv-phone-top" }, el("div", { class: "dv-glyph" }, phoneGlyph()), head),
      el("dl", { class: "dv-lines" },
        el("dt", { text: "Notifications" }), el("dd", {}, notifLine(p)),
        el("dt", { text: "Last seen" }), el("dd", { text: ago(p.last_seen_at) }),
        el("dt", { text: "App" }), el("dd", { text: appLine(p.app_version) }),
        el("dt", { text: "Paired" }), el("dd", { text: p.paired_at ? day(p.paired_at) : "" })),
      renaming === p.id ? null : el("div", { class: "dv-phone-actions" },
        el("button", { class: "dv-secondary dv-test-btn", type: "button", disabled: !p.push, title: p.push ? null : "Turn notifications on in Rouh Mobile first", onclick: () => test(p) }, "Send a test"),
        el("button", { class: "dv-quiet-btn dv-rename-btn", type: "button", onclick: () => { renaming = p.id; draw(); $(`#dv-name-${p.id}`).focus(); } }, "Rename"),
        el("button", { class: "dv-quiet-btn dv-remove-btn", type: "button", onclick: () => askRemove(p) }, "Remove")),
      perms);
  }

  // Which Rouh Mobile the phone runs, as it says on every request ("0.3.0 (27)"): the TestFlight build is the
  // number in brackets (Petar, 15 December 2026: which build is he on?). A phone on an app from before that says
  // only the version it paired with.
  function appLine(v) {
    const m = /^(\S+) \((\d+)\)$/.exec(String(v || ""));
    if (m) return `Rouh Mobile ${m[1]}, build ${m[2]}`;
    return v ? `Rouh Mobile ${v} (an older build, which does not say its number)` : "Not said yet";
  }

  // A Mac (or another device that keeps a line open to Rouh): no push, no phone permissions. Its
  // folders and their switches are chosen on the Mac, in Rouh for Mac.
  function deviceBlock(p) {
    const head = renaming === p.id
      ? el("form", { class: "dv-rename", onsubmit: (e) => { e.preventDefault(); rename(p, $(`#dv-name-${p.id}`).value); } },
          el("label", { for: `dv-name-${p.id}`, text: `Name of this ${noun(p)}` }),
          el("input", { id: `dv-name-${p.id}`, value: p.name, maxlength: "60", autocomplete: "off", required: true }),
          el("button", { class: "dv-primary", type: "submit" }, "Save"),
          el("button", { class: "dv-secondary", type: "button", onclick: () => { renaming = null; draw(); } }, "Cancel"))
      : el("div", {}, el("h3", { class: "dv-phone-name", text: p.name }),
          p.name.toLowerCase().includes(modelOf(p).toLowerCase()) ? null : el("p", { class: "dv-phone-model", text: modelOf(p) }));
    return el("article", { class: "dv-phone", "aria-label": p.name, "data-part": p.id, "data-of": p.name },
      el("div", { class: "dv-phone-top" }, el("div", { class: "dv-glyph" }, p.platform === "macos" ? macGlyph() : p.platform === "chrome" ? browserGlyph() : phoneGlyph()), head),
      el("dl", { class: "dv-lines" },
        el("dt", { text: "Reaches" }), el("dd", { text: p.platform === "macos" ? "The folders you connect in Rouh for Mac, and the apps you allow below"
          : p.platform === "chrome" ? "Any site, only in its own Rouh tab group; " + guardWords(p.protections) : "What you allow in it" }),
        p.platform === "macos" ? el("dt", { text: "Now" }) : null,
        p.platform === "macos" ? el("dd", {}, p.online ? state("good", "Connected: Rouh can reach this Mac")
          : [state("warn", "Not connected: the Mac is asleep or off, or Rouh for Mac is not running"),
             el("p", { class: "dv-perm-note", text: "Wake it or turn it on, then open Rouh for Mac if it is not running. It connects by itself within a few seconds, with no need to pair it again." })]) : null,
        p.platform === "chrome" ? el("dt", { text: "Now" }) : null,
        p.platform === "chrome" ? el("dd", {}, p.online ? state("good", "Online: the browser is open")
          : [state("warn", "Offline: the browser is closed or the extension is off"),
             el("p", { class: "dv-perm-note", text: "To connect it, open Chrome, press Rouh in its toolbar and turn the switch on. This status updates within a few seconds." })]) : null,
        el("dt", { text: "Last seen" }), el("dd", { text: p.online ? "now, connected" : ago(p.last_seen_at) }),
        el("dt", { text: "Paired" }), el("dd", { text: p.paired_at ? day(p.paired_at) : "" })),
      renaming === p.id ? null : el("div", { class: "dv-phone-actions" },
        el("button", { class: "dv-quiet-btn dv-rename-btn", type: "button", onclick: () => { renaming = p.id; draw(); $(`#dv-name-${p.id}`).focus(); } }, "Rename"),
        el("button", { class: "dv-quiet-btn dv-remove-btn", type: "button", onclick: () => askRemove(p) }, "Remove")),
      // Its own commands (a Mac's folders and files), what Rouh asked it lately: devicecommands.js, from its catalog.
      el("div", { class: "dv-cmds-slot", "data-phone": p.id, "data-part": `cmds-${p.id}` }));
  }

  // Rouh in Your Browser's three protections, as switched in Behaviour, Permissions (all on by default).
  function guardWords(g) {
    g = g || {};
    const off = [g.secrets === false ? "may type passwords" : "", g.approve === false ? "presses without your Approve" : "",
      g.money === false ? "may act on banks" : ""].filter(Boolean);
    return off.length ? "protections off: " + off.join(", ") : "all three protections on";
  }

  function browserGlyph() {
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor"); svg.setAttribute("stroke-width", "1.8");
    svg.innerHTML = '<rect x="3" y="4.5" width="18" height="15" rx="2"/><path d="M3 9h18M6.5 6.8h.01M9 6.8h.01"/>';
    return svg;
  }

  function macGlyph() {
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor"); svg.setAttribute("stroke-width", "1.8");
    svg.innerHTML = '<rect x="4" y="5" width="16" height="10.5" rx="1.5"/><path d="M2.5 18.5h19"/>';
    return svg;
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(pairing.link);
      // The press says so where it was made, as well as in the toast (a phone may not see the toast);
      // the box is drawn again every second, so the word is kept here.
      copiedAt = now(); copyFailed = false;
      drawPairing();
      toast("Pairing code copied. Paste it in Rouh for Mac's Pair with Rouh window, or in the Pairing code box of Rouh in Your Browser.");
    } catch (e) {
      copiedAt = now(); copyFailed = true;
      drawPairing();
      toast("Could not copy here. Press Copy pairing code again, or Open in Rouh for Mac on a Mac.");
    }
  }

  function drawTravel() {
    const relay = DATA.relay || {};
    const t = $("#dvTravel");
    const down = relay.last_error && (!relay.last_ok_at || relay.last_error_at > relay.last_ok_at);
    t.hidden = !live().some(isPhone);
    patch(t, [
      "Notifications go through Rouh's push relay, the small service that hands them to Apple and Google. They are sealed on this Rouh for each phone, so the relay can't read them. ",
      down ? state("warn", `Not answering (last tried ${ago(relay.last_error_at)}); Telegram meanwhile.`)
           : relay.last_ok_at ? state("good", `Answered ${ago(relay.last_ok_at)}.`) : ""]);
  }

  // --- what a press does -------------------------------------------------------------------------------
  let toastTimer = null;
  function toast(words, undo) {
    const t = $("#dvToast");
    t.replaceChildren(el("p", { text: words }));
    if (undo) t.append(el("button", { type: "button", onclick: () => { hideToast(); undo(); } }, "Undo"));
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(hideToast, 6000);
  }
  function hideToast() { $("#dvToast").hidden = true; }

  async function load() {
    if (!open) return;
    try {
      [DATA, ROBOT] = await Promise.all([call("GET", "/api/devices/phones"), call("GET", "/api/robot")]);
      $("#dvLoadSaid").hidden = true;
    } catch (e) {
      const s = $("#dvLoadSaid"); s.textContent = e.message; s.hidden = false;
    }
    if (pairing && waiting().length) pairing = null;
    draw();
    keepPolling();
    if (selfPair) { selfPair = false; await start(); if (pairing && pairing.link) openLinkInApp(pairing.link); return; }
    if (inApp && asked.confirm && waiting().some((p) => p.id === asked.confirm)) {
      const b = $("#dvConfirmPhone"); if (b) b.focus();
    }
  }

  // The app takes rouh:// itself; the page's "Pair this phone" stays as the way in if it did not.
  function openLinkInApp(link) {
    if (window.DEVICES_GO) window.DEVICES_GO(link); else location.href = link;
  }

  function keepPolling() {
    const wait = open && Boolean((pairing && pairing.expires_at > now()) || waiting().length);
    if (wait && !poll) poll = setInterval(() => { if (!document.hidden) load(); }, 2000);
    if (!wait && poll) { clearInterval(poll); poll = null; }
    if (wait && !tick) tick = setInterval(() => { if (pairing && pairing.expires_at <= now()) { draw(); keepPolling(); } else drawPairing(); }, 1000);
    if (!wait && tick) { clearInterval(tick); tick = null; drawPairing(); }
    const stays = open && (live().some((p) => "online" in p) || Boolean(robot()));
    if (stays && !watch) watch = setInterval(() => { if (!document.hidden && !poll && !renaming) load(); }, WATCH_MS);
    if (!stays && watch) { clearInterval(watch); watch = null; }
  }

  async function start() {
    try {
      pairing = await call("POST", "/api/devices/phones/add");
      draw();
      keepPolling();
      const t = $("#dvPairTitle"); if (t) { t.tabIndex = -1; t.focus(); }
    } catch (e) { toast(e.message); }
  }
  function stopPairing() { pairing = null; draw(); keepPolling(); $("#dvAddPhone").focus(); }

  async function act(p, what, words, body) {
    try {
      await call("POST", `/api/devices/phones/${encodeURIComponent(p.id)}/${what}`, body);
      if (what === "confirm") pairing = null;
      if (inApp && what === "refuse") { backToApp(p.id, true); return; }
      if (inApp && what === "confirm") {
        await load();
        if (live().some((x) => isPhone(x) && x.id !== p.id)) { tidy = { id: p.id, name: p.name }; draw(); const t = $("#dvPairTitle"); if (t) { t.tabIndex = -1; t.focus(); } return; }
        backToApp(p.id, false);
        return;
      }
      toast(words);
      await load();
    } catch (e) { toast(e.message); }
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
  function askSheet(title, words, go, then) {
    const d = $("#dvRemoveSheet");
    $("#dvRemoveTitle").textContent = title;
    $("#dvRemoveWhat").textContent = words;
    $("#dvRemoveGo").textContent = go;
    $("#dvRemoveGo").onclick = async () => { d.close(); await then(); };
    d.showModal();
    $("#dvRemoveCancel").focus();
  }
  function askRemove(p) {
    askSheet(`Remove ${p.name}?`,
      "It loses access at its next request: Rouh on it signs out and its notifications stop. This can't be undone: to use it again, pair it again.",
      `Remove ${noun(p)}`, () => act(p, "revoke", `${p.name} is removed. To use it again, pair it again.`));
  }

  // The bar above the app (index.html) that offers to pair this phone: "Not now" hides it for this visit.
  // On Devices itself the page's own panel pairs the phone: one "Pair this phone" on screen, not two.
  function barHere(on) {
    const bar = document.getElementById("pairBar");
    if (!bar) return;
    let later = false;
    try { later = sessionStorage.getItem("rouh-pair-bar") === "later"; } catch (e) { /* shown */ }
    bar.hidden = !on || later;
  }

  function wireBar() {
    const bar = document.getElementById("pairBar");
    if (!bar) return;
    let later = false;
    try { later = sessionStorage.getItem("rouh-pair-bar") === "later"; } catch (e) { /* no storage: shown */ }
    if (later || open) { bar.hidden = true; if (later) return; }
    const no = document.getElementById("pairBarLater");
    if (no) no.addEventListener("click", () => {
      bar.hidden = true;
      try { sessionStorage.setItem("rouh-pair-bar", "later"); } catch (e) { /* hidden for now anyway */ }
    });
  }

  function wire() {
    wireBar();
    $("#dvAddPhone").addEventListener("click", start);
    $("#dvRemoveCancel").addEventListener("click", () => $("#dvRemoveSheet").close());
    document.addEventListener("visibilitychange", () => { if (open && !document.hidden && (poll || watch)) load(); });
  }

  // What Anatomy calls: shown when the section opens, hidden when it is left. A code still running is kept,
  // so coming back within its 5 minutes shows it again with the time it has left.
  window.RouhDevices = {
    shown() {
      if (open) return;
      open = true;
      barHere(false);
      load();
    },
    hidden() {
      if (!open) return;
      open = false;
      barHere(true);
      keepPolling();
      hideToast();
      const d = $("#dvRemoveSheet"); if (d && d.open) d.close();
    },
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", wire);
  else wire();
  // The prototype (designs/devices/) is the section alone, always showing.
  if (window.DEVICES_FAKE) window.RouhDevices.shown();
})();
