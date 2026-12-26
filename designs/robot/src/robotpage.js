// SPDX-License-Identifier: Apache-2.0
// Settings, Connections, Robot, at /anatomy/connections/robot (rouh/web/robotchat.py, rouh/devices.py).
// Petar, 26 December 2026: "keep the robot link, but if people don't have one - they will be forwarded to the
// robot setup page where there will be explanation". Robot in the menu opens Robot Chat with a robot connected
// and this page with none (`openRobot` in app/runs.js), so whoever arrives may never have heard of one: what it
// is comes first, then what it needs and does today, then how to connect it. Until then this was a card at the
// bottom of Devices. Then the steps on the robot, until its program runs; then the robot.
// `settingsPages` (app/runs.js) says when it shows; it is read again every five seconds while it does and a robot
// is there or awaited, so it follows the robot's line. window.ROBOT_FAKE (designs/robot/) stands in for the server.
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const el = (tag, attrs, ...kids) => {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") node.className = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? "" : v);
    }
    node.append(...kids.flat().filter((kid) => kid !== null && kid !== undefined && kid !== false));
    return node;
  };

  async function call(method, url, body) {
    if (window.ROBOT_FAKE) return window.ROBOT_FAKE(method, url, body);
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

  function ago(t) {
    const s = Math.max(0, (window.ROBOT_NOW || Date.now()) / 1000 - t);
    if (s < 60) return "just now";
    if (s < 3600) { const m = Math.round(s / 60); return `${m} minute${m === 1 ? "" : "s"} ago`; }
    if (s < 86400) { const h = Math.round(s / 3600); return `${h} hour${h === 1 ? "" : "s"} ago`; }
    const d = new Date(t * 1000), thisYear = d.getFullYear() === new Date(window.ROBOT_NOW || Date.now()).getFullYear();
    return "on " + d.toLocaleDateString(undefined, { day: "numeric", month: "long", year: thisYear ? undefined : "numeric" }).replace(/ /g, "\u00a0");
  }

  // --- drawings: the four parts, and the warning's shape ---------------------------------------------
  const DRAWN = {
    computer: '<rect x="6" y="14" width="36" height="22" rx="3"/><rect x="18" y="20" width="9" height="9" rx="1"/><path d="M11 18.5h.01M14 18.5h.01M11 31.5h.01M42 19h-5v5h5M42 27h-5v5h5"/>',
    mic: '<rect x="18.5" y="7" width="11" height="20" rx="5.5"/><path d="M12.5 21.5a11.5 11.5 0 0 0 23 0M24 33v7M17.5 40h13"/>',
    speaker: '<path d="M9 19.5h6.5L25 12v24l-9.5-7.5H9z"/><path d="M31 19a7 7 0 0 1 0 10M35.5 14.5a13.5 13.5 0 0 1 0 19"/>',
    keyboard: '<rect x="5" y="14" width="38" height="21" rx="3"/><path d="M11 20h.01M17 20h.01M23 20h.01M29 20h.01M11 25h.01M17 25h.01M23 25h.01M29 25h.01M16 30h15M37 20v5h-3"/>',
  };
  function drawing(name) {
    const box = el("div");
    box.innerHTML = `<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${DRAWN[name]}</svg>`;
    return box.firstChild;
  }
  // The voice conversation's own mark, as on its button beside the message box.
  function wave() {
    const s = el("span", { class: "rbt-wave", role: "img", "aria-label": "Voice conversation" });
    s.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12C3.3 12 3.6 10 4.5 10C5.6 10 5.9 14 7 14C8.1 14 8.4 6.5 9.5 6.5C10.7 6.5 10.8 17.5 12 17.5C13.2 17.5 13.3 6.5 14.5 6.5C15.6 6.5 15.9 14 17 14C18.1 14 18.4 10 19.5 10C20.4 10 20.7 12 22 12"/></svg>';
    return s;
  }
  // A state is a shape and its words, as on Devices.
  function state(kind, ...words) {
    const s = el("span", { class: `dv-state dv-${kind}` });
    s.innerHTML = `<svg viewBox="0 0 12 12" aria-hidden="true">${kind === "good" ? '<circle cx="6" cy="6" r="5" fill="currentColor"/>' : '<path d="M6 1 11 11H1Z" fill="currentColor"/>'}</svg>`;
    s.append(...words);
    return s;
  }

  // --- the page ----------------------------------------------------------------------------------------
  let R = null;     // {robots: [{name, chat, starter, waiting, online, last_used_at, file}], voice, here_only, address, chat}
  let open = false, watch = null, drawn = "";
  const robot = () => (R && (R.robots.find((r) => !r.waiting) || R.robots[0])) || null;
  const p = (cls, ...kids) => el("p", { class: "rbt-words" + (cls ? " " + cls : "") }, ...kids);
  const chatLink = (id) => el("a", { href: `/chat/${encodeURIComponent(id)}` }, "Robot Chat");
  // Where the robot's own browser finds this Rouh.
  const address = () => el("span", { class: "rbt-address" }, (R.address || location.origin).replace(/^https:\/\//, ""));

  function say(loud, quiet) {
    $("rbtVerdict").replaceChildren(loud, " ", el("span", { class: "dv-quiet" }, quiet));
  }

  function draw() {
    // Drawn again only when something changed, so a look every five seconds never moves what is being read.
    const now = JSON.stringify([R, robot() && !robot().online && ago(robot().last_used_at || 0)]);
    if (now === drawn) return;
    drawn = now;
    const r = robot();
    $("rbtBody").replaceChildren(...(!r ? none() : r.waiting ? steps(r) : here(r)).filter(Boolean));
  }

  // What Rouh itself still needs, each with where to mend it. The first one missing has the page's one primary button.
  const voiceOff = (primary) => (R.voice ? null : el("div", { class: "rbt-need" }, state("warn", "Rouh's voice is off"),
    p("", "A robot can't hear or speak without it. The voice comes from ElevenLabs."),
    el("a", { class: `${primary ? "dv-primary" : "dv-secondary"} rbt-voice`, href: "/anatomy/connections/keys" }, "Add an ElevenLabs key")));
  const noAddress = () => (R.here_only ? el("div", { class: "rbt-need" }, state("warn", "First, give Rouh a web address"),
    p("", "A robot finds Rouh by it, and this Rouh has none yet. It gets one when you connect it to rouh.land, Rouh's own website."),
    el("a", { class: `${R.voice ? "dv-primary" : "dv-secondary"} rbt-web`, href: "/anatomy/your-rouh" }, "Get a web address")) : null);
  // Pressed on a phone, the program lands on the phone, so there the button is not the loud one.
  const onPhone = () => Boolean(window.matchMedia && matchMedia("(pointer: coarse)").matches);
  const run = (r) => el("pre", { class: "rbt-code" }, `python3 ~/Downloads/${r.file}`);

  function none() {
    say("A robot is a small computer in the room that you talk to.", "You speak, and Rouh answers out loud. You don't have one connected.");
    const part = (name, what, more) => el("li", {}, drawing(name), el("div", {}, what, more ? el("span", {}, more) : null));
    return [
      // Whoever has none can talk to Rouh now: said before anything there is to buy.
      el("div", { class: "rbt-part" },
        R.voice ? p("", "You don't need one to talk to Rouh: on this device, press ", wave(), " by the message box. A robot does the same from its own place in a room.") : null,
        p("", "Rouh doesn't sell robots: you buy the parts and put one together yourself.")),
      el("section", { class: "rbt-part", "aria-labelledby": "rbtDoes" },
        el("h2", { id: "rbtDoes" }, "What it does today"),
        p("", "Press Enter on its keyboard, say something, and press Enter again. Rouh answers through the speaker, and you can read it all in Robot Chat."),
        p("", "It can't listen by itself, move, turn a head or see."),
        p("", "Nobody has tried it on a real Raspberry Pi yet, the small computer it is made for. If a step fails, ask Rouh in the chat.")),
      el("section", { class: "rbt-part", "aria-labelledby": "rbtKit" },
        el("h2", { id: "rbtKit" }, "What you need"),
        el("ul", { class: "rbt-kit" },
          part("computer", "A Raspberry Pi", "a small, cheap computer, or any other that runs Linux"),
          part("mic", "A microphone"),
          part("speaker", "A speaker"),
          part("keyboard", "A keyboard and a screen", "you press Enter to talk; the screen is only for setting it up")),
        R.voice && !R.here_only ? p("rbt-dim", "Rouh's own side is ready: its voice is on, and it has a web address.") : null),
      el("section", { class: "rbt-part", "aria-labelledby": "rbtHow" },
        el("h2", { id: "rbtHow" }, "Connect one"),
        voiceOff(true),
        noAddress(),
        R.here_only
          ? p("", "Or use the computer Rouh runs on as the robot, if it runs Linux and you can sit at it. This downloads the program and shows the steps.")
          : p("", "Do this on the robot itself, so its program lands there. In its browser, open ", address(), ", sign in, press Robot in the menu, and then Connect a robot."),
        el("div", { class: "dv-pair-actions" },
          el("button", { class: `${R.here_only || !R.voice || onPhone() ? "dv-secondary" : "dv-primary"} rbt-connect`, type: "button", onclick: connect },
            R.here_only ? "Use Rouh's own computer" : "Connect a robot"))),
      R.chat ? p("", "What was said to a robot before is still in ", chatLink(R.chat), ".") : null,
    ];
  }

  function steps(r) {
    say("Your robot hasn't connected yet.", "Do these three steps on it. This page changes by itself once it connects.");
    return [
      voiceOff(true),
      el("ol", { class: "dv-steps" },
        el("li", {}, el("p", {}, "Get the program, ", el("code", {}, r.file), R.here_only ? ", onto the computer Rouh runs on." : ", onto the robot."),
          R.here_only
            ? el("p", { class: "rbt-dim" }, "If you pressed the button there, it is in its Downloads folder.")
            : el("p", { class: "rbt-dim" }, "If you pressed the button on the robot, it is in its Downloads folder. If you pressed it anywhere else, open ", address(), " in the robot's browser, sign in, press Robot in the menu, and press Download a new file there."),
          el("p", { class: "rbt-dim" }, "Keep the file to yourself: whoever has it can talk to Rouh as you.")),
        el("li", {}, el("p", {}, "On the robot, open Terminal, the window for typing commands. Install what it needs to hear and speak:"),
          el("pre", { class: "rbt-code" }, "sudo apt install -y python3-websocket alsa-utils"),
          el("p", {}, "Then start the program:"),
          run(r)),
        el("li", {}, el("p", {}, "When it says Connected to Rouh, press Enter, say something, and press Enter again."))),
      el("div", { class: "dv-pair-actions" },
        el("button", { class: "dv-secondary rbt-connect", type: "button", onclick: connect }, "Download a new file"),
        el("button", { class: "dv-quiet-btn rbt-off", type: "button", onclick: () => off(r, "The downloaded file no longer works.") }, "Cancel this robot")),
    ];
  }

  function here(r) {
    if (r.online) say(state("good", "Your robot is connected."), r.starter ? "Press Enter on it, say something, and press Enter again." : "");
    else say(state("warn", "Your robot is not connected right now."), `It last connected ${ago(r.last_used_at)}.`);
    return [
      voiceOff(false),
      !r.online && r.starter ? el("div", {}, p("", "To bring it back, open Terminal on the robot and run:"), run(r),
        p("rbt-dim", "If that file is gone, press Disconnect, and connect the robot again with a new one.")) : null,
      el("div", { class: "dv-pair-actions" },
        el("a", { class: "dv-primary rbt-chat", href: `/chat/${encodeURIComponent(r.chat)}` }, "Open Robot Chat"),
        el("button", { class: "dv-quiet-btn rbt-off", type: "button", onclick: () => askOff(r) }, "Disconnect")),
    ];
  }

  // --- what a press does -------------------------------------------------------------------------------
  let toastTimer = 0;
  function toast(words) {
    const t = $("rbtToast");
    t.replaceChildren(el("p", {}, words));
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.hidden = true; }, 6000);
  }

  // What was pressed is gone once the page is drawn again: the first line, which says what is so now, is read next.
  async function again() {
    await load();
    const v = $("rbtVerdict");
    v.focus({ preventScroll: true });
    v.scrollIntoView({ block: "nearest" });
  }

  async function connect() {
    try {
      const got = await call("POST", "/api/robot/connect", { origin: location.origin });
      const a = el("a", { href: URL.createObjectURL(new Blob([got.file], { type: "text/x-python" })), download: got.name });
      document.body.append(a);
      a.click();
      setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
      toast(`Downloaded ${got.name}. Only this newest file works.`);
      await again();
    } catch (e) { toast(e.message); }
  }

  async function off(r, words) {
    try {
      await call("POST", "/api/robot/off", { name: r.name });
      toast(words);
      await again();
    } catch (e) { toast(e.message); }
  }

  function askOff(r) {
    $("rbtOffWhat").textContent = "It stops hearing and speaking at once. Robot Chat stays in your chats. " + (r.starter
      ? "To use it again, connect it again with a new file."
      : "It was connected with a key made on Rouh's own computer, and it needs a new key to come back.");
    const sheet = $("rbtOffSheet");
    $("rbtOffCancel").onclick = () => sheet.close();
    $("rbtOffGo").onclick = () => { sheet.close(); off(r, "Disconnected."); };
    sheet.showModal();
  }

  async function load() {
    if (!open) return;
    try {
      R = await call("GET", "/api/robot");
      if (!open) return;
      $("rbtLoadSaid").hidden = true;
      draw();
    } catch (e) {
      const s = $("rbtLoadSaid");
      s.textContent = e.message;
      s.hidden = false;
      if (!R) $("rbtVerdict").textContent = "Your robot could not be looked up.";
    }
    clearInterval(watch);
    watch = open && (!R || robot()) ? setInterval(() => { if (!document.hidden) load(); }, 5000) : null;
  }

  window.RouhRobot = {
    shown() { open = true; load(); },
    hidden() { open = false; clearInterval(watch); watch = null; },
  };
  if (window.ROBOT_FAKE) window.RouhRobot.shown();
})();
