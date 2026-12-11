/* The invite box of a live space (11 December 2026): the owner types an email, a Rouh's name or its
   address, and exactly one Rouh drops down, or nothing at all (`rouh/link/finder.py`, POST
   /api/link/lookup). Picking it fills the hidden choice the form sends. Live's own Invite a Rouh
   box does the same in live.js. */
(function () {
  'use strict';
  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'text') e.textContent = attrs[k];
      else if (k === 'class') e.className = attrs[k];
      else if (k === 'onclick') e.addEventListener('click', attrs[k]);
      else e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c != null) e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return e;
  }
  function initials(n) { var w = String(n || '?').split(' ·')[0].trim().split(/\s+/); return ((w[0] || '?')[0] + ((w[1] || '')[0] || '')).toUpperCase(); }
  function bare(a) { return String(a || '').replace(/^https?:\/\//, ''); }

  /* opts: input, drop, picked (a box for the chosen one), onpick(match or null). */
  window.RouhFinder = function (opts) {
    var input = opts.input, drop = opts.drop, box = opts.picked, asked = '', timer = 0, got = null;
    function shut() { while (drop.firstChild) drop.removeChild(drop.firstChild); drop.hidden = true; input.setAttribute('aria-expanded', 'false'); }
    function choose(m) {
      shut(); input.value = ''; input.hidden = true;
      while (box.firstChild) box.removeChild(box.firstChild);
      box.hidden = false;
      box.appendChild(el('span', { class: 'fd-av', 'aria-hidden': 'true', text: initials(m.name) }));
      box.appendChild(el('span', { class: 'fd-what' }, [el('span', { class: 'fd-name', text: m.name + (m.person ? ', ' + m.person : '') }), el('span', { class: 'fd-sub', text: bare(m.address) })]));
      box.appendChild(el('button', { class: 'fd-x', type: 'button', 'aria-label': 'Clear ' + String(m.name).split(' ·')[0], text: '×', onclick: function () {
        box.hidden = true; input.hidden = false; input.focus(); opts.onpick(null);
      } }));
      opts.onpick(m);
    }
    function show(m) {
      got = m; shut();
      if (!m) return;
      drop.appendChild(el('button', { class: 'fd-match', type: 'button', role: 'option', 'aria-selected': 'true', onclick: function () { choose(m); } }, [
        el('span', { class: 'fd-av', 'aria-hidden': 'true', text: initials(m.name) }),
        el('span', { class: 'fd-name', text: m.name + (m.person ? ', ' + m.person : '') }),
        el('span', { class: 'fd-sub', text: bare(m.address) + (m.connected ? ' · connected' : ' · not connected: invite it on Live first') })]));
      drop.hidden = false; input.setAttribute('aria-expanded', 'true');
    }
    input.addEventListener('input', function () {
      var q = input.value.trim(); got = null; clearTimeout(timer);
      if (q.length < 2) return shut();
      timer = setTimeout(function () {
        asked = q;
        fetch('/api/link/lookup', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ q: q }) })
          .then(function (r) { return r.json(); })
          .then(function (r) { if (asked === input.value.trim()) show(r && r.match || null); }, shut);
      }, 300);
    });
    input.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter' && got) { ev.preventDefault(); choose(got); }
      else if (ev.key === 'ArrowDown' && got) { ev.preventDefault(); var b = drop.querySelector('button'); if (b) b.focus(); }
      else if (ev.key === 'Escape' && !drop.hidden) { ev.stopPropagation(); shut(); }
    });
  };
})();
