/* A made-up debugging session for the prototype (names and words invented): a good turn with a tool, a question
 * lost the way 200-08 found (Rouh waits for the rest, the robot goes to sleep), a wake word dropped, and a turn
 * being heard now, the microphone hearing a voice. Fed to ProjectorLive as `/api/projector/live` would. */
(function () {
  var t0 = Date.now() / 1000 - 140, seq = 0, events = [];
  function at(s, k, extra) { var e = { seq: ++seq, at: t0 + s, k: k }; for (var x in extra) e[x] = extra[x]; events.push(e); }
  at(0, 'link', { on: true });
  at(4, 'robot', { what: 'wake', word: 'rouh', score: 0.71 });
  at(4.3, 'ear', { on: true });
  at(5.4, 'partial', { text: 'What is the' });
  at(6.2, 'partial', { text: 'What is the weather tomorrow in' });
  at(7.0, 'partial', { text: 'What is the weather tomorrow in Sofia' });
  at(8.0, 'ear', { on: false });
  at(8.0, 'robot', { what: 'ended', why: '0.9 s of quiet after 3.7 s' });
  at(8.34, 'heard', { text: 'What is the weather tomorrow in Sofia?' });
  at(8.4, 'state', { v: 'thinking' });
  at(9.9, 'tool', { name: 'web_search', on: true, label: 'weather Sofia tomorrow' });
  at(11.1, 'tool', { name: 'web_search', on: false, ok: true });
  at(12.6, 'delta', { text: 'Tomorrow in Sofia: ' });
  at(13.0, 'delta', { text: 'sunny, 4 to 11 degrees, a light wind from the west.' });
  at(13.5, 'state', { v: 'speaking' });
  at(14.1, 'sound_out', {});
  at(14.1, 'voice', { on: true });
  at(14.3, 'done', { text: 'Tomorrow in Sofia: sunny, 4 to 11 degrees, a light wind from the west.' });
  at(19.6, 'voice', { on: false, bytes: 254000 });
  at(19.7, 'turn_end', { how: 'finished' });
  at(20.2, 'robot', { what: 'window' });
  at(24.3, 'robot', { what: 'window_closed' });
  at(51, 'robot', { what: 'wake_dropped', word: 'rouh', score: 0.44, why: 'no voice in the last second' });
  at(70, 'robot', { what: 'wake', word: 'rouh', score: 0.62 });
  at(70.3, 'ear', { on: true });
  at(71.5, 'partial', { text: 'Yes, and I was going to' });
  at(73.4, 'ear', { on: false });
  at(73.4, 'robot', { what: 'ended', why: '0.9 s of quiet after 3.1 s' });
  at(73.8, 'heard', { text: 'Yes, and I was going to--' });
  at(73.9, 'state', { v: 'thinking' });
  at(76.0, 'waiting', { s: 20, mark: 'cut off' });
  at(76.0, 'state', { v: 'idle' });
  at(76.1, 'robot_mode', { mode: 'asleep', was: 'thinking' });
  at(76.1, 'robot', { what: 'asleep_on_idle' });
  at(96.0, 'wait_over', { answering: true });
  at(96.1, 'state', { v: 'thinking' });
  at(98.9, 'delta', { text: 'You were going to say something; I did not catch the rest. Go on.' });
  at(99.2, 'sound_out', {});
  at(99.2, 'voice', { on: true });
  at(99.3, 'robot', { what: 'late_answer' });
  at(99.4, 'done', { text: 'You were going to say something; I did not catch the rest. Go on.' });
  at(103.0, 'voice', { on: false, bytes: 172000 });
  at(103.1, 'turn_end', { how: 'finished' });
  at(136, 'robot', { what: 'wake', word: 'rouh', score: 0.81 });
  at(136.3, 'ear', { on: true });
  at(138.2, 'partial', { text: 'Rouh, hide the orb on the' });
  var on = { robot: { mode: 'listening', wake_ears: false, question_ears: true, deaf: false, sound: 'voice', level: 1480, noise: 190, line: 570, light: true },
             robot_age: 0.1, robot_live: true, linked: true, hearing: true, transcribing: true, waiting_for: 0,
             thinking: false, tools: [], writing: false, voice_out: false, state: 'listening' };
  if (/lost/.test(location.hash)) {
    // The moment of 200-08's trouble: Rouh waits for the rest, the robot has gone to sleep.
    var cut = events.filter(function (e) { return e.at <= t0 + 76.2; });
    var shift = Date.now() / 1000 - (t0 + 78);
    cut.forEach(function (e) { e.at += shift; });
    events = cut; seq = cut[cut.length - 1].seq;
    on = { robot: { mode: 'asleep', wake_ears: true, question_ears: false, deaf: false, sound: 'quiet', level: 180, noise: 190, line: 570, light: false },
           robot_age: 0.2, robot_live: true, linked: true, hearing: false, transcribing: false, waiting_for: 18,
           thinking: false, tools: [], writing: false, voice_out: false, state: 'idle' };
  }
  var sent = false, levels = [1480, 1720, 960, 430, 1610, 2050, 880, 260, 210, 1300];
  window.PROJECTOR_LIVE_DEMO = function (since) {
    return new Promise(function (ok) {
      if (!sent) { sent = true; ok({ boot: 1, seq: seq, now: Date.now() / 1000, events: events.slice(), on: on }); return; }
      setTimeout(function () {
        var l = /lost/.test(location.hash) ? 180 + (Math.floor(Date.now() / 300) % 3) * 15 : levels[(Math.floor(Date.now() / 300)) % levels.length];
        on.robot.level = l;
        on.robot.sound = l > 900 ? 'voice' : l > 380 ? 'sound' : 'quiet';
        ok({ boot: 1, seq: seq, now: Date.now() / 1000, events: [], on: on });
      }, 300);
    });
  };
})();
