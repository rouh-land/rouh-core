// SPDX-License-Identifier: Apache-2.0
// Settings, Robot, at /anatomy/robot (rouh/web/robotchat.py, rouh/devices.py): the one explanation of robots.
// Petar, 26 December 2026: "the robot should be a separate menu somewhere in settings. under money above meta. ...
// a page that explains how this works: the hardware needed, the robot, the projector screen the robot control
// center… all of that should be shown on this page explained and a prominent link to start". Robot in the menu opens
// Robot Chat with a robot connected and this page with none (`openRobot` in app/runs.js).
// First the state and what to press: set one up, finish on the robot, or the robot there is. Then, always, the
// explanation: three parts, and each with a picture and its hardware. The control centre is one robot's own program
// and nobody else can have it yet, so the page says that and has no button for it.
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

  // --- drawings: the hardware, the three parts, the two screens, and a state's shape ---------------------------------------------
  const DRAWN = {
    computer: '<rect x="6" y="14" width="36" height="22" rx="3"/><rect x="18" y="20" width="9" height="9" rx="1"/><path d="M11 18.5h.01M14 18.5h.01M11 31.5h.01M42 19h-5v5h5M42 27h-5v5h5"/>',
    mic: '<rect x="18.5" y="7" width="11" height="20" rx="5.5"/><path d="M12.5 21.5a11.5 11.5 0 0 0 23 0M24 33v7M17.5 40h13"/>',
    speaker: '<path d="M9 19.5h6.5L25 12v24l-9.5-7.5H9z"/><path d="M31 19a7 7 0 0 1 0 10M35.5 14.5a13.5 13.5 0 0 1 0 19"/>',
    keyboard: '<rect x="5" y="14" width="38" height="21" rx="3"/><path d="M11 20h.01M17 20h.01M23 20h.01M29 20h.01M11 25h.01M17 25h.01M23 25h.01M29 25h.01M16 30h15M37 20v5h-3"/>',
    screen: '<rect x="5" y="8" width="38" height="24" rx="2.5"/><path d="M24 32v6M16 39.5h16"/>',
    card: '<path d="M15 7h13l7 7v27H15z"/><path d="M20 12v6M25 12v6M30 15v3"/>',
    tracks: '<rect x="13" y="17" width="22" height="9" rx="2"/><path d="M24 17v-4"/><rect x="18.5" y="6" width="11" height="7" rx="2"/><path d="M23.9 9.5h.01"/><rect x="6" y="28" width="36" height="12" rx="6"/><circle cx="13" cy="34" r="2.6"/><circle cx="24" cy="34" r="2.6"/><circle cx="35" cy="34" r="2.6"/>',
    battery: '<rect x="8" y="13" width="8.5" height="25" rx="2"/><rect x="19.8" y="13" width="8.5" height="25" rx="2"/><rect x="31.5" y="13" width="8.5" height="25" rx="2"/><path d="M10.8 10.5h3M22.5 10.5h3M34.3 10.5h3"/>',
  };
  // The three parts, 240 by 132: the lit lines are Rouh's own side, its voice and its orb.
  const ORB = (x, y, r) => `<g class="rbt-lit"><circle cx="${x}" cy="${y}" r="${r * 0.22}" fill="currentColor"/><path d="M${x} ${y}q${r * 0.3} ${-r * 0.7} ${r * 0.1} ${-r}M${x} ${y}q${r * 0.7} ${-r * 0.1} ${r} ${-r * 0.4}M${x} ${y}q${r * 0.4} ${r * 0.5} ${r * 0.7} ${r * 0.8}M${x} ${y}q${-r * 0.5} ${r * 0.2} ${-r * 0.9} ${r * 0.6}M${x} ${y}q${-r * 0.5} ${-r * 0.4} ${-r * 0.9} ${-r * 0.4}"/></g>`;
  const SCENES = {
    robot: '<path d="M22 112h196"/><rect x="74" y="58" width="64" height="54" rx="10"/><circle cx="92" cy="78" r="3" fill="currentColor"/><circle cx="120" cy="78" r="3" fill="currentColor"/><path d="M94 96h24M94 101.5h24"/><path d="M106 58V46"/><circle cx="106" cy="42" r="4"/><rect x="44" y="70" width="12" height="22" rx="6"/><path d="M39 84a11 11 0 0 0 22 0M50 95v17M43 112h14"/><g class="rbt-lit"><path d="M150 76a13 13 0 0 1 0 20M160 68a25 25 0 0 1 0 36M170 60a37 37 0 0 1 0 52"/></g>',
    screen: '<rect x="62" y="10" width="140" height="80" rx="3"/>' + ORB(132, 44, 26) + '<path d="M80 78h72"/><rect x="24" y="100" width="42" height="20" rx="4"/><circle cx="57" cy="110" r="5"/><path d="M34 120v5M56 120v5"/><path stroke-dasharray="2 5" d="M66 104 78 92M70 110 176 94"/>',
    centre: '<rect x="20" y="22" width="112" height="70" rx="5"/><path d="M10 100h132l-8 8H18z"/><g class="rbt-lit"><path d="M76 46v8M76 62v8M64 58h8M80 58h8"/></g><path d="M30 82h16M30 76h9"/><rect x="164" y="78" width="46" height="14" rx="3"/><path d="M187 78v-9"/><rect x="176" y="55" width="22" height="14" rx="4"/><circle cx="187" cy="62" r="2.6" fill="currentColor"/><rect x="154" y="94" width="66" height="20" rx="10"/><circle cx="165" cy="104" r="4"/><circle cx="187" cy="104" r="4"/><circle cx="209" cy="104" r="4"/>',
  };
  // The two screens, 640 by 360, with made-up words. Nothing in them is anybody's.
  const key = (x, y, k, w = 34) => `<rect x="${x}" y="${y}" width="${w}" height="34" rx="6" class="rbt-dimline"/><text x="${x + w / 2}" y="${y + 24}" text-anchor="middle" class="rbt-t">${k}</text>`;
  const SHOTS = {
    wall: ["The projector screen: the question “How do I keep basil alive?” with Rouh's answer in large words, and the orb in the corner.",
      '<rect x="1" y="1" width="638" height="358" rx="12" class="rbt-black"/><text x="36" y="54" class="rbt-t rbt-quiet">You</text><text x="36" y="92" class="rbt-big rbt-thin">How do I keep basil alive?</text>'
      + '<text x="36" y="160" class="rbt-t rbt-lit">Rouh</text><text x="36" y="204" class="rbt-huge">Give it light, and water</text><text x="36" y="250" class="rbt-huge">only when the soil is dry.</text>' + ORB(560, 290, 40)],
    drive: ["The control centre: the camera's picture of a room, a map of the rooms beside it, and the keys that drive, turn the head and stop.",
      '<rect x="1" y="1" width="638" height="358" rx="12" class="rbt-black"/><rect x="18" y="18" width="392" height="252" rx="8" class="rbt-dimline"/>'
      + '<g class="rbt-dimline"><path d="M18 196h392M60 196v-54h36v54M250 196v-34q0-10 10-10h88q10 0 10 10v34M262 196v-20h84v20M112 270l60-74M330 270l-40-74"/><rect x="150" y="62" width="56" height="70" rx="3"/><path d="M178 62v70M150 97h56"/></g>'
      + '<text x="34" y="50" class="rbt-t">Camera</text><g class="rbt-lit"><path d="M214 128v14M214 154v14M194 148h14M220 148h14"/></g>'
      + '<rect x="426" y="18" width="196" height="252" rx="8" class="rbt-dimline"/><text x="442" y="50" class="rbt-t">Map</text><path d="M452 76h62v44h14V76h72v84h-40M536 160h-12v44M524 224v22h76v-60M452 76v170h72" class="rbt-wall"/><path d="M484 212l9 22-9-6-9 6z" class="rbt-here"/>'
      + key(18, 298, "W") + key(58, 298, "A") + key(98, 298, "S") + key(138, 298, "D") + '<text x="184" y="322" class="rbt-t rbt-quiet">drive</text>'
      + key(262, 298, "J") + key(302, 298, "L") + '<text x="348" y="322" class="rbt-t rbt-quiet">head</text>' + key(426, 298, "Space", 92) + '<text x="532" y="322" class="rbt-t rbt-quiet">stop</text>'],
  };
  function svg(box, inside, cls, words) {
    const holder = el("div");
    holder.innerHTML = `<svg viewBox="${box}" class="${cls}" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${inside}</svg>`;
    const s = holder.firstChild;
    if (words) { s.setAttribute("role", "img"); s.setAttribute("aria-label", words); } else s.setAttribute("aria-hidden", "true");
    return s;
  }
  const drawing = (name) => svg("0 0 48 48", DRAWN[name], "rbt-thing");
  // The voice conversation's own mark, as on its button beside the message box.
  function wave() {
    const s = el("span", { class: "rbt-wave", role: "img", "aria-label": "Voice conversation" });
    s.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12C3.3 12 3.6 10 4.5 10C5.6 10 5.9 14 7 14C8.1 14 8.4 6.5 9.5 6.5C10.7 6.5 10.8 17.5 12 17.5C13.2 17.5 13.3 6.5 14.5 6.5C15.6 6.5 15.9 14 17 14C18.1 14 18.4 10 19.5 10C20.4 10 20.7 12 22 12"/></svg>';
    return s;
  }
  // A state is a shape and its words, as on Devices.
  function state(kind, ...words) {
    const s = el("span", { class: `dv-state dv-${kind}` });
    s.innerHTML = `<svg viewBox="0 0 12 12" aria-hidden="true">${kind === "good" || kind === "today" ? '<circle cx="6" cy="6" r="5" fill="currentColor"/>' : kind === "later" ? '<circle cx="6" cy="6" r="4.2" fill="none" stroke="currentColor" stroke-width="1.6"/>' : '<path d="M6 1 11 11H1Z" fill="currentColor"/>'}</svg>`;
    s.append(...words);
    return s;
  }

  // --- the page ----------------------------------------------------------------------------------------
  let R = null;     // {robots: [{name, chat, starter, waiting, online, last_used_at, file}], voice, here_only, address, chat, projector}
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
    $("rbtBody").replaceChildren(...(!r ? none() : r.waiting ? steps(r) : here(r)).filter(Boolean),
      ...explained(r));
  }

  // What Rouh itself still needs, each with where to mend it. The first one missing has the page's one primary button.
  const voiceOff = (primary) => (R.voice ? null : el("div", { class: "rbt-need" }, state("warn", "Rouh's voice is off"),
    p("", "A robot can't hear or speak without it. The voice comes from ElevenLabs."),
    el("a", { class: `${primary ? "dv-primary" : "dv-secondary"} rbt-voice`, href: "/anatomy/connections/keys" }, "Add an ElevenLabs key")));
  const noAddress = () => (R.here_only ? el("div", { class: "rbt-need" }, state("warn", "Rouh has no web address"),
    p("", "A robot finds Rouh by it. It gets one when you connect it to rouh.land, Rouh's own website."),
    el("a", { class: `${R.voice ? "dv-primary" : "dv-secondary"} rbt-web`, href: "/anatomy/your-rouh" }, "Get a web address")) : null);
  // Pressed on a phone, the program lands on the phone, so there the button is not the loud one.
  const onPhone = () => Boolean(window.matchMedia && matchMedia("(pointer: coarse)").matches);
  const run = (r) => el("pre", { class: "rbt-code" }, `python3 ~/Downloads/${r.file}`);

  // A link to a part of this page: it goes there, and the part's heading is read next.
  const to = (id, cls, ...kids) => el("a", { class: cls, href: `#${id}`, onclick: (ev) => {
    ev.preventDefault();
    const h = $(id);
    h.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    h.focus({ preventScroll: true });
  } }, ...kids);
  const part = (id, title, ...kids) => el("section", { class: "rbt-part", "aria-labelledby": id }, el("h2", { id, tabindex: "-1" }, title), ...kids);
  const kit = (title, ...things) => el("div", { class: "rbt-need-list" }, el("h3", {}, title),
    el("ul", { class: "rbt-kit" }, things.map(([name, what, more]) => el("li", {}, drawing(name), el("div", {}, what, more ? el("span", {}, more) : null)))));

  function none() {
    say("A robot is a small computer in the room that you talk to, and it answers out loud.", "You don't have one connected.");
    return [
      el("div", { class: "rbt-go" }, to("rbtHow", "dv-primary rbt-start", "Set up a robot"),
        // Whoever has none can talk to Rouh now: said before anything there is to buy.
        R.voice ? p("rbt-dim", "To talk to Rouh without one, press ", wave(), " by the message box.")
          : p("rbt-dim", "You don't need one: you can write to Rouh in any chat.")),
    ];
  }

  // What it all is, the same whatever robot there is: three parts, then each with its picture and its hardware.
  function explained(r) {
    const mine = r && !r.waiting, wall = R.projector, today = ["today", "You can build one today"];
    const first = R.here_only ? ["warn", "Rouh needs a web address first"] : null;
    const one = (id, scene, name, what, ...said) => el("li", {}, to(id, "rbt-one", svg("0 0 240 132", SCENES[scene], "rbt-scene"),
      el("strong", {}, name), el("span", { class: "rbt-what" }, what), said.length ? state(...said) : null));
    return [
      el("section", { class: "rbt-part", "aria-labelledby": "rbtAll" }, el("h2", { id: "rbtAll" }, "How it works"),
        el("ul", { class: "rbt-three" },
          one("rbtDoes", "robot", "The robot", "hears you and speaks", ...(r ? [] : !R.voice ? ["warn", "Rouh needs its voice first"] : first || today)),
          one("rbtWall", "screen", "The projector screen", "optional, shows the conversation", ...(wall ? ["good", "You have one"] : first || today)),
          one("rbtDrive", "centre", "The control centre", "drives a robot that moves", "later", "Not available yet")),
        p("", "The robot sends your voice to Rouh and says the answer out loud. The words of both stay in Robot Chat.")),
      part("rbtDoes", "The robot",
        p("", "Press Enter on its keyboard, say something, and press Enter again. Rouh answers through the speaker."),
        p("", "The one you set up here can't listen by itself, move or see.", mine ? null : " Nobody has tried it on a real Raspberry Pi yet: if a step fails, ask Rouh in the chat."),
        kit("What you need for the robot",
          ["computer", "A Raspberry Pi", "a small, cheap computer. Version 4 or 5, with its power supply"],
          ["card", "An SD card", "32 GB, for the Raspberry Pi's own system"],
          ["mic", "A microphone", "with a USB plug"], ["speaker", "A speaker", "with a USB plug"],
          ["keyboard", "A keyboard and a screen", "the screen is only for setting it up"]),
        p("rbt-dim", "Rouh doesn't sell robots: you buy these parts and plug them together, with nothing to solder. If you have a computer that runs Linux, a free system used in place of Windows, try it there before you buy anything.")),
      r ? null : start(),
      part("rbtWall", "The projector screen",
        p("", "What you said and what Rouh answers, large enough to read across the room, with the pictures and cards Rouh makes. When nobody is talking, it shows the orb, the moving picture of Rouh's work. The robot works without it."),
        svg("0 0 640 360", SHOTS.wall[1], "rbt-shot", SHOTS.wall[0]),
        kit("What you need for the projector screen", ["screen", "A projector or a TV", "with an HDMI socket"], ["computer", "A Raspberry Pi", "a second one, besides the robot's. Version 3 or newer"], ["card", "An SD card", "and an HDMI cable"]),
        el("div", { class: "dv-pair-actions" }, el("a", { class: "dv-secondary rbt-wall-go", href: wall ? "/projector/setup" : "/projector/setup#new" }, wall ? "Open your projector's page" : "Set up a projector screen"))),
      part("rbtDrive", "The control centre",
        p("", "A page for a robot that can move. You see what its camera sees, drive it with the keys, turn its head, and watch it draw a map of the rooms."),
        svg("0 0 640 360", SHOTS.drive[1], "rbt-shot", SHOTS.drive[0]),
        p("", "You can't get this one yet: it runs only on the robot Rouh is being built with. So don't buy these parts for Rouh yet."),
        el("div", { class: "rbt-need-list" }, el("h3", {}, "What that robot is made of"), el("ul", { class: "rbt-kit" },
          [["tracks", "A robot on tracks", "the Waveshare UGV Beast, with a camera that turns, a distance sensor, microphones and a speaker"],
            ["computer", "A Raspberry Pi 5"], ["battery", "Three batteries", "rechargeable, of the size called 18650"]]
            .map(([name, what, more]) => el("li", {}, drawing(name), el("div", {}, what, more ? el("span", {}, more) : null)))))),
    ].filter(Boolean);
  }

  function start() {
    return part("rbtHow", "Set up a robot",
      voiceOff(true),
      noAddress(),
      R.here_only
        ? p("", "Or use the computer Rouh runs on as the robot, if it runs Linux and you can sit at it.")
        : el("ol", { class: "dv-steps" },
          el("li", {}, el("p", {}, "Get the parts: ", to("rbtDoes", "rbt-parts", "what you need for the robot"), ".")),
          el("li", {}, el("p", {}, "On any computer, put Raspberry Pi OS, the robot's own system, on the SD card with ",
            el("a", { href: "https://www.raspberrypi.com/software/", target: "_blank", rel: "noopener" }, "Raspberry Pi Imager"), ", a free program.")),
          el("li", {}, el("p", {}, "Put the card in the Raspberry Pi, plug everything in, turn it on, and join your Wi-Fi.")),
          el("li", {}, el("p", {}, "On the robot, open its browser, go to ", address(), " and sign in. Press Robot in the menu, then Set up a robot, and then Connect a robot."))),
      !R.here_only && onPhone() ? p("rbt-dim", "Not on this phone: press it in the browser on the robot, because it downloads the robot's program.") : null,
      el("div", { class: "dv-pair-actions" },
        el("button", { class: `${R.here_only || !R.voice || onPhone() ? "dv-secondary" : "dv-primary"} rbt-connect`, type: "button", onclick: connect },
          R.here_only ? "Use Rouh's own computer" : "Connect a robot")),
      R.chat ? p("", "What was said to a robot before is still in ", chatLink(R.chat), ".") : null);
  }

  function steps(r) {
    say("Your robot hasn't connected yet.", "This page changes by itself once it does.");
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
    if (r.online) say(state("good", "Your robot is connected."), "");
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
    $("rbtOffWhat").textContent = "It stops hearing and speaking. Robot Chat stays in your chats. " + (r.starter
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
