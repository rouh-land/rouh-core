// Stands in for Rouh's page and for rouh.land: DATA is all of it, with made-up names.
function $(id) { return document.getElementById(id); }
var AT = '@rouhmail.com';
var DATA = {
  taken: { robin: 1, anna: 1 },
  refused: { support: '“support” is not available in a name: it could be mistaken for the people who run this mail service.' }
};
var RMAIL = { data: { state: 'choose', address: '' } };
function rmailDraw() {
  var d = RMAIL.data;
  $('rmailState').hidden = d.state !== 'off' && !RNAME.made;
  $('rmailState').textContent = RNAME.made ? 'Ready. People can write to Rouh here now.' : "Rouh's own email addresses are not switched on yet. Once rouh.land switches them on, you pick Rouh's address here.";
  $('rmailReady').hidden = d.state !== 'ready';
  rnameShow($('rmailAddress'), d.address);
  rnameDraw();
}
$('rmailCopy').addEventListener('click', function () {
  navigator.clipboard.writeText(RMAIL.data.address).then(function () { $('rmailCopy').textContent = 'Copied'; setTimeout(function () { $('rmailCopy').textContent = 'Copy'; }, 2000); }).catch(function () {});
});
var gone = false;
function look(n) {
  if (location.hash === '#trouble') throw new Error('rouh.land could not be reached.');
  n = n.toLowerCase();
  if (DATA.refused[n]) return { state: 'refused', name: n, why: DATA.refused[n], others: [] };
  if (!/^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$/.test(n) || /\.\./.test(n) || n.length < 3 || n.length > 30) return { state: 'refused', name: n, why: 'A name is 3 to 30 letters, numbers, dots and dashes, and begins and ends with a letter or a number.', others: [] };
  if (DATA.taken[n]) return { state: 'taken', name: n, why: n + AT + ' is taken.', others: [n + '.home', 'write.' + n, 'ask.' + n].filter(function (x) { return x.split('.').length === new Set(x.split('.')).size; }) };
  return { state: 'free', name: n, address: n + AT, others: [] };
}
function rmailPost(url, body) {
  var n = body.name;
  return new Promise(function (ok, no) { setTimeout(function () {
    try {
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
  if (h === 'long') type('maximiliana.konstantinova.home');
  if (h === 'trouble') type('robin.home');
  if (h === 'off') RMAIL.data = { state: 'off', address: '' };
  if (h === 'ready') RMAIL.data = { state: 'ready', address: 'robin.home' + AT };
  if (h === 'ready-long') RMAIL.data = { state: 'ready', address: 'maximiliana.konstantinova.home' + AT };
  rmailDraw();
}
