// SPDX-License-Identifier: Apache-2.0
/* Rouh's page, the open orb's own music (used by app/orb_sound.js, while the
 * switch `orb_own_score` is on).
 *
 * An original piece, written for Rouh note by note in this file: sixteen
 * slow bars in D major, a little over a minute before they come round again.
 * It is nobody else's tune and nobody else's recording, so it can be on by
 * default everywhere. (The other one, app/orb_cornfield.js, is an arrangement
 * of a piece whose rights are not Rouh's; it keeps its own switch.)
 *
 * THE INSTRUMENTS are real recordings: a soft upright piano, a harp, violin,
 * viola and cello sections, a contrabass and a French horn, from the VSCO 2
 * Community Edition library, given to the public domain (CC0 1.0).
 * rouh/static/orb_score/LICENSE.md has the credits and
 * tools/orb_score/build_samples.py makes them again. About 1.2 MB, fetched
 * once a page, and only when the orb is opened with its sound on. Until they
 * are here nothing plays; if they never come, app/orb_sound.js plays the
 * chords and notes it makes itself.
 *
 * WHAT IT FOLLOWS is the same live tree the orb draws.
 *
 *   level 0, always   violas and low cellos holding the chords, a piano note
 *                     here and there
 *   level 1           some calls open: the cellos sing, over a slow harp
 *   level 2           a lot of work: violins above, horn and basses under
 *
 * More work is more instruments, never a faster bar: SC_BPM never moves.
 *
 * EVERY NEW TENTACLE PLAYS THE NEXT NOTE OF ONE TUNE, SC_TUNE: a job or a
 * helper on the piano, a call on the harp. Its notes wait for the next eighth
 * of the bar and are bent to the chord sounding there, so whatever the work
 * does, what is heard is a phrase over the harmony. */
import { clamp } from 'app/helpers.js';
import { SCENE, SELF } from 'app/orb.js';

/* ---------- the numbers to change ------------------------------------ */

//: Quarter notes a minute; a bar of four is about four and a half seconds.
var SC_BPM = 54, SC_EIGHTH = 30 / SC_BPM;
//: Open calls, or jobs and helpers at once, that bring a level in; and the
//: count under which it goes out again, once it has been held SC_HOLD_S.
var SC_ON = [{ calls: 0, lines: 0 }, { calls: 2, lines: 2 }, { calls: 7, lines: 4 }];
var SC_OFF = [{ calls: 0, lines: 0 }, { calls: 1, lines: 1.5 }, { calls: 5, lines: 3 }];
var SC_HOLD_S = 9;
//: Seconds for the counts to follow a rise and a fall, and a layer its level.
var SC_RISE_S = 0.8, SC_FALL_S = 4, SC_FADE_S = 1.6;
//: The hall: its length in seconds, and how much of it is heard.
var SC_HALL_S = 4.2, SC_HALL_WET = 0.42;
//: The whole piece's level, so it sits where the music before it sat.
var SC_GAIN = 2.1;
//: How far ahead the score is put on the audio clock, in seconds.
var SC_AHEAD = 0.6;
//: Arrivals waiting for an eighth: how many, and for how long.
var SC_QUEUE = 5, SC_STALE_S = 3;

/* ---------- the score -------------------------------------------------- */

//: Each bar: the cellos' low note, the violas' three, the basses, the horn.
var SC_BARS = [
  { low: 50, mid: [57, 64, 66], bass: 38, horn: 57 }, // D add9
  { low: 47, mid: [57, 62, 66], bass: 35, horn: 54 }, // Bm7
  { low: 43, mid: [59, 62, 66], bass: 31, horn: 55 }, // G maj7
  { low: 42, mid: [57, 62, 66], bass: 30, horn: 57 }, // D/F#
  { low: 43, mid: [59, 62, 67], bass: 31, horn: 55 }, // G
  { low: 40, mid: [59, 62, 67], bass: 28, horn: 55 }, // Em7
  { low: 45, mid: [57, 62, 64], bass: 33, horn: 57 }, // A sus4
  { low: 45, mid: [57, 61, 64], bass: 33, horn: 57 }, // A
  { low: 47, mid: [59, 62, 66], bass: 35, horn: 54 }, // Bm
  { low: 42, mid: [57, 61, 64], bass: 30, horn: 52 }, // F#m7
  { low: 43, mid: [59, 62, 67], bass: 31, horn: 50 }, // G
  { low: 42, mid: [57, 62, 66], bass: 30, horn: 57 }, // D/F#
  { low: 40, mid: [59, 62, 67], bass: 28, horn: 55 }, // Em7
  { low: 43, mid: [59, 62, 64], bass: 31, horn: 59 }, // G6
  { low: 45, mid: [57, 62, 64], bass: 33, horn: 57 }, // A sus4
  { low: 45, mid: [55, 61, 64], bass: 33, horn: 52 }  // A7, back to D
];
//: Lines as [MIDI, first eighth across the 128, eighths held].
var SC_CELLOS = [
  [66, 0, 6], [64, 6, 2], [62, 8, 8], [59, 16, 4], [62, 20, 2], [64, 22, 2], [66, 24, 6],
  [67, 32, 6], [66, 38, 2], [64, 40, 4], [59, 44, 4], [62, 48, 6], [64, 54, 2], [61, 56, 6],
  [62, 64, 4], [66, 68, 4], [69, 72, 6], [66, 78, 2], [67, 80, 4], [71, 84, 4], [69, 88, 6],
  [67, 96, 6], [66, 102, 2], [64, 104, 4], [62, 108, 4], [62, 112, 4], [64, 116, 4], [61, 120, 6]
];
var SC_VIOLINS = [
  [69, 0, 8], [71, 8, 4], [74, 12, 4], [74, 16, 4], [71, 20, 4], [69, 24, 8],
  [71, 32, 4], [74, 36, 4], [71, 40, 8], [69, 48, 4], [71, 52, 4], [76, 56, 8],
  [78, 64, 8], [76, 72, 4], [73, 76, 4], [74, 80, 8], [78, 88, 4], [74, 92, 4],
  [71, 96, 4], [76, 100, 4], [74, 104, 8], [74, 112, 4], [71, 116, 4], [73, 120, 8]
];
var SC_PIANO = [
  [69, 2, 6], [74, 12, 4], [71, 18, 6], [69, 28, 4], [74, 34, 6], [71, 44, 4], [69, 50, 6], [64, 60, 4],
  [66, 66, 6], [73, 76, 4], [71, 82, 6], [74, 92, 4], [71, 98, 6], [64, 108, 4], [69, 114, 6], [67, 124, 4]
];
//: The harp's bar, as steps of its chord: 0 the low note up an octave, 1 to 3 the violas'.
var SC_HARP = [0, -1, 1, 2, 3, -1, 2, -1];
//: What the tentacles play, a note each, round and round: two rising
//: phrases, each answered, the second reaching higher.
var SC_TUNE = [74, 76, 78, 81, 78, 76, 74, 71, 74, 78, 81, 83, 81, 78, 76, 74, 78, 81, 86, 83, 81, 78, 81, 76];

/* ---------- the instruments ------------------------------------------- */

//: Attack and release in seconds, a trim on the level, and the seat: left -1, right 1.
var SC_VOICES = {
  piano: { attack: 0.004, release: 1.6, trim: 1, seat: -0.12 },
  harp: { attack: 0.004, release: 2.2, trim: 1, seat: 0.38 },
  violins: { attack: 0.55, release: 1.5, trim: 0.8, seat: -0.45 },
  violas: { attack: 0.9, release: 1.9, trim: 0.9, seat: 0.15 },
  cellos: { attack: 0.38, release: 1.3, trim: 1, seat: 0.3 },
  basses: { attack: 0.6, release: 1.6, trim: 1, seat: 0.45 },
  horn: { attack: 0.5, release: 1.6, trim: 0.8, seat: -0.25 }
};

/* ---------- state ------------------------------------------------------ */

var SC = {
  ctx: null, layers: [], bells: null, seats: {}, hall: null,
  bank: null, loading: null, failed: false,
  step: 0, stepAt: 0, level: 0, levelAt: 0, fadeUntil: [0, 0, 0], lastT: 0,
  calls: 0, lines: 0, raw: { calls: 0, lines: 0 },
  queue: [], tuneAt: 0, last: 0, slot: 0,
  voices: [], played: 0, notes: []
};

// The hall's answer: noise that darkens as it dies, after a short gap.
function hallImpulse(ctx) {
  var rate = ctx.sampleRate, n = Math.floor(rate * SC_HALL_S), gap = Math.floor(rate * 0.024);
  var buf = ctx.createBuffer(2, n, rate), c, i, d, lp, k;
  for (c = 0; c < 2; c++) {
    d = buf.getChannelData(c);
    lp = 0;
    for (i = gap; i < n; i++) {
      k = (i - gap) / (n - gap);
      lp += (Math.random() * 2 - 1 - lp) * (0.42 - 0.36 * k);
      d[i] = lp * Math.exp(-k * 6.4) * Math.min(1, (i - gap) / gap);
    }
  }
  return buf;
}

// The score goes to the music's level and the tentacles' notes to the notes',
// so the cog's two sliders, and the step back under Rouh's voice, work as ever.
function scGraph(ctx, music, notes) {
  if (SC.ctx === ctx) return;
  SC.hall = hallImpulse(ctx);
  var hall = scRoom(ctx, music);
  SC.layers = [0, 1, 2].map(function () {
    var g = ctx.createGain();
    g.gain.value = 0;
    g.connect(music);
    g.connect(hall);
    return g;
  });
  SC.bells = ctx.createGain();
  SC.bells.connect(notes);
  SC.bells.connect(scRoom(ctx, notes));
  SC.seats = {};
  SC.ctx = ctx;
}

function scRoom(ctx, dest) {
  var hall = ctx.createConvolver(), wet = ctx.createGain();
  hall.buffer = SC.hall;
  wet.gain.value = SC_HALL_WET;
  hall.connect(wet);
  wet.connect(dest);
  return hall;
}

// An instrument's own chair in a layer, made once.
function scSeat(name, layer) {
  var key = name + layer, out = SC.layers[layer];
  if (!SC.ctx.createStereoPanner) return out;
  if (!SC.seats[key]) {
    var p = SC.ctx.createStereoPanner();
    p.pan.value = SC_VOICES[name].seat;
    p.connect(out);
    SC.seats[key] = p;
  }
  return SC.seats[key];
}

/* ---------- the samples ----------------------------------------------- */

function scLoad(ctx, urls) {
  if (SC.loading || SC.failed) return;
  if (!urls || !urls.json || !urls.bin) { SC.failed = true; return; }
  var get = function (url) { return fetch(url).then(function (r) { if (!r.ok) throw new Error(url); return r; }); };
  SC.loading = Promise.all([
    get(urls.json).then(function (r) { return r.json(); }),
    get(urls.bin).then(function (r) { return r.arrayBuffer(); })
  ]).then(function (got) {
    var bank = {}, jobs = [];
    Object.keys(got[0].instruments).forEach(function (name) {
      bank[name] = [];
      got[0].instruments[name].zones.forEach(function (z) {
        jobs.push(new Promise(function (ok, no) {
          var p = ctx.decodeAudioData(got[1].slice(z.at, z.at + z.size), ok, no);
          if (p && p.then) p.then(ok, no);
        }).then(function (buffer) { bank[name].push({ midi: z.midi, buffer: buffer, loop: z.loop }); }));
      });
    });
    return Promise.all(jobs).then(function () { SC.bank = bank; });
  }).catch(function () { SC.failed = true; });
}

/* ---------- one note -------------------------------------------------- */

function scPlay(name, midi, t, dur, vel, out) {
  var zones = SC.bank[name], v = SC_VOICES[name], ctx = SC.ctx, z = zones[0], i;
  for (i = 1; i < zones.length; i++) if (Math.abs(zones[i].midi - midi) < Math.abs(z.midi - midi)) z = zones[i];
  var level = vel * v.trim * SC_GAIN, end = Math.max(t + v.attack, t + dur), stop = end + v.release * 1.8;
  var g = ctx.createGain(), src = ctx.createBufferSource();
  g.gain.setValueAtTime(0, t);
  g.gain.linearRampToValueAtTime(level, t + v.attack);
  g.gain.setValueAtTime(level, end);
  g.gain.setTargetAtTime(0, end, v.release / 3);
  src.buffer = z.buffer;
  src.playbackRate.value = Math.pow(2, (midi - z.midi) / 12);
  if (z.loop) { src.loop = true; src.loopStart = z.loop[0]; src.loopEnd = z.loop[1]; }
  else stop = Math.min(stop, t + z.buffer.duration / src.playbackRate.value);
  src.connect(g);
  g.connect(out);
  src.start(t);
  src.stop(stop);
  SC.voices.push([src, stop]);
  SC.played++;
}

/* ---------- following the work ---------------------------------------- */

function scCount() {
  var calls = 0, lines = SELF && SELF.opened && !SELF.fade ? 1 : 0;
  for (var id in SCENE) {
    var n = SCENE[id];
    if (!n || n.fade || n.closed || (n.state && n.state !== 'running')) continue;
    if (n.kind === 'tool') calls++;
    else if (n.kind === 'worker' || n.kind === 'subagent') lines++;
  }
  SC.raw = { calls: calls, lines: lines };
}

function scFollow(cur, want, dt) {
  return cur + (want - cur) * (1 - Math.exp(-dt / (want > cur ? SC_RISE_S : SC_FALL_S)));
}

function scReaches(at) { return SC.calls >= at.calls - 0.5 || SC.lines >= at.lines - 0.5; }

function scLevel(t) {
  for (var up = 2; up > SC.level; up--) if (scReaches(SC_ON[up])) return up;
  if (SC.level && t - SC.levelAt >= SC_HOLD_S && SC.calls < SC_OFF[SC.level].calls && SC.lines < SC_OFF[SC.level].lines) return SC.level - 1;
  return SC.level;
}

function scLayers(t) {
  for (var i = 1; i < 3; i++) {
    var g = SC.layers[i].gain, want = SC.level >= i ? 1 : 0, was = g.value;
    g.cancelScheduledValues(t);
    g.setValueAtTime(was, t);
    g.setTargetAtTime(want, t, SC_FADE_S);
    // A layer going out is played until it can no longer be heard.
    SC.fadeUntil[i] = !want && was > 0.001 ? t + SC_FADE_S * 5 : 0;
  }
}

/* ---------- the score, an eighth at a time ---------------------------- */

// Players are never quite together: a few hundredths, never early.
function loose(t, by) { return t + Math.random() * by; }

function scLine(notes, at, t, name, vel, layer) {
  for (var i = 0; i < notes.length; i++) {
    if (notes[i][1] === at) scPlay(name, notes[i][0], loose(t, 0.02), SC_EIGHTH * notes[i][2], vel * (0.94 + Math.random() * 0.12), scSeat(name, layer));
  }
}

function scStep(step, t) {
  var at = step % 128, bar = SC_BARS[at >> 3], k = at % 8, i, whole = SC_EIGHTH * 8;
  var on = function (n) { return SC.level >= n || t < SC.fadeUntil[n]; };
  if (k === 0) {
    for (i = 0; i < 3; i++) scPlay('violas', bar.mid[i], loose(t, 0.05), whole, 0.15, scSeat('violas', 0));
    scPlay('cellos', bar.low, loose(t, 0.04), whole, 0.17, scSeat('cellos', 0));
  }
  scLine(SC_PIANO, at, t, 'piano', 0.22, 0);
  if (on(1)) {
    scLine(SC_CELLOS, at, t, 'cellos', 0.34, 1);
    var h = SC_HARP[k];
    if (h >= 0) scPlay('harp', h ? bar.mid[h - 1] : bar.low + 12, loose(t, 0.015), SC_EIGHTH * 3, k ? 0.15 : 0.2, scSeat('harp', 1));
  }
  if (on(2)) {
    scLine(SC_VIOLINS, at, t, 'violins', 0.32, 2);
    if (k === 0) {
      scPlay('horn', bar.horn, loose(t, 0.04), whole, 0.29, scSeat('horn', 2));
      scPlay('basses', bar.bass, loose(t, 0.03), whole, 0.36, scSeat('basses', 2));
    }
  }
}

/* ---------- a tentacle's own note ------------------------------------- */

// The next note of the tune, bent to the nearest note of the chord there, and
// on past it the way the tune is going rather than the same note twice.
function scTuneNote(bar) {
  var want = SC_TUNE[SC.tuneAt % SC_TUNE.length], before = SC_TUNE[(SC.tuneAt + SC_TUNE.length - 1) % SC_TUNE.length];
  SC.tuneAt++;
  var fits = function (m) { return bar.mid.concat(bar.low).some(function (c) { return (m - c) % 12 === 0; }); };
  var dir = want >= before ? 1 : -1, m = want, d;
  for (d = 0; d < 6; d++) {
    if (fits(want + dir * d)) { m = want + dir * d; break; }
    if (fits(want - dir * d)) { m = want - dir * d; break; }
  }
  if (m === SC.last) for (d = 1; d < 8; d++) if (fits(m + dir * d)) { m += dir * d; break; }
  SC.last = m;
  return m;
}

// Everything waiting, one to an eighth of the bar already running.
function scArrivals(t) {
  while (SC.queue.length && t - SC.queue[0].seen > SC_STALE_S) SC.queue.shift();
  while (SC.queue.length) {
    // `stepAt` is the next step not yet written, so the grid counts back from it.
    var back = Math.floor((SC.stepAt - Math.max(t + 0.03, SC.slot + SC_EIGHTH * 0.5)) / SC_EIGHTH);
    var at = SC.stepAt - back * SC_EIGHTH;
    if (at > t + SC_EIGHTH + 0.05) return;
    SC.slot = at;
    var a = SC.queue.shift(), bar = SC_BARS[(((SC.step - back) % 128 + 128) % 128) >> 3], m = scTuneNote(bar);
    var out = SC.bells, vel = 0.92 + Math.random() * 0.16;
    if (a.pan && SC.ctx.createStereoPanner) { out = SC.ctx.createStereoPanner(); out.pan.value = a.pan; out.connect(SC.bells); }
    if (a.voice === 'call') scPlay('harp', m, at, SC_EIGHTH * 3, 0.27 * vel, out);
    else {
      scPlay('piano', m, at, SC_EIGHTH * 5, 0.36 * vel, out);
      scPlay('piano', m - 12, at + 0.012, SC_EIGHTH * 5, 0.24 * vel, out);
    }
    SC.notes.push({ voice: a.voice, midi: m, at: at });
    if (SC.notes.length > 60) SC.notes.shift();
  }
}

/* ---------- what app/orb_sound.js calls ------------------------------- */

function scStart(ctx, music, notes, urls) {
  scGraph(ctx, music, notes);
  scLoad(ctx, urls);
  var t = ctx.currentTime;
  scCount();
  SC.calls = SC.raw.calls;
  SC.lines = SC.raw.lines;
  SC.level = 0;
  SC.level = scLevel(t);
  SC.levelAt = SC.lastT = t;
  SC.fadeUntil = [0, 0, 0];
  SC.queue.length = 0;
  SC.slot = 0;
  // Always from the top of a phrase, and never the first bar's every time.
  SC.step = Math.floor(SC.step / 32) * 32;
  SC.stepAt = 0;
  SC.layers[0].gain.value = 1;
  scLayers(t);
}

function scTick(ctx) {
  var t = ctx.currentTime, dt = clamp(t - SC.lastT, 0, 1);
  SC.lastT = t;
  scCount();
  SC.calls = scFollow(SC.calls, SC.raw.calls, dt);
  SC.lines = scFollow(SC.lines, SC.raw.lines, dt);
  var level = scLevel(t);
  if (level !== SC.level) { SC.level = level; SC.levelAt = t; scLayers(t); }
  // Nothing goes on the clock before the recordings are here, or while the
  // browser holds the speaker back.
  if (ctx.state !== 'running' || !SC.bank) { SC.stepAt = 0; SC.queue.length = 0; return; }
  if (SC.stepAt < t) SC.stepAt = t + 0.06;
  while (SC.stepAt < t + SC_AHEAD) {
    scStep(SC.step, SC.stepAt);
    SC.step++;
    SC.stepAt += SC_EIGHTH;
  }
  scArrivals(t);
  for (var i = SC.voices.length - 1; i >= 0; i--) if (SC.voices[i][1] < t) SC.voices.splice(i, 1);
}

function scArrived(voice, pan) {
  SC.queue.push({ voice: voice, pan: pan, seen: SC.ctx ? SC.ctx.currentTime : 0 });
  // Too many at once: a call goes before a job or a helper does.
  while (SC.queue.length > SC_QUEUE) {
    var i = SC.queue.findIndex(function (a) { return a.voice === 'call'; });
    SC.queue.splice(Math.max(0, i), 1);
  }
}

// The notes slider moved: the next note of the tune, at the new level.
function scPreview() { if (!SC.queue.length) scArrived('call', 0); }

function scHush(t) {
  SC.voices.forEach(function (v) { try { v[0].stop(t); } catch (e) {} });
  SC.voices.length = 0;
}

// The recordings could not be had: app/orb_sound.js plays its own chords.
function scFailed() { return SC.failed; }

// For the page's checks (`window.__rouh.orbSound`).
function scState() {
  return {
    level: SC.level, calls: +SC.calls.toFixed(2), lines: +SC.lines.toFixed(2), raw: SC.raw, tempo: SC_BPM,
    step: SC.step, played: SC.played, waiting: SC.queue.length, voices: SC.voices.length, notes: SC.notes.slice(-12),
    samples: SC.failed ? 'failed' : SC.bank ? 'ready' : SC.loading ? 'loading' : 'none',
    gains: SC.layers.map(function (g) { return +g.gain.value.toFixed(3); })
  };
}

export { scArrived, scFailed, scHush, scPreview, scStart, scState, scTick };
