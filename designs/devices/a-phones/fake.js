// The prototype's stand-in for Rouh's server: made-up phones, the same answers /api/devices/phones gives.
(function () {
  const T = Date.now() / 1000;
  const QR = (() => { let s = '<svg viewBox="0 0 29 29" xmlns="http://www.w3.org/2000/svg">'; let seed = 7;
    for (let y = 0; y < 29; y++) for (let x = 0; x < 29; x++) { seed = (seed * 1103515245 + 12345) & 0x7fffffff;
      const finder = (x < 7 && y < 7) || (x > 21 && y < 7) || (x < 7 && y > 21);
      const on = finder ? !((x % 22 > 0 && x % 22 < 6 && y % 22 > 0 && y % 22 < 6) && !(x % 22 > 1 && x % 22 < 5 && y % 22 > 1 && y % 22 < 5)) : (seed >> 7) & 1;
      if (on) s += `<rect x="${x}" y="${y}" width="1" height="1" fill="currentColor"/>`; }
    return s + "</svg>"; })();
  const grants = [["location", "Location"], ["contacts", "Contacts"],
    ["calendar", "Calendar"], ["camera", "Camera and photos"], ["clipboard", "Clipboard"]].map(([id, words]) => ({ id, words }));
  const g = (on) => Object.fromEntries(grants.map((x) => [x.id, on.includes(x.id)]));
  const phone = (o) => ({ platform: "ios", model: "iPhone 16 Pro", app_version: "0.1.0", state: "paired", push: true,
    push_off_why: "", last_push_ok: true, grants: g([]), key_print: "q7Rk2mXa9c", ...o });
  const which = (location.hash || "#two").slice(1);
  const S = {
    empty: { phones: [], relay: {} },
    pairing: { phones: [], relay: {}, pairing: true },
    expired: { phones: [], relay: {}, pairing: "gone" },
    asked: { phones: [phone({ id: "w1", name: "Alex's iPhone", state: "waiting", created_at: T - 12, expires_at: T + 288, last_seen_at: T - 12 })], relay: {} },
    two: { phones: [
      phone({ id: "p1", name: "Alex's iPhone", created_at: T - 86400 * 9, paired_at: T - 86400 * 9, last_seen_at: T - 120, last_push_at: T - 240, grants: g(["camera"]) }),
      phone({ id: "p2", name: "The long name of the work phone Alex keeps in the office drawer", platform: "android", model: "Pixel 9", created_at: T - 86400 * 40, paired_at: T - 86400 * 40, last_seen_at: T - 86400 * 6, push: false, push_off_why: "The phone's push address ran out. Opening Rouh on the phone renews it." }),
      phone({ id: "r1", name: "Old iPhone", state: "revoked", created_at: T - 86400 * 200, paired_at: T - 86400 * 200, revoked_at: T - 86400 * 30 }),
    ], relay: { last_ok_at: T - 240 } },
    relaydown: { phones: [phone({ id: "p1", name: "Alex's iPhone", created_at: T - 86400 * 9, paired_at: T - 86400 * 9, last_seen_at: T - 60, last_push_at: T - 300, last_push_ok: false })],
      relay: { last_ok_at: T - 7200, last_error: "ConnectError", last_error_at: T - 300 } },
  }[which] || {};
  let data = { phones: S.phones || [], grants, relay: S.relay || {} };
  let made = 0;
  const pairing = () => ({ link: "rouh://pair?u=...", qr: QR, seconds: 300, address: "https://alex.rouh.page",
    expires_at: S.pairing === "gone" && !made++ ? T - 5 : Date.now() / 1000 + 300 });
  if (S.pairing) setTimeout(() => document.getElementById("dvAddPhone").click(), 50);
  window.DEVICES_FAKE = async (method, url, body) => {
    if (url === "/api/devices/phones") return JSON.parse(JSON.stringify(data));
    if (url === "/api/devices/phones/add") return pairing();
    const m = url.match(/phones\/([^/]+)\/(\w+)$/); const p = data.phones.find((x) => x.id === m[1]); const what = m[2];
    if (what === "confirm") { p.state = "paired"; p.paired_at = Date.now() / 1000; }
    if (what === "refuse") data.phones = data.phones.filter((x) => x !== p);
    if (what === "revoke") { p.state = "revoked"; p.revoked_at = Date.now() / 1000; }
    if (what === "rename") p.name = body.name.trim();
    if (what === "grant") p.grants[body.grant] = body.on;
    if (what === "test") { p.last_push_at = Date.now() / 1000; p.last_push_ok = true; data.relay.last_ok_at = p.last_push_at; return { sent: true }; }
    return { ok: true };
  };
})();
