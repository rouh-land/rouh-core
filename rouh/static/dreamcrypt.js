/* The dream journal's lock (`rouh/dream_journal.py`): everything that is encrypted or opened, on
   this device and nowhere else. The page (dreamjournal.js) draws; this never touches the screen,
   the network or the browser's storage.

   How it is locked
   ----------------
   - The journal is a key pair (ECDH on P-256, which every browser's WebCrypto has). Rouh keeps the
     public half in the open, so a dream can be sealed with nothing unlocked: that is what lets one
     be written half awake. Only the private half opens them, and it leaves this device
     only wrapped, as below.
   - A dream is sealed to the public key: a fresh key pair for each one, ECDH, HKDF-SHA-256, then
     AES-256-GCM bound to the dream's own id. What is sealed is its date, title and words together,
     padded to whole blocks of 512 bytes, so neither the date nor the exact length can be read.
   - The private half is wrapped once for each way in, each time under a key made on the device:
       passkey      32 bytes only that passkey can work out, after Face ID, Touch ID, a fingerprint
                    or Windows Hello (the WebAuthn `prf` extension), through HKDF. In Rouh for Mac's own
                    window, where Apple lets no page use passkeys, the app gives them instead, from a key
                    in the Mac's Secure Enclave that only Touch ID opens (`askMac`);
       passphrase   the PIN, or a passphrase: PBKDF2-SHA-256, a million rounds, a salt of its own. Four
                    digits are few, so what they open is never handed out to be guessed at: Rouh holds it
                    back until it is given the check worked out here from the PIN (`held`), and counts the
                    wrong ones. The PIN itself never leaves the device. (One made before PINs opens as it
                    did, `unwrap`, until it is changed.);
       account      the spare: 32 random bytes that Rouh keeps, with what they open, under a key of its own that is
                    in no backup, and gives back to whoever proves who they are and then types a code sent
                    by email (`rouh/dream_recovery.py`). So Rouh's machine, taken over whole, could open it;
       recovery     in a journal from before that, a key of 128 random bits shown once at setup, through HKDF.
     Any one of them opens the same journal, and taking one away leaves the others as they were.
   - The proof is 32 bytes worked out from the private half. Rouh keeps only its hash, and asks for it
     before it hands over a sealed dream or changes anything, so somebody at an unlocked Rouh who
     cannot open the journal cannot empty it either. Nothing can be opened with it. */
(function () {
  'use strict';

  const subtle = window.crypto && window.crypto.subtle;
  const text = new TextEncoder();
  const read = new TextDecoder();
  const CURVE = { name: 'ECDH', namedCurve: 'P-256' };
  const ROUNDS = 1000000;
  const BLOCK = 512;
  //: The input every passkey's prf is asked with. The passkey's own secret is what makes the answer its own.
  const PRF_SALT = text.encode('rouh dream journal, passkey, 1');
  //: Crockford's letters: no I, L, O or U, so a key copied by hand is hard to get wrong.
  const LETTERS = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';

  class Wrong extends Error {}

  function b64(buf) {
    const b = new Uint8Array(buf);
    let s = '';
    for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
    return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }
  function unb64(t) {
    let s = String(t).replace(/-/g, '+').replace(/_/g, '/');
    while (s.length % 4) s += '=';
    const raw = atob(s), out = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
    return out;
  }
  const random = (n) => crypto.getRandomValues(new Uint8Array(n));
  function join(a, b) {
    const out = new Uint8Array(a.length + b.length);
    out.set(a, 0); out.set(b, a.length);
    return out;
  }

  /** `bits` of key from `secret`, for one purpose only, said in `info`. */
  async function stretch(secret, salt, info, bits) {
    const k = await subtle.importKey('raw', secret, 'HKDF', false, ['deriveBits']);
    return new Uint8Array(await subtle.deriveBits(
      { name: 'HKDF', hash: 'SHA-256', salt: salt, info: text.encode('rouh dream journal: ' + info) }, k, bits || 256));
  }
  const aes = (raw, use) => subtle.importKey('raw', raw, 'AES-GCM', false, [use]);

  /* ---- the journal ---- */

  async function born() {
    const pair = await subtle.generateKey(CURVE, true, ['deriveBits']);
    return { raw: new Uint8Array(await subtle.exportKey('pkcs8', pair.privateKey)),
             pub: b64(await subtle.exportKey('raw', pair.publicKey)) };
  }

  async function proofOf(raw) { return b64(await stretch(raw, new Uint8Array(32), 'proof')); }
  async function proofHash(proof) { return b64(await subtle.digest('SHA-256', text.encode(proof))); }

  /** The private half, ready to read with: kept where no script can take it out again. */
  async function open(raw, pub) {
    const jwk = await subtle.exportKey('jwk', await subtle.importKey('pkcs8', raw, CURVE, true, ['deriveBits']));
    // The public half Rouh says is this journal's must be this private half's own.
    const own = join(new Uint8Array([4]), join(unb64(jwk.x), unb64(jwk.y)));
    if (b64(own) !== pub) throw new Wrong('This is not the lock this journal was made with.');
    return { key: await subtle.importKey('pkcs8', raw, CURVE, false, ['deriveBits']), pub: pub, proof: await proofOf(raw) };
  }

  /* ---- a dream ---- */

  async function dreamKey(priv, theirs, eph, pub, use) {
    const their = await subtle.importKey('raw', theirs, CURVE, false, []);
    const shared = new Uint8Array(await subtle.deriveBits({ name: 'ECDH', public: their }, priv, 256));
    return aes(await stretch(shared, join(eph, pub), 'dream'), use);
  }

  /** `what` (words, or something JSON says) sealed for whoever opens the journal, and bound to `uid`: the dream's id,
      with the name of the part after it for anything a dream has. `seal` in `rouh/dream_stories.py` does the same. */
  async function seal(pub, uid, what) {
    const to = unb64(pub);
    const pair = await subtle.generateKey(CURVE, true, ['deriveBits']);
    const eph = new Uint8Array(await subtle.exportKey('raw', pair.publicKey));
    const body = text.encode(typeof what === 'string' ? what : JSON.stringify(Object.assign({ v: 1 }, what)));
    const padded = new Uint8Array(Math.ceil((body.length + 1) / BLOCK) * BLOCK).fill(32);   // spaces: JSON does not mind them
    padded.set(body, 0);
    const iv = random(12);
    const key = await dreamKey(pair.privateKey, to, eph, to, 'encrypt');
    const ct = await subtle.encrypt({ name: 'AES-GCM', iv: iv, additionalData: text.encode('dream ' + uid) }, key, padded);
    return '1.' + b64(eph) + '.' + b64(iv) + '.' + b64(ct);
  }

  async function unsealText(journal, uid, sealed) {
    const part = String(sealed).split('.');
    if (part.length !== 4 || part[0] !== '1') throw new Wrong('A dream sealed in a way this page does not know.');
    const eph = unb64(part[1]);
    const key = await dreamKey(journal.key, eph, eph, unb64(journal.pub), 'decrypt');
    const got = await subtle.decrypt({ name: 'AES-GCM', iv: unb64(part[2]), additionalData: text.encode('dream ' + uid) },
      key, unb64(part[3]));
    return read.decode(got);
  }
  const unseal = async (journal, uid, sealed) => JSON.parse(await unsealText(journal, uid, sealed));

  /* ---- the ways in ---- */

  // The same words typed on a Mac and on a PC are the same bytes.
  const plain = (words) => text.encode(String(words).normalize('NFKC').trim());

  async function wrapKey(kind, secret, how) {
    if (kind === 'passphrase') {
      const k = await subtle.importKey('raw', plain(secret), 'PBKDF2', false, ['deriveBits']);
      return new Uint8Array(await subtle.deriveBits(
        { name: 'PBKDF2', hash: 'SHA-256', salt: unb64(how.salt), iterations: how.rounds }, k, 256));
    }
    return stretch(secret, unb64(how.salt), kind);
  }

  /** `raw` wrapped for one way in: the envelope Rouh keeps. It can open only the spare's (`account`). */
  async function wrap(kind, secret, raw, pub) {
    const how = { v: 1, salt: b64(random(16)) };
    const iv = random(12);
    how.iv = b64(iv);
    how.ct = b64(await subtle.encrypt({ name: 'AES-GCM', iv: iv, additionalData: text.encode(kind + ' ' + pub) },
      await aes(await wrapKey(kind, secret, how), 'encrypt'), raw));
    return JSON.stringify(how);
  }

  /** The private half out of an envelope, or null when the secret is not the one it was wrapped with. */
  async function unwrap(kind, secret, envelope, pub) {
    const how = JSON.parse(envelope);
    if (kind === 'passphrase' && !(how.rounds >= 100000 && how.rounds <= 20000000)) throw new Wrong('This lock is not one this page made.');
    const key = await aes(await wrapKey(kind, secret, how), 'decrypt');
    try {
      return new Uint8Array(await subtle.decrypt(
        { name: 'AES-GCM', iv: unb64(how.iv), additionalData: text.encode(kind + ' ' + pub) }, key, unb64(how.ct)));
    } catch (e) { return null; }
  }

  /* ---- the PIN, or a passphrase, whose envelope Rouh holds back ---- */

  /** What the words give with this way's salt: the check Rouh asks for, and the key that never leaves here. */
  async function held(words, how) {
    if (!(how.rounds >= 100000 && how.rounds <= 20000000)) throw new Wrong('This lock is not one this page made.');
    const base = await wrapKey('passphrase', words, how), salt = unb64(how.salt);
    return { check: b64(await stretch(base, salt, 'pin check')), key: await stretch(base, salt, 'pin key') };
  }
  /** `raw` wrapped for a PIN: the envelope, and the check it is given back for. */
  async function wrapHeld(words, raw, pub) {
    const how = { v: 2, salt: b64(random(16)), rounds: ROUNDS }, iv = random(12), h = await held(words, how);
    how.iv = b64(iv);
    how.ct = b64(await subtle.encrypt({ name: 'AES-GCM', iv: iv, additionalData: text.encode('pin ' + pub) }, await aes(h.key, 'encrypt'), raw));
    return { kind: 'passphrase', envelope: JSON.stringify(how), check: h.check, pin: allDigits(words) };
  }
  async function unwrapHeld(key, envelope, pub) {
    const how = JSON.parse(envelope);
    return new Uint8Array(await subtle.decrypt({ name: 'AES-GCM', iv: unb64(how.iv), additionalData: text.encode('pin ' + pub) },
      await aes(key, 'decrypt'), unb64(how.ct)));
  }
  const allDigits = (words) => /^[0-9]+$/.test(String(words).normalize('NFKC').trim());

  /** The passkey a person signs in to Rouh with, used now to show who they are (`back_prove`): it opens nothing here. */
  async function signIn(q) {
    const cred = await navigator.credentials.get({ publicKey: { challenge: unb64(q.challenge), rpId: q.rp, timeout: 120000, userVerification: 'required',
      allowCredentials: q.ids.map((id) => ({ type: 'public-key', id: unb64(id) })) } });
    const r = cred.response;
    return { id: b64(cred.rawId), clientDataJSON: b64(r.clientDataJSON), authenticatorData: b64(r.authenticatorData), signature: b64(r.signature) };
  }

  /* ---- the recovery key of a journal from before the way back in: 128 random bits and 12 to check it by, as 7 groups of 4 letters ---- */

  async function checkOf(raw) {
    const d = new Uint8Array(await subtle.digest('SHA-256', raw));
    return (d[0] << 4) | (d[1] >> 4);
  }
  /** What was typed, as the key's bytes. Said plainly when a letter is wrong, before anything is tried with it. */
  async function readRecoveryKey(said) {
    const s = String(said).toUpperCase().replace(/[\s\-–—.]/g, '').replace(/O/g, '0').replace(/[IL]/g, '1');
    if (s.length !== 28) throw new Wrong('A recovery key has 28 letters and numbers. This has ' + s.length + '.');
    let n = 0n;
    for (const c of s) {
      const at = LETTERS.indexOf(c);
      if (at < 0) throw new Wrong('“' + c + '” is never in a recovery key. Look at that letter again.');
      n = (n << 5n) | BigInt(at);
    }
    const check = Number(n & 4095n);
    n >>= 12n;
    const raw = new Uint8Array(16);
    for (let i = 15; i >= 0; i--) { raw[i] = Number(n & 255n); n >>= 8n; }
    if (n !== 0n || check !== await checkOf(raw)) throw new Wrong('One letter of it is not right. Compare it with your copy.');
    return raw;
  }

  /* ---- passkeys ---- */

  class NoSecret extends Error {}

  function secretFrom(cred) {
    const got = cred.getClientExtensionResults ? cred.getClientExtensionResults() : {};
    const first = got && got.prf && got.prf.results && got.prf.results.first;
    return first ? new Uint8Array(first) : null;
  }

  /** The secret of whichever of `ways` this device holds, after it has checked the person. */
  async function askPasskey(ways) {
    const cred = await navigator.credentials.get({ publicKey: {
      challenge: random(32), rpId: location.hostname, userVerification: 'required', timeout: 120000,
      allowCredentials: ways.map((w) => ({ type: 'public-key', id: unb64(w.credential),
        transports: w.transports && w.transports.length ? w.transports : undefined })),
      extensions: { prf: { eval: { first: PRF_SALT } } } } });
    const secret = secretFrom(cred);
    if (!secret) throw new NoSecret('This device opened its passkey but cannot open a journal with it.');
    return { credential: b64(cred.rawId), secret: secret };
  }

  /** A new passkey for this device. `secret` is null when it is only given the first time it is used. */
  async function makePasskey(name, have) {
    const cred = await navigator.credentials.create({ publicKey: {
      challenge: random(32), rp: { id: location.hostname, name: 'Rouh' },
      // An id of its own each time: with the sign-in's, it would replace the passkey that signs the person in.
      user: { id: random(32), name: name, displayName: name },
      pubKeyCredParams: [{ type: 'public-key', alg: -7 }, { type: 'public-key', alg: -8 }, { type: 'public-key', alg: -257 }],
      timeout: 120000, attestation: 'none',
      authenticatorSelection: { authenticatorAttachment: 'platform', residentKey: 'preferred', userVerification: 'required' },
      excludeCredentials: have.map((w) => ({ type: 'public-key', id: unb64(w.credential) })),
      extensions: { prf: { eval: { first: PRF_SALT } } } } });
    const ext = cred.getClientExtensionResults ? cred.getClientExtensionResults() : {};
    const secret = secretFrom(cred);
    const r = cred.response;
    let synced = false;
    try { synced = !!(new Uint8Array(r.getAuthenticatorData())[32] & 0x10); } catch (e) { /* an older browser does not say */ }
    let transports = [];
    try { transports = r.getTransports(); } catch (e) { /* nor this */ }
    if (!secret && ext.prf && ext.prf.enabled === false) {
      forgetPasskey(b64(cred.rawId));
      throw new NoSecret('This device made a passkey but cannot open a journal with it.');
    }
    return { credential: b64(cred.rawId), transports: transports, synced: synced, secret: secret };
  }

  /** Tell the device's own keychain a passkey opens nothing any more. Only some browsers listen. */
  function forgetPasskey(credential) {
    try {
      const P = /** @type {any} */ (window.PublicKeyCredential);
      if (P && P.signalUnknownCredential) {
        P.signalUnknownCredential({ rpId: location.hostname, credentialId: credential }).catch(() => {});
      }
    } catch (e) { /* it stays in the keychain, opening nothing */ }
  }

  /* ---- Touch ID in Rouh for Mac: the app's own key (`TouchKey.swift` in rouh-mac), kept as a passkey is ---- */

  //: Says in a way's `transports` that the Mac app holds it, so no browser is ever asked for it.
  const MAC = 'rouh-mac';
  const MAC_WORDS = {
    'no-finger': 'This Mac has no fingerprint yet. Add one in System Settings, Touch ID & Password.',
    'too-many': 'Too many tries. Unlock this Mac with its password first, then Touch ID works again.',
    'not-here': 'Touch ID cannot be used right now. Is the Mac’s lid closed?',
    gone: 'Touch ID no longer opens it, because the fingerprints on this Mac changed. Set it up again in the journal’s Settings.'
  };
  async function mac(ask) {
    const got = await /** @type {any} */ (window).rouhTouchKey(ask);
    if (got && got.ok) return got;
    const e = new Error((got && MAC_WORDS[got.why]) || 'Touch ID did not answer. Try again.');
    if (got && got.why === 'cancelled') e.name = 'NotAllowedError';
    if (got && got.why === 'gone') e.name = 'KeyGone';
    throw e;
  }
  /** What Touch ID can do here: null in a browser, in the phone's app and in an older Rouh for Mac. */
  async function macState() {
    if (!(/** @type {any} */ (window).rouhTouchKey)) return null;
    try { return await mac({ ask: 'state' }); } catch (e) { return null; }
  }
  /** The same two answers as `askPasskey` and `makePasskey`, from the app. */
  async function askMac(ways) {
    const got = await mac({ ask: 'open', ids: ways.map((w) => w.credential) });
    return { credential: got.id, secret: unb64(got.secret) };
  }
  async function makeMac() {
    const got = await mac({ ask: 'make' });
    return { credential: got.id, transports: [MAC], synced: false, secret: unb64(got.secret) };
  }
  const forgetMac = (credential) => { mac({ ask: 'forget', ids: [credential] }).catch(() => {}); };

  window.RouhDreamLock = { able: !!subtle, signIn, Wrong, NoSecret, b64, unb64, random, born, proofOf, proofHash, open, seal, unseal, unsealText,
    wrap, unwrap, held, wrapHeld, unwrapHeld, allDigits, readRecoveryKey, askPasskey, makePasskey, forgetPasskey,
    MAC, macState, askMac, makeMac, forgetMac };
})();
