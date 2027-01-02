/* Rouh's page, the microphone in words: why it could not be had, and what to do about it.
 *
 * Which kind of phone or computer this is, and for it where the microphone is allowed; what the
 * browser said; the same in Rouh for Mac's words; and Dictate's card when it was refused. Out of
 * app/controls.js, where Dictate and the microphone button themselves are. It makes only its own
 * variable when it runs.
 */
import { $ } from 'app/helpers.js';
import { notify } from 'app/notices.js';
import { micWhy } from 'app/voice.js';

//: Dictate's last card about the microphone, taken away by the next press.
var MICNOTE = { card: /** @type {{ remove: () => void } | null} */ (null), why: '', at: 0 };

/** The kind of phone, whose settings are the ones to name: 'ios' (an iPad says it is a Mac, with a
    touch screen), 'android', or '' for anything else. @returns {'ios' | 'android' | ''} */
function phoneKind() {
  var ua = navigator.userAgent || '';
  if (/iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return 'ios';
  if (/Android/.test(ua)) return 'android';
  return '';
}
function onIPhone() { return phoneKind() === 'ios'; }

/** Why the microphone could not be had, in plain words, for Dictate or the voice conversation.
    @param {any} err @param {string} what 'Dictate' or 'The voice conversation'
    @param {string} again what to press after @param {boolean} [waited] Dictate already waited for it
    @returns {{ title: string, body: string }} */
function micWords(err, what, again, waited) {
  var why = micWhy(err);
  var phone = onIPhone();
  var kind = phoneKind();
  // Dictate's card has Type instead to press, which says it already; the voice conversation's has not.
  var tail = what === 'Dictate' ? '' : ' Typing still works.';
  // Where to allow it. On a phone, a microphone that is not found may be missing, in another app's
  // hands or not allowed, so both checks are named: one tester read it as surely permission (trial
  // 2078: "plugging in a headset won't help"), the next as surely no device (trial 2079: "the headline
  // blames permission").
  var allow = kind === 'ios'
    ? 'Allow it in Safari under aA, Website Settings, Microphone, or in Settings, Apps, Safari, Microphone.'
    : kind === 'android'
      ? 'Allow it in the browser: press the icon left of the address, then Permissions, and turn on Microphone.'
      : 'Allow the microphone for this site in the browser\'s settings.';
  if (why === 'none' && kind) return {
    title: what + ' found no microphone it can use.',
    body: (kind === 'ios' ? 'Close any app using it, and allow it in Safari under aA, Website Settings, Microphone.'
      : 'Close any app using it, and allow it under the icon left of the address, Permissions.')
      + ' Then press ' + again + ' again.' + tail
  };
  if (why === 'denied') return {
    title: what + ' cannot use the microphone: it is not allowed for Rouh.',
    body: allow + ' Then press ' + again + ' again.' + tail
  };
  if (why === 'none') return {
    title: what + ' found no microphone on this device.',
    body: 'Connect a microphone or headset, then press ' + again + ' again.' + tail
  };
  if (why === 'busy') return {
    title: waited ? what + ' still cannot get the microphone: another app is using it.'
      : what + ' cannot use the microphone: another app is using it.',
    body: (phone
      ? 'Stop it first, such as a dictation keyboard, a call or a recording, then press ' + again + ' again.'
      : 'Close the other app or tab using it, then press ' + again + ' again.') + tail
  };
  if (why === 'unanswered') return {
    title: what + ' got no answer from the microphone.',
    body: (phone ? 'If your iPhone asked whether Rouh may use the microphone, answer it.' : 'If the browser asked whether Rouh may use the microphone, answer it.')
      + ' Another app holding the microphone can also cause this. Then press ' + again + ' again.' + tail
  };
  if (why === 'unsupported') return {
    title: what + ' cannot reach a microphone in this browser.',
    body: (phone ? 'Open Rouh in Safari or as a Home Screen app.' : 'Open Rouh in a current browser such as Safari, Chrome or Firefox.') + tail
  };
  return {
    title: what + ' could not open the microphone.',
    body: 'Press ' + again + ' to try again.' + tail
  };
}

/** What the browser said, for Details and Copy for help. @param {any} err */
function micSaid(err) {
  if (!err) return '';
  var name = err.name && err.name !== 'Error' ? String(err.name) : '';
  var said = err.message ? String(err.message) : '';
  var both = [name, said].filter(Boolean).join(': ');
  var session = err.rouhSession ? 'Audio session: ' + String(err.rouhSession) : '';
  return [both ? 'What the browser said: ' + both : '', session].filter(Boolean).join('\n');
}

/** Whether the page is inside Rouh for Mac, where a refused microphone is the Mac's to allow, not a browser's
    (Petar, 20 December 2026, of the error below in the Mac app: there is no browser setting to find there).
    `bridge` is the app's own (`window.rouhForMac`, 0.5.17 on); an older app shows only as a Mac web view
    with no browser's name in its user agent, and cannot be given the microphone until it is updated.
    @returns {{ bridge: Window['rouhForMac'] | null } | null} */
function macApp() {
  if (window.rouhForMac) return { bridge: window.rouhForMac };
  var ua = navigator.userAgent || '';
  if (/Macintosh/.test(ua) && /AppleWebKit\//.test(ua) && !/(Safari|Chrome|Firefox|Edg|OPR)\//.test(ua)) return { bridge: null };
  return null;
}

/** A microphone refused in Rouh for Mac, said in the Mac's words, with the Mac's settings to press.
    @param {string} what 'Dictate' or 'The voice conversation' @param {string} again what to press after
    @returns {{ title: string, body: string, action: { label: string, run: () => void } | null } | null} */
function macMicWords(what, again) {
  var mac = macApp();
  if (!mac) return null;
  if (!mac.bridge) return {
    title: what + ' cannot use the microphone in this version of Rouh for Mac.',
    body: 'Choose Check for Updates in Rouh\'s menu in the menu bar, then open this window again and press ' + again + '. Typing still works.',
    action: null
  };
  var bridge = mac.bridge;
  if (bridge.mic === 'restricted') return {
    title: what + ' cannot use the microphone: this Mac\'s administrator does not allow it.',
    body: 'Ask whoever manages this Mac to allow the microphone for Rouh for Mac. Typing still works.',
    action: null
  };
  return {
    title: what + ' cannot use the microphone: macOS has not allowed Rouh for Mac to use it.',
    body: 'In System Settings, open Privacy & Security, then Microphone, and turn on Rouh for Mac. Then press ' + again + ' again. Typing still works.',
    action: { label: 'Open Microphone settings', run: function () { bridge.openMicrophoneSettings(); } }
  };
}

/** Dictate could not open a microphone: said in plain words, on the screen, with the box to type in
    as the one thing to press. It says nothing on the voice conversation's button, which was never
    pressed: a retry offered there would look like starting the conversation the person did not want.
    @param {any} err @param {boolean} [waited] it already waited for another app to let go */
function dictationRefused(err, waited) {
  var words = micWords(err, 'Dictate', 'Dictate', waited);
  var title = words.title, body = words.body;
  // The same answer to another press says so, or the card looks as if the press did nothing
  // (trials 2078 and 2079: "I couldn't tell if the retry happened").
  var why = micWhy(err);
  if (MICNOTE.why === why && Date.now() - MICNOTE.at < 120000 && title.indexOf(' still ') < 0) {
    title = title.replace(/^Dictate /, 'Dictate still ');
  }
  MICNOTE.why = why;
  MICNOTE.at = Date.now();
  var typeInstead = { label: 'Type instead', run: function () { var box = $('input'); if (box) box.focus(); } };
  var mac = micWhy(err) === 'denied' ? macMicWords('Dictate', 'Dictate') : null;
  if (mac) {
    MICNOTE.card = notify(mac.title, { tone: 'error', body: mac.body, tech: micSaid(err),
      action: mac.action || typeInstead, also: mac.action ? typeInstead : null });
    return;
  }
  MICNOTE.card = notify(title, { tone: 'error', body: body, tech: micSaid(err), action: typeInstead });
}

export { MICNOTE, onIPhone, micWords, micSaid, macApp, macMicWords, dictationRefused };
