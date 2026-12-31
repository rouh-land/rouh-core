/* Saying a dream instead of typing it (the dream journal, `dreamjournal.js`).

   The journal's own microphone, by the rule of Rouh's page (`voice.js`): it is opened by a press and by nothing
   else, `open` and `shut` are the only two functions here that touch it, and shutting it ends its track, so the
   phone's orange dot goes out. The page's own voice is not used, because the words would have to pass through the
   page around this frame.

   What is said is cut at its pauses and handed on in pieces (`hear`), so the words come while the person still
   speaks. The sound is in this device's memory until its piece is heard, and nowhere after that. */
(function () {
  'use strict';

  const RATE = 16000, FRAME = 320;                 // 20 ms a frame, as `mic-worklet.js` gives them
  const PAUSE = 40, SHORT = 100, LONG = 1100;      // frames: a pause ends a piece of 2 s or more; none is over 22 s
  const QUIET = 60 * 50, MOST = 20 * 60 * 50;      // a minute with nothing said, or twenty in all, ends it
  let mic = null;

  const words = {
    NotAllowedError: 'The microphone is not allowed here. Allow it for Rouh in your browser’s settings, or type instead.',
    NotFoundError: 'There is no microphone on this device. Type it instead.',
    NotReadableError: 'Another app is using the microphone. Try again, or type it.',
  };
  const said = (e) => words[e && e.name] || 'The microphone did not start. Try again, or type it.';

  /** `hear(pcm)` gives a promise of the words; `on` is told `words`, `level` (0 to 1), `wrong` and `ended`. */
  async function open(worklet, hear, on) {
    if (mic) return;
    const me = mic = { on: on, frames: [], loud: 0, still: 0, since: 0, all: 0, floor: 0.004, spoke: false, line: Promise.resolve(), waiting: 0 };
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx || !navigator.mediaDevices || !window.AudioWorkletNode) throw new Error('none');
      me.ctx = new Ctx();
      const woken = me.ctx.resume();                // inside the press, or an iPhone never starts it
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: false, noiseSuppression: true, autoGainControl: true } });
      if (mic !== me) { stream.getTracks().forEach((t) => t.stop()); me.ctx.close(); return; }
      me.stream = stream;
      stream.getAudioTracks()[0].addEventListener('ended', () => { if (mic === me) shut(); });
      await woken;
      await me.ctx.audioWorklet.addModule(worklet);
      if (mic !== me) return;
      me.node = new AudioWorkletNode(me.ctx, 'mic-processor', { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1], processorOptions: { targetRate: RATE, frameSamples: FRAME } });
      me.node.port.onmessage = (e) => { if (e.data && e.data.pcm) frame(me, new Int16Array(e.data.pcm), e.data.rms || 0, hear); };
      const sink = me.ctx.createGain();
      sink.gain.value = 0;
      me.ctx.createMediaStreamSource(stream).connect(me.node);
      me.node.connect(sink).connect(me.ctx.destination);
    } catch (e) {
      if (mic === me) { mic = null; end(me); on.wrong(said(e)); on.ended(); }
    }
  }

  function frame(me, pcm, rms, hear) {
    if (mic !== me) return;
    me.hear = hear;
    // The room's own noise, followed down quickly and up slowly: somebody half awake speaks low.
    me.floor = rms < me.floor ? me.floor * 0.8 + rms * 0.2 : me.floor * 0.998 + Math.min(rms, 0.02) * 0.002;
    const speaks = rms > Math.max(0.0035, me.floor * 2.2);
    me.frames.push(pcm);
    me.all++;
    if (speaks) { me.loud++; me.still = 0; me.since = 0; } else { me.still++; me.since++; }
    if (me.all % 4 === 0) me.on.level(Math.min(1, Math.sqrt(rms / 0.12)));
    // Before anything is said only the last half second is kept, so that the first word is whole.
    if (!me.loud && me.frames.length > 25) me.frames.shift();
    if ((me.loud > 8 && me.still >= PAUSE && me.frames.length >= SHORT) || me.frames.length >= LONG) piece(me);
    if (me.since > QUIET || me.all > MOST) shut();
  }

  function piece(me) {
    const frames = me.frames, loud = me.loud;
    me.frames = []; me.loud = 0;
    if (loud < 5 || !me.hear) return;
    const pcm = new Int16Array(frames.reduce((n, f) => n + f.length, 0));
    let at = 0;
    frames.forEach((f) => { pcm.set(f, at); at += f.length; });
    const heard = me.hear(pcm.buffer);
    heard.catch(() => {});
    me.waiting++;
    // In the order they were said, whichever is heard first.
    me.line = me.line.then(() => heard).then((w) => { if (w) me.on.words(w); }, (e) => { me.on.wrong((e && e.message) || said(null)); if (mic === me) shut(); })
      .then(() => { me.waiting--; });
  }

  function end(me) {
    if (me.stream) me.stream.getTracks().forEach((t) => t.stop());
    if (me.node) { me.node.port.onmessage = null; me.node.port.postMessage('stop'); }
    if (me.ctx) me.ctx.close().catch(() => {});
    me.stream = me.node = me.ctx = null;
  }

  /** Shut it, and give a promise that is kept when the last words have come. `drop`: throw away what is not heard yet. */
  function shut(drop) {
    const me = mic;
    if (!me) return Promise.resolve();
    mic = null;
    end(me);
    if (drop) { me.frames = []; me.on = { words() {}, level() {}, wrong() {}, ended() {} }; return Promise.resolve(); }
    piece(me);
    return me.line.then(() => me.on.ended());
  }

  window.RouhDreamVoice = Object.freeze({ open: open, shut: shut, isOpen: () => !!mic,
    can: () => !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.AudioWorkletNode) });
})();
