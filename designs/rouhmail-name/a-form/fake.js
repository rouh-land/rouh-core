// Stands in for Rouh's page and for rouh.land: DATA is all of it, with made-up names.
function $(id) { return document.getElementById(id); }
var AT = '@rouhmail.com';
var DATA = {
  taken: { robin: 1, anna: 1 },
  refused: { support: '“support” is not available in a name: it could be mistaken for an official address.' },
  // Rouh's nickname, the name in the web address, its first name and its last.
  suggest: ['pip', 'anna', 'quiet', 'ember'],
  own_name: 'quiet.ember'
};
var RMAIL = { data: { state: 'choose', address: '', suggest: DATA.suggest, own_name: DATA.own_name } };
function rmailDraw() {
  var d = RMAIL.data;
  $('rmailState').hidden = d.state !== 'off' && !RNAME.made;
  $('rmailState').textContent = RNAME.made ? 'Ready. People can write to Rouh here now.' : "Rouh's own email addresses are not switched on yet. Once rouh.land switches them on, you pick Rouh's address here.";
  $('rmailReady').hidden = d.state !== 'ready';
  rnameShow($('rmailAddress'), d.address);
  rnameDraw();
  rnameLooks();
}
$('rmailCopy').addEventListener('click', function () {
  navigator.clipboard.writeText(RMAIL.data.address).then(function () { $('rmailCopy').textContent = 'Copied'; setTimeout(function () { $('rmailCopy').textContent = 'Copy'; }, 2000); }).catch(function () {});
});
var gone = false;
function look(n) {
  if (location.hash.indexOf('#trouble') === 0) throw new Error('rouh.land could not be reached.');
  n = n.toLowerCase();
  if (DATA.refused[n]) return { state: 'refused', name: n, why: DATA.refused[n] };
  if (!/^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$/.test(n) || /\.\./.test(n) || n.length < 3 || n.length > 30) return { state: 'refused', name: n, why: 'A name is 3 to 30 letters, numbers, dots and dashes, and begins and ends with a letter or a number.' };
  if (DATA.taken[n]) return { state: 'taken', name: n, why: n + AT + ' is taken.' };
  return { state: 'free', name: n, address: n + AT };
}
function rmailPost(url, body) {
  var n = body.name;
  return new Promise(function (ok, no) { setTimeout(function () {
    try {
      if (body.names) return location.hash === '#checking' ? 0 : ok({ looks: body.names.map(look) });
      if (/look$/.test(url)) return ok(look(n));
      if (gone) { gone = false; DATA.taken[n] = 1; var g = look(n); g.why = 'Somebody took ' + n + AT + ' just now.'; return ok(g); }
      ok({ state: 'ready', summary: { state: 'ready', address: n + AT } });
    } catch (e) { no(e); }
  }, 120); });
}
function start() {
  var h = location.hash.slice(1), type = function (v) { $('rmailNameIn').value = v; rnameLook(0); };
  if (h === 'free') type('robin.home');
  if (h === 'taken') type('robin');
  if (h === 'refused') type('support');
  if (h === 'gone') { gone = true; type('robin.home'); setTimeout(function () { $('rmailNameTake').click(); }, 300); }
  if (h === 'making') { type('robin.home'); setTimeout(function () { rmailPost = function () { return new Promise(function () {}); }; $('rmailNameTake').click(); }, 300); }
  if (h === 'long') type('maximiliana.konstantinova.home');
  if (h === 'trouble-typed') type('robin.home');
  if (h === 'pressed') setTimeout(function () { document.querySelector('.rmail-use').click(); }, 300);
  if (h === 'none-free') { DATA.suggest.concat(DATA.own_name).forEach(function (n) { DATA.taken[n] = 1; }); }
  if (h === 'long-names') { RMAIL.data.suggest = ['maximilianakonstantinovahome12', 'robin-konstantinova', 'incandescent', 'thunderstorm']; RMAIL.data.own_name = 'incandescent.thunderstorm'; }
  if (h === 'none') { RMAIL.data.suggest = []; RMAIL.data.own_name = ''; }
  if (h === 'off') RMAIL.data = { state: 'off', address: '' };
  if (h === 'ready') RMAIL.data = { state: 'ready', address: 'robin.home' + AT };
  if (h === 'ready-long') RMAIL.data = { state: 'ready', address: 'maximiliana.konstantinova.home' + AT };
  rmailDraw();
}
