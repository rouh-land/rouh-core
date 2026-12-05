// The prototype's stand-in for the commands endpoints: made-up activity, the real catalog's shape.
(function () {
  const T = Date.now() / 1000;
  const C = (name, words, kind, o = {}) => ({ name, words, kind, screen: !!o.screen, bg: !!o.bg, modes: o.screen || kind === "write" ? ["off", "ask"] : ["off", "ask", "allow"], default: "ask" });
  const catalog = [
    { id: "device", words: "This phone", commands: [C("device.status", "Battery, network, app version, Focus", "read", { bg: 1 }), C("clipboard.send", "Send your clipboard when you tap", "read", { screen: 1 })] },
    { id: "camera", words: "Camera", commands: [C("camera.snap", "Take one photo, front or back", "read", { screen: 1 }), C("camera.scan", "Scan a document into a PDF", "read", { screen: 1 }), C("camera.clip", "Record a short video, up to 30 s", "read", { screen: 1 })] },
    { id: "photos", words: "Photos", commands: [C("photos.latest", "Your newest photos or screenshots", "read", { bg: 1 }), C("photos.pick", "You choose photos in the picker", "read", { screen: 1 })] },
    { id: "location", words: "Location", commands: [C("location.get", "Where the phone is now, with accuracy", "read", { bg: 1 }), C("location.watch", "Watch your saved places for arrive and leave", "setup", { bg: 1 })] },
    { id: "personal", words: "Contacts, calendar, reminders, motion", commands: [C("contacts.search", "Find contacts by name, number or email", "read", { bg: 1 }), C("calendar.events", "Events in a time range", "read", { bg: 1 }), C("reminders.list", "Your Apple Reminders", "read", { bg: 1 }), C("motion.activity", "Walking, driving or still; steps today", "read", { bg: 1 })] },
    { id: "write", words: "Adds to your phone", commands: [C("calendar.add", "Add an event, after your Face ID approval", "write", { bg: 1 }), C("reminders.add", "Add a reminder, after your Face ID approval", "write", { bg: 1 })] },
  ];
  const names = catalog.flatMap((g) => g.commands);
  const grants = Object.fromEntries(names.map((c) => [c.name, "ask"]));
  Object.assign(grants, { "device.status": "allow", "contacts.search": "allow", "calendar.events": "allow", "location.get": "off" });
  const A = (name, state, words, ago, o = {}) => ({ id: `a${Math.random().toString(36).slice(2, 8)}`, name, words: names.find((c) => c.name === name).words,
    state, state_words: words, at: T - ago, why: "", task: "", task_title: "", task_path: "", summary: "", error: "", ...o });
  // ?quiet: a phone with no activity and no places yet; ?timeout: the phone does not answer.
  const which = location.search.slice(1) || "two";
  const activity = which === "quiet" ? [] : [
    A("device.status", "done", "Done", 120, { why: "Asked from Devices", summary: "Battery 82%, Wi-Fi, app 0.2.0" }),
    A("camera.snap", "done", "Done", 3600 * 2, { why: "Photo of the dinner receipt from Friday", task: "218", task_title: "Rouh Mobile: the native app", task_path: "/tasks/218", summary: "receipt.jpg, 1.4 MB, on task 218" }),
    A("calendar.add", "approval", "Waiting for your approval", 3600 * 3, { why: "Friday dinner with the visitors from the Lisbon office, booked at the place by the river", decision: 41 }),
    A("location.get", "refused", "Refused", 3600 * 5, { error: "Where the phone is now, with accuracy is off for this phone on the Devices page." }),
    A("device.status", "timeout", "No answer in time", 3600 * 26, { why: "Morning brief" }),
    ...Array.from({ length: 24 }, (_, i) => A("contacts.search", "done", "Done", 86400 * 2 + i * 3600, { why: ["Who is Ilina's colleague from the meeting", "The plumber's number for Saturday", "Maria's mother's address for the card"][i % 3], summary: `${1 + (i % 3)} contact${i % 3 ? "s" : ""}` })),
  ];
  let places = which === "quiet" ? [] : [
    { id: "home", name: "Home", lat: 42.6977, lon: 23.3219, radius: 150, state: "here", since: T - 3600 * 3 },
    { id: "office", name: "Office", lat: 42.68, lon: 23.32, radius: 200, state: "left", since: T - 3600 * 4 },
  ];
  const base = window.DEVICES_FAKE;
  const others = {};  // each other phone's own activity
  window.DEVICES_FAKE = async (method, url, body) => {
    if (url === "/api/devices/places") {
      if (body.drop) places = places.filter((p) => p.id !== body.drop);
      else places = [...places.filter((p) => p.name !== body.name), { id: `p${places.length + 1}`, radius: 150, ...body }];
      return { ok: true, places };
    }
    const m = url.match(/phones\/([^/]+)\/(commands|command|ask)$/);
    if (!m) return base(method, url, body);
    if (m[2] === "commands") return { catalog, grants: m[1] === "p1" ? { ...grants } : Object.fromEntries(names.map((c) => [c.name, "ask"])), activity: m[1] === "p1" ? activity : (others[m[1]] || []), places, modes: {} };
    if (m[2] === "command") {
      if (which === "fail") throw new Error("Rouh did not answer. Try again in a moment.");
      grants[body.command] = body.mode; return { ok: true, grants };
    }
    await new Promise((r) => setTimeout(r, which === "timeout" ? 900 : 300));
    if (body.command === "location.watch") return { ok: true, command: { state: "asked" }, said: "Asked." };
    if (m[1] !== "p1") {
      // The other phone's push address ran out: Rouh cannot reach it, and says so.
      const row = A("device.status", "timeout", "Could not reach the phone", 0, { why: "Asked from Devices", unreached: true });
      (others[m[1]] = others[m[1]] || []).unshift(row);
      return { ok: true, command: row, said: "" };
    }
    if (which === "unreached") {
      const row = A("device.status", "timeout", "Could not reach the phone", 0, { why: "Asked from Devices", unreached: true });
      activity.unshift(row);
      return { ok: true, command: row, said: "" };
    }
    if (which === "timeout") {
      const row = A("device.status", "timeout", "No answer in time", 0, { why: "Asked from Devices" });
      activity.unshift(row);
      return { ok: true, command: row, said: "The phone did not answer in 25 seconds (iPhone sometimes holds back a background wake). The person was asked with a normal notification instead. No result yet." };
    }
    const row = A("device.status", "done", "Done", 0, { why: "Asked from Devices", summary: "Battery 81%, Wi-Fi, app 0.2.0, Focus off" });
    activity.unshift(row);
    return { ok: true, command: row, said: row.summary };
  };
})();
