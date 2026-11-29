/* The projector wall's live view of the voice (task 200, step 200-09; `rouh/walllive.py` on Rouh's side).
 *
 * Petar, 29 November 2026, 10:02: "the orb should be small and in the top-right corner. the status of what is going
 * on, should be in the top left ... I want to see all of them at all times (even the deactivated) and be obvious
 * which ones are on/off. I want to see the chat going on ... everything that is happening should be immediately
 * visible on the screen live. chat should scroll automatically with multiple turns."
 *
 * Two parts, drawn from one snapshot (`/api/projector/live`: `on`, what is on now, and `events`, everything that
 * happened since the last one):
 *
 *  - The status, top left: every state of the robot's voice and of Rouh, always on screen, lit or dark. A group
 *    whose states exclude each other (the robot's mode; the sound coming in) lights exactly one; a group whose
 *    states combine (the ears; what Rouh is doing; the links) lights each on its own.
 *  - The chat: each turn as it happens, the person's side with the microphone's live voice / sound / quiet, the
 *    words as they are written and the words that came out; Rouh's side with every step (waiting for the rest,
 *    thinking, each tool, the words as they come, its voice), each with its time from the end of the question.
 *    The robot's own moments (a wake word taken or dropped, "heard no words") come between them as small lines.
 *    It scrolls by itself: the newest is always at the bottom. Nothing on it is pressed.
 *
 * window.ProjectorLive.start(root, { source: function (since) { return Promise<snapshot> } }) draws into `root`.
 */
(function () {
  'use strict';

  var MOST_TURNS = 40;        // turns kept on the wall; older ones go
  var MOST_LINES = 400;       // rows of any kind kept

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = String(text);
    return e;
  }
  function secs(ms) {
    if (ms == null || !isFinite(ms)) return '';
    var s = ms / 1000;
    return (s < 10 ? s.toFixed(1) : String(Math.round(s))) + ' s';
  }
  function hhmmss(at) {
    var d = new Date(at * 1000);
    return d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
  }
  function plain(text) {
    return String(text || '').replace(/^\[[a-z_ -]+\]\s*/i, '').replace(/\*\*([^*]+)\*\*/g, '$1').replace(/`([^`]+)`/g, '$1')
      .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/^#+\s*/gm, '').replace(/\s+/g, ' ').trim();
  }

  // --- the status: every state, lit or dark ------------------------------------------------------------------
  //
  // one: exactly one of them is lit (they exclude each other). each: every one lit or dark on its own.
  var GROUPS = [
    { id: 'robot', name: 'Robot', how: 'one', lamps: [
      // "Standby" is the robot's own mode "asleep": waiting for its name. "Asleep" is the sleep mode Petar turns on
      // with "Rouh, go to sleep" (task 122, step 122-53), when its name does nothing until "Rouh, wake up". Petar,
      // 29 November 2026, 22:47: "there was a sleep thing but it now has a different meaning. one of the two needs
      // a new term" - so the old one is Standby, and Asleep means only the sleep mode.
      ['standby', 'Standby'], ['listening', 'Listening'], ['follow', 'Window'], ['thinking', 'Question sent'],
      ['speaking', 'Speaking'], ['stopped', 'Stopped'], ['sleeping', 'Asleep'], ['offline', 'Offline']] },
    // Task 122, step 122-55 (Petar, 30 November 2026: "can we display. on the control page and the projector page if
    // someone is looking at you ... say it "ON/OFF" on screen"): the robot's seeing part says whether a face looks
    // straight at its camera, and whose. Neither lamp lit: not known (its seeing part is off, or the robot is out).
    { id: 'look', name: 'Looking', how: 'one', lamps: [['on', 'ON'], ['off', 'OFF']] },
    { id: 'mic', name: 'Mic', how: 'each', lamps: [
      ['wake', 'Wake word'], ['question', 'Question'], ['deaf', 'Deaf'], ['wakeup', '"Wake up" only']] },
    { id: 'sound', name: 'Sound', how: 'one', meter: true, lamps: [
      ['quiet', 'Quiet'], ['sound', 'Sound'], ['voice', 'Voice']] },
    { id: 'rouh', name: 'Rouh', how: 'each', lamps: [
      ['ear', 'Ear open'], ['transcribing', 'Transcribing'], ['waiting', 'Waiting for rest'], ['thinking', 'Thinking'],
      ['tool', 'Running tool'], ['writing', 'Writing'], ['voice', 'Voice out']] },
    { id: 'links', name: 'Links', how: 'each', lamps: [
      ['robot', 'Robot linked'], ['wall', 'Wall live'], ['updating', 'Updating']] }
  ];

  function start(root, opts) {
    opts = opts || {};
    var source = opts.source;
    root.textContent = '';
    root.classList.add('live');

    // The status panel.
    var status = el('section', 'lv-status');
    status.setAttribute('aria-label', 'What the voice is doing now');
    var lamps = {};
    var meterFill = null, meterTick = null, toolName = null, waitLeft = null, levelText = null, lookWho = null;
    GROUPS.forEach(function (g) {
      var row = el('div', 'lv-group lv-' + g.how);
      row.setAttribute('data-group', g.id);
      var name = el('span', 'lv-name', g.name);
      name.title = g.how === 'one' ? 'One of these at a time' : 'Each on or off';
      row.appendChild(name);
      var list = el('ul', 'lv-lamps');
      list.setAttribute('aria-label', g.name + (g.how === 'one' ? ', one at a time' : ', each on or off'));
      g.lamps.forEach(function (l) {
        var li = el('li', 'lamp');
        li.setAttribute('data-lamp', l[0]);
        li.appendChild(el('i', 'mark'));
        var word = el('span', 'word', l[1]);
        li.appendChild(word);
        var state = el('span', 'sr', ' off');
        li.appendChild(state);
        if (g.id === 'rouh' && l[0] === 'tool') { toolName = el('span', 'extra'); li.appendChild(toolName); }
        if (g.id === 'rouh' && l[0] === 'waiting') { waitLeft = el('span', 'extra'); li.appendChild(waitLeft); }
        if (g.id === 'robot' && l[0] === 'sleeping') li.appendChild(el('span', 'extra', 'say "Rouh, wake up"'));
        if (g.id === 'look' && l[0] === 'on') { lookWho = el('span', 'extra'); li.appendChild(lookWho); }
        list.appendChild(li);
        lamps[g.id + '.' + l[0]] = { li: li, sr: state };
      });
      // The name in its own column, the lamps (and the meter) wrapping beside it, never under it.
      var body = el('div', 'lv-body');
      body.appendChild(list);
      row.appendChild(body);
      if (g.meter) {
        var meter = el('span', 'lv-meter');
        meter.setAttribute('aria-hidden', 'true');
        meterFill = el('i');
        meter.appendChild(meterFill);
        // Where "sound" begins, as the robot reports it (200-10): a mark on the bar, so a level under it is quiet.
        meterTick = el('b', 'lv-tick');
        meterTick.hidden = true;
        meter.appendChild(meterTick);
        body.appendChild(meter);
        levelText = el('span', 'lv-level');
        body.appendChild(levelText);
      }
      status.appendChild(row);
    });
    var warn = el('p', 'lv-warn');
    warn.hidden = true;
    status.appendChild(warn);
    // The sleep mode, said in full while it is on: why nothing answers its name, and how to wake it.
    var asleep = el('p', 'lv-asleep');
    asleep.hidden = true;
    asleep.appendChild(el('strong', null, 'The robot is asleep. '));
    asleep.appendChild(document.createTextNode('It does not answer its name. To wake it, say "Rouh, wake up" ' +
      '(or "wake up" twice within 10 seconds), or press Wake on its control page.'));
    status.appendChild(asleep);
    var last = el('p', 'lv-last', 'Last turn: none yet');
    status.appendChild(last);
    root.appendChild(status);

    // The chat.
    var chat = el('section', 'lv-chat');
    chat.setAttribute('aria-label', 'The conversation, live');
    chat.setAttribute('aria-live', 'polite');
    var list = el('ol', 'lv-turns');
    chat.appendChild(list);
    var empty = el('p', 'lv-empty', 'Nothing said yet. Say "Rouh" to the robot: each step shows here as it happens.');
    chat.appendChild(empty);
    root.appendChild(chat);

    function lit(key, on) {
      var l = lamps[key];
      if (!l) return;
      on = !!on;
      if (l.on === on) return;
      l.on = on;
      l.li.classList.toggle('on', on);
      l.sr.textContent = on ? ' on' : ' off';
    }

    // --- the chat's model: turns, each with the person's side and Rouh's ---------------------------------------
    var turns = [];
    var turn = null;           // the one being heard or answered
    var lastTimes = null;
    var on = {};               // the newest `on`
    var robotMode = '';
    var rows = 0;

    function scrollDown() {
      // The newest at the bottom, always: nothing here is scrolled by hand.
      chat.scrollTop = chat.scrollHeight;
    }
    function trim() {
      while (list.children.length > MOST_LINES || turns.length > MOST_TURNS) {
        var first = list.firstElementChild;
        if (!first) break;
        if (turns.length && turns[0].li === first) turns.shift();
        first.remove();
      }
    }
    function line(text, kind, at, robot) {
      // Inside the turn it belongs to, in time order, while one is open: among Rouh's steps once Rouh has started,
      // so what the robot did sits between what Rouh did before and after it; between turns otherwise.
      if (turn && turn.rouh && turn.li.parentNode === list) {
        var row = el('li', 'step robot ' + (kind === 'warn' ? 'warn' : 'quiet'));
        row.appendChild(el('i', 'mark'));
        row.appendChild(el('span', 'text', !robot || /^Robot /.test(text) ? text : 'Robot: ' + text.charAt(0).toLowerCase() + text.slice(1)));
        if (at) row.appendChild(el('time', null, since(turn, at)));
        turn.stepList.appendChild(row);
        rows++;
        return row;
      }
      var inTurn = turn && turn.li && turn.li.parentNode === list;
      var li = el(inTurn ? 'div' : 'li', 'lv-line' + (kind ? ' ' + kind : ''));
      if (kind === 'warn') li.appendChild(el('i', 'tri'));
      li.appendChild(el('span', 'text', text));
      if (at) li.appendChild(el('time', null, hhmmss(at)));
      (inTurn ? turn.li : list).appendChild(li);
      empty.hidden = true;
      rows++;
      trim();
      return li;
    }

    function newTurn(at) {
      var t = { at: at, li: el('li', 'lv-turn'), times: {}, steps: {}, text: '', tools: {} };
      var me = el('div', 'me');
      var head = el('div', 'head');
      t.mic = el('span', 'mic');
      t.mic.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/>' +
        '<path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg><b></b><b></b><b></b>';
      t.micWord = el('span', 'mic-word', 'Listening');
      head.appendChild(t.mic);
      head.appendChild(t.micWord);
      t.meTag = el('span', 'tag', '');
      head.appendChild(t.meTag);
      head.appendChild(el('time', null, hhmmss(at)));
      me.appendChild(head);
      t.words = el('p', 'words');
      me.appendChild(t.words);
      t.meTimes = el('p', 'times');
      me.appendChild(t.meTimes);
      t.li.appendChild(me);
      t.me = me;
      t.rouh = null;
      list.appendChild(t.li);
      turns.push(t);
      empty.hidden = true;
      trim();
      turn = t;
      return t;
    }
    function rouhSide(t) {
      if (t.rouh) return t.rouh;
      t.rouhStarted = true;
      var r = el('div', 'rouh');
      var head = el('div', 'head');
      head.appendChild(el('span', 'who', 'Rouh'));
      t.rouhTag = el('span', 'tag', '');
      head.appendChild(t.rouhTag);
      r.appendChild(head);
      t.stepList = el('ul', 'steps');
      r.appendChild(t.stepList);
      t.answer = el('p', 'answer');
      t.answer.hidden = true;
      r.appendChild(t.answer);
      t.rouhTimes = el('p', 'times');
      r.appendChild(t.rouhTimes);
      t.li.appendChild(r);
      t.rouh = r;
      return r;
    }
    // One of Rouh's steps, with the time it began counted from the end of the question (critic round 2).
    function step(t, key, text, state, at) {
      rouhSide(t);
      var s = t.steps[key];
      if (!s) {
        s = t.steps[key] = el('li', 'step');
        s.appendChild(el('i', 'mark'));
        s.appendChild(el('span', 'text'));
        s.appendChild(el('time', null, at ? since(t, at) : ''));
        t.stepList.appendChild(s);
      }
      s.children[1].textContent = text;
      s.className = 'step ' + (state || 'now');
      return s;
    }
    function since(t, at) {
      var from = t.times.end || t.at;
      return '+' + secs((at - from) * 1000);
    }
    function timesLine(t) {
      var mine = [], rouh = [];
      if (t.times.end) mine.push('spoke ' + secs((t.times.end - t.at) * 1000));
      if (t.times.heard && t.times.end) mine.push('words back +' + secs((t.times.heard - t.times.end) * 1000));
      if (t.times.empty) mine.push('no words');
      t.meTimes.textContent = mine.join(' · ');
      if (t.rouh) {
        if (t.times.firstWord) rouh.push('first word ' + since(t, t.times.firstWord));
        if (t.times.firstSound) rouh.push('first sound ' + since(t, t.times.firstSound));
        if (t.times.done) rouh.push('written ' + since(t, t.times.done));
        t.rouhTimes.textContent = rouh.join(' · ');
      }
      if (t.times.firstWord || t.times.firstSound || t.times.heard) {
        var parts = [];
        if (t.times.heard && t.times.end) parts.push('words back +' + secs((t.times.heard - t.times.end) * 1000));
        if (t.times.firstWord) parts.push('first word ' + since(t, t.times.firstWord));
        if (t.times.firstSound) parts.push('first sound ' + since(t, t.times.firstSound));
        lastTimes = parts;
        last.textContent = 'Last turn (' + hhmmss(t.at) + '): ' + parts.join(' · ');
      }
    }
    function openTurn(at) {
      // Rouh's side of a turn nobody was heard for (typed in the Robot chat, or the wait ran out).
      if (!turn) {
        var t = newTurn(at);
        t.micWord.textContent = 'Not by voice';
        t.me.classList.add('quiet-me');
        t.mic.classList.add('off');
      }
      return turn;
    }

    function ev(e) {
      var t = turn;
      switch (e.k) {
        case 'ear':
          if (e.on) {
            t = newTurn(e.at);
            t.listening = true;
          } else if (t) {
            t.listening = false;
            t.times.end = e.at;
            t.me.classList.remove('hearing');
            t.mic.classList.add('done');
            if (e.discard) {
              t.micWord.textContent = 'Not sent';
              t.meTag.textContent = 'thrown away on the robot';
              t.me.classList.add('dropped');
              turn = null;
            } else {
              t.micWord.textContent = 'Done speaking';
            }
            timesLine(t);
          }
          break;
        case 'partial':
          if (!t) t = newTurn(e.at);
          t.words.textContent = plain(e.text);
          t.words.className = 'words partial';
          t.meTag.textContent = 'transcribing';
          break;
        case 'heard':
          if (!t) t = newTurn(e.at);
          t.words.textContent = plain(e.text);
          t.words.className = 'words heard';
          t.meTag.textContent = 'heard';
          t.micWord.textContent = 'You said';
          t.times.heard = e.at;
          timesLine(t);
          break;
        case 'no_words':
          if (!t) t = newTurn(e.at);
          t.meTag.textContent = 'no words in ' + e.s + ' s of sound';
          t.micWord.textContent = 'No words';
          t.me.classList.add('dropped');
          t.times.empty = true;
          timesLine(t);
          turn = null;
          break;
        case 'waiting':
          t = openTurn(e.at);
          if (t.steps.think) step(t, 'think', 'Thought ' + secs((e.at - (t.thinkAt || e.at)) * 1000) + ': not finished, it says', 'done', e.at);
          t.waiting = true;
          step(t, 'wait', 'Waiting for the rest of the question, up to ' + e.s + ' s', 'warn', e.at);
          t.rouhTag.textContent = 'waiting for the rest';
          t.waitAt = e.at;
          break;
        case 'wait_over':
          if (t && t.steps.wait) {
            step(t, 'wait', e.answering ? 'Wait over after ' + secs((e.at - t.waitAt) * 1000) + ': answering what there is'
              : 'More words came after ' + secs((e.at - t.waitAt) * 1000), 'done', e.at);
          }
          break;
        case 'state':
          if (e.v === 'thinking') {
            t = openTurn(e.at);
            if (t.steps.think && t.steps.think.classList.contains('done')) {
              // Thinking again in the same turn (after the wait for the rest): a row of its own.
              t.steps['think' + (t.rethink = (t.rethink || 1) + 1)] = t.steps.think;
              delete t.steps.think;
            }
            step(t, 'think', 'Thinking', 'now', e.at);
            t.rouhTag.textContent = 'thinking';
            t.thinkAt = e.at;
          } else if (e.v === 'speaking' && t) {
            if (t.steps.think) step(t, 'think', 'Thought ' + secs((e.at - (t.thinkAt || e.at)) * 1000), 'done', e.at);
          } else if (e.v === 'idle' && t) {
            if (t.steps.think && !t.text && !t.waiting) step(t, 'think', 'Stopped thinking, nothing said', 'done', e.at);
            if (t.rouhTag && t.rouhTag.textContent === 'thinking') t.rouhTag.textContent = 'nothing said';
            // Rouh is idle and not waiting for the rest: the turn is over, whatever ended it (an error has no turn_end).
            if (!t.waiting && !t.voiceOn && !t.listening) {
              Object.keys(t.steps).forEach(function (k) {
                if (t.steps[k].classList.contains('now')) t.steps[k].className = 'step done';
              });
              turn = null;
            }
          }
          break;
        case 'tool':
          t = openTurn(e.at);
          // Each call by its own id: two calls of one tool at once are two rows (seen in the test copy, recall_pick).
          t.toolOpen = t.toolOpen || {};
          var who = e.id || e.name;
          var key = 'tool:' + (e.on ? (t.toolN = (t.toolN || 0) + 1) : t.toolOpen[who]);
          if (e.on) {
            t.toolOpen[who] = t.toolN;
            t.tools[key] = e.at;
            step(t, key, 'Running ' + e.name + (e.label ? ': ' + plain(e.label) : ''), 'now', e.at);
          } else {
            var began = t.tools[key];
            var s = t.steps[key];
            var words = s ? s.children[1].textContent.replace(/^Running /, '') : e.name;
            step(t, key, words + ' · ' + (began ? secs((e.at - began) * 1000) : 'done') + (e.ok === false ? ' · failed' : ''),
              e.ok === false ? 'bad' : 'done', e.at);
          }
          break;
        case 'delta':
          t = openTurn(e.at);
          rouhSide(t);
          if (!t.times.firstWord) { t.times.firstWord = e.at; timesLine(t); }
          t.text += e.text || '';
          t.answer.textContent = plain(t.text);
          t.answer.hidden = false;
          t.answer.classList.add('coming');
          t.rouhTag.textContent = 'writing';
          if (t.steps.think) step(t, 'think', 'Thought ' + secs((e.at - (t.thinkAt || e.at)) * 1000), 'done', e.at);
          break;
        case 'retract':
          if (t && t.rouh) { t.text = ''; t.answer.textContent = ''; t.answer.hidden = true; }
          break;
        case 'done':
          t = openTurn(e.at);
          rouhSide(t);
          if (e.text) { t.text = e.text; t.answer.textContent = plain(e.text); t.answer.hidden = false; }
          t.answer.classList.remove('coming');
          t.times.done = e.at;
          t.rouhTag.textContent = t.voiceOn ? 'speaking' : 'answered';
          if (t.steps.think) step(t, 'think', 'Thought ' + secs((e.at - (t.thinkAt || e.at)) * 1000), 'done', e.at);
          timesLine(t);
          break;
        case 'sound_out':
          t = openTurn(e.at);
          if (!t.times.firstSound) { t.times.firstSound = e.at; timesLine(t); }
          step(t, 'voice', 'Voice going out to the robot', 'now', e.at);
          t.voiceOn = true;
          break;
        case 'voice':
          if (!t) break;
          if (e.on) { step(t, 'voice', 'Voice going out to the robot', 'now', e.at); t.voiceOn = true; }
          else if (t.steps.voice) {
            step(t, 'voice', 'Voice sent' + (e.bytes ? ' (' + secs(e.bytes / 48) + ' of sound)' : ''), 'done', e.at);
            t.voiceOn = false;
            if (t.rouhTag) t.rouhTag.textContent = 'answered';
          }
          break;
        case 'turn_end':
          if (t) {
            Object.keys(t.steps).forEach(function (k) {
              if (t.steps[k].classList.contains('now')) t.steps[k].className = 'step done';
            });
            if (t.answer) t.answer.classList.remove('coming');
            if (t.rouhTag && !t.text && t.rouhTag.textContent !== 'answered') t.rouhTag.textContent = e.how || 'ended';
            turn = null;
          }
          break;
        case 'robot':
          robotLine(e);
          break;
        case 'robot_mode':
          robotMode = e.mode;
          break;
        case 'link':
          line(e.on ? 'Robot linked to Rouh' : 'Robot link closed', e.on ? 'quiet' : 'warn', e.at);
          break;
        case 'interrupt':
          line('Robot told Rouh to stop', 'quiet', e.at);
          break;
        case 'own_echo':
          line('Rouh heard its own voice back from the speaker: dropped', 'warn', e.at);
          break;
        case 'error':
          line('Error: ' + plain(e.text), 'warn', e.at);
          break;
      }
    }

    // The robot's own moments, as it reports them (rouh_voice.py, `tell`).
    function robotLine(e) {
      var w = e.what;
      // A new wake word starts something new: it never belongs to the turn before.
      if (w === 'wake' && turn && !turn.listening) turn = null;
      var said = {
        wake: 'Wake word "' + (e.word || '') + '" ' + (e.score != null ? Number(e.score).toFixed(2) : '') + ': listening',
        wake_dropped: 'Wake word "' + (e.word || '') + '" ' + (e.score != null ? Number(e.score).toFixed(2) : '') +
          ' not taken' + (e.why ? ': ' + e.why : ''),
        no_link: 'Woke, but no link to Rouh',
        no_light: 'Woke, but the listening light is not on',
        ended: 'Question ended on the robot' + (e.why ? ': ' + e.why : ''),
        nothing: 'Robot heard nothing said: back to standby',
        no_name: 'No "Rouh" in the words: not taken',
        asleep_on_idle: 'Robot took Rouh\'s "idle" as no words and went back to standby',
        gave_up: 'No answer in 30 s: robot back to standby',
        window: 'Listening for a next question, no wake word needed',
        window_closed: 'No next question: back to the wake word',
        stopped: 'Stopped' + (e.why ? ': ' + e.why : ''),
        late_answer: 'An answer came while the robot was on standby: playing it',
        sleeping: 'Robot went to sleep' + (e.why ? ' (' + ({ voice: 'by voice', page: 'Sleep pressed' }[e.why] || e.why) + ')' : '') +
          ': its name does nothing until "Rouh, wake up"',
        awake: 'Robot woke up' + (e.why ? ' (' + ({ voice: 'by voice', page: 'Wake pressed' }[e.why] || e.why) + ')' : '') +
          ': its name works again'
      }[w] || ('Robot: ' + w + (e.why ? ' (' + e.why + ')' : ''));
      var bad = { wake_dropped: 1, no_link: 1, no_light: 1, nothing: 1, no_name: 1, asleep_on_idle: 1, gave_up: 1, late_answer: 1 }[w];
      line(said, bad ? 'warn' : 'quiet', e.at, true);
    }

    // --- what is on now -------------------------------------------------------------------------------------
    var wallLive = true, updating = false, waitUntil = 0;
    function drawOn() {
      var r = on.robot || {};
      // Rouh out of reach: what the robot last said is not "now", and not "offline" either: its last mode stays,
      // drawn dashed as not known now (critic round 2), and the rest of its rows go dark.
      var live = !!on.robot_live && wallLive;
      // Every mode the robot has lights one lamp: recording is listening, no-link (woken with no link) is offline.
      // The robot's mode "asleep" is Standby; asleep by request (r.sleeping) is the sleep mode, Asleep.
      var lastMode = r.held ? 'stopped' : (r.sleeping && r.mode === 'asleep') ? 'sleeping' :
        ({ recording: 'listening', 'no-link': 'offline', asleep: 'standby' }[r.mode] || r.mode);
      if (GROUPS[0].lamps.every(function (l) { return l[0] !== lastMode; })) lastMode = 'offline';
      var mode = live ? lastMode : (wallLive ? 'offline' : '');
      GROUPS[0].lamps.forEach(function (l) {
        lit('robot.' + l[0], l[0] === mode);
        lamps['robot.' + l[0]].li.classList.toggle('stale', !wallLive && l[0] === lastMode);
      });
      // Someone looking at the robot (122-55): ON with the name (or "someone"), OFF, or neither when not known.
      var look = live && typeof r.looking === 'boolean' ? r.looking : null;
      lit('look.on', look === true);
      lit('look.off', look === false);
      if (lookWho) lookWho.textContent = look === true ? (r.looking_who || 'someone') : '';
      // Asleep, the wake word is heard and ignored; only the word listener's "wake up" counts.
      lit('mic.wake', live && !!r.wake_ears && !r.sleeping);
      lit('mic.wakeup', live && !!r.sleeping);
      lit('mic.question', live && !!r.question_ears);
      lit('mic.deaf', live && !!r.deaf);
      var sound = live ? (r.sound || 'quiet') : '';
      lit('sound.quiet', sound === 'quiet');
      lit('sound.sound', sound === 'sound');
      lit('sound.voice', sound === 'voice');
      if (meterFill) {
        // Step 200-10 (Petar, 29 November 2026: "the white bar is constantly jiggling between 30 and 70% ... 67-70 of
        // how much?"): the bar starts at the room, so a quiet room is an empty bar, and is full at 64 times the room
        // (a voice near the robot); the numbers are of 32,767, the loudest the microphone takes. The level is the
        // robot's loudest 0.2 s average since its last report (one 20 ms moment before 200-10).
        var level = live && r.level != null ? r.level : 0, noise = Math.max(20, r.noise || 200);
        var share = function (x) { return Math.max(0, Math.min(1, Math.log(Math.max(x, noise) / noise) / Math.log(64))); };
        meterFill.style.transform = 'scaleX(' + share(level).toFixed(3) + ')';
        meterFill.className = sound;
        var line = live && r.line ? r.line : 0;
        meterTick.hidden = !line;
        if (line) meterTick.style.left = (share(line) * 100).toFixed(1) + '%';
        levelText.textContent = live ? 'level ' + Math.round(level) + ' · room ' + Math.round(noise) +
          (line ? ' · sound over ' + Math.round(line) : '') + ' (of 32,767)' : 'no report';
      }
      lit('rouh.ear', on.hearing);
      lit('rouh.transcribing', on.transcribing);
      lit('rouh.waiting', on.waiting_for > 0);
      waitUntil = on.waiting_for > 0 ? Date.now() + on.waiting_for * 1000 : 0;
      lit('rouh.thinking', on.thinking);
      lit('rouh.tool', on.tools && on.tools.length);
      if (toolName) toolName.textContent = on.tools && on.tools.length ? on.tools.join(', ') : '';
      lit('rouh.writing', on.writing);
      lit('rouh.voice', on.voice_out);
      lit('links.robot', on.linked && wallLive);
      lit('links.wall', wallLive);
      lit('links.updating', updating);
      // The trouble 200-08 found, said as it happens: the robot asleep while Rouh waits for the rest.
      var stuck = live && r.mode === 'asleep' && on.waiting_for > 0;
      warn.hidden = !stuck;
      if (stuck) warn.textContent = 'Robot is on standby while Rouh waits for the rest of the question';
      asleep.hidden = !(r.sleeping && (live || !wallLive));
      asleep.classList.toggle('stale', !live);
      // The person's side of the turn being heard: the microphone's voice, sound or quiet, live.
      // The word stays the microphone's whatever the words below it are doing (critic round 1).
      if (turn && turn.listening) {
        turn.mic.className = 'mic ' + (sound || 'quiet');
        turn.me.classList.add('hearing');
        turn.micWord.textContent = sound === 'voice' ? 'Voice' : sound === 'sound' ? 'Sound, not a voice' : 'Quiet';
      }
    }
    function tick() {
      if (waitLeft) waitLeft.textContent = waitUntil > Date.now() ? Math.ceil((waitUntil - Date.now()) / 1000) + ' s' : '';
    }
    setInterval(tick, 250);

    var seq = 0, boot = null, stopped = false, timer = 0;
    function take(d) {
      if (!d) return;
      if (boot !== null && d.boot !== boot) {
        // Rouh restarted: its log began again, so everything after it is new.
        line('Rouh restarted: the log starts again here', 'warn', d.now);
        turn = null;
      }
      var fresh = boot === null || d.boot !== boot;
      boot = d.boot;
      on = d.on || {};
      (d.events || []).forEach(function (e) {
        if (!fresh && e.seq <= seq) return;
        try { ev(e); } catch (x) { /* one odd event never stops the view */ }
      });
      seq = d.seq || seq;
      drawOn();
      tick();
      scrollDown();
    }
    function ask() {
      if (stopped || !source) return;
      source(boot === null ? 0 : seq).then(function (d) {
        if (stopped) return;
        if (!wallLive || updating) { wallLive = true; updating = false; }
        take(d);
        timer = setTimeout(ask, 30);
      }, function () {
        if (stopped) return;
        wallLive = false;
        updating = true;
        drawOn();
        timer = setTimeout(ask, 2000);
      });
    }
    drawOn();
    ask();
    return {
      take: take,
      lost: function (yes) { wallLive = !yes; updating = !!yes; drawOn(); },
      stop: function () { stopped = true; clearTimeout(timer); },
      stats: function () { return { rows: rows, turns: turns.length, seq: seq, last: lastTimes, mode: robotMode }; }
    };
  }

  window.ProjectorLive = { start: start };
})();
