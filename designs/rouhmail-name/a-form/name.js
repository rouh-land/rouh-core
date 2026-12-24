/* The name before @rouhmail.com, which the owner picks, once and for good (Petar, 24 December 2026: "let
   people register names they like", "No changing ever for now", and later that day "Some suggestions" in a
   table: Rouh's nickname, the name in the web address, its first and its last, each free or not).
   rouh.land says whether a name is free, as it is typed and for each suggestion, and gives the address to
   whoever asks first, once the button, which names it whole, is pressed. Only what is in the box is ever
   made: a suggestion, or Rouh's own full name for whoever has nothing in mind, goes into it first. looks: what rouh.land said of each suggested name, by name. */
var RNAME = { seq: 0, timer: 0, look: null, taking: false, made: false, looks: {}, asked: '', away: '' };
var RNAME_AWAY = 'The check is unavailable. ';

// An address that has to break breaks before its @, never inside a word.
function rnameShow(el, address) {
  var at = address.indexOf('@');
  el.textContent = at > 0 ? address.slice(0, at) : address;
  if (at > 0) { el.appendChild(document.createElement('wbr')); el.appendChild(document.createTextNode(address.slice(at))); }
}

function rnameDraw() {
  var choose = (RMAIL.data || {}).state === 'choose';
  $('rmailName').hidden = !choose;
  if (!choose) return;
  $('rmailNameIn').style.setProperty('--typed', String($('rmailNameIn').value.length || 10));
  // Past this a phone's box puts @rouhmail.com under the name (app.css).
  $('rmailNameIn').parentElement.classList.toggle('long', $('rmailNameIn').value.length > 20);
  var typed = !!$('rmailNameIn').value.trim();
  var look = RNAME.look;
  var free = !!look && look.state === 'free';
  var away = typed ? !!look && look.state === 'trouble' : !!RNAME.away;
  rnameDrawSuggest();
  var own = RNAME.looks[(RMAIL.data || {}).own_name];
  $('rmailNameOwn').hidden = typed || !own || own.state !== 'free';
  if (own) $('rmailNameOwn').textContent = 'Use Rouh\'s full name, ' + own.name;
  var how = $('rmailNameHow');
  how.className = 'rmail-name-how' + (free ? ' free' : away || (typed && look && look.state !== 'looking') ? ' no' : '');
  // The table's rows stand empty until rouh.land has answered: this line says once that they are being checked, or cannot be.
  how.textContent = away ? (typed ? look.why : RNAME.away)
    : !typed ? (RNAME.asked && !Object.keys(RNAME.looks).length ? 'Checking...'
      : $('rmailSuggestRows').querySelector('.rmail-use') ? 'Type a name, or press a suggestion to put it in this box.' : 'Type a name to see if it is free.')
      : !look || look.state === 'looking' ? 'Checking...'
        : free ? 'Free. Nobody has this address yet.'
          : 'Not free. ' + (/ is taken\.$/.test(look.why) ? 'Somebody has it.' : look.why);
  // Nothing can be made, so there is nothing to accept.
  $('rmailNameTerms').hidden = away;
  $('rmailNameAgain').hidden = !away;
  var take = $('rmailNameTake');
  if (RNAME.taking) take.textContent = 'Creating...';
  else if (free) rnameShow(take, 'Create ' + look.address);
  take.setAttribute('aria-disabled', String(RNAME.taking));
  // There only once there is an address to make.
  take.hidden = !free && !RNAME.taking;
  $('rmailNameIn').readOnly = RNAME.taking;
}

function rnameDrawSuggest() {
  var names = (RMAIL.data || {}).suggest || [];
  $('rmailSuggest').hidden = !names.length;
  var body = $('rmailSuggestRows');
  // Redrawn only when something in it changed, so a row being pressed is never taken from under the finger.
  var now = JSON.stringify([names, names.map(function (n) { return (RNAME.looks[n] || {}).state; }), !!RNAME.away, RNAME.taking]);
  if (body.dataset.now === now) return;
  body.dataset.now = now;
  body.textContent = '';
  names.forEach(function (name) {
    var look = RNAME.looks[name];
    var free = !!look && look.state === 'free';
    var tr = document.createElement('tr');
    var left = document.createElement('td');
    var right = document.createElement('td');
    var address = name + '@rouhmail.com';
    if (free) {
      var use = document.createElement('button');
      use.type = 'button';
      use.className = 'rmail-use';
      use.disabled = RNAME.taking;
      rnameShow(use, address);
      use.addEventListener('click', function () { rnameUse(name); });
      left.appendChild(use);
    } else rnameShow(left, address);
    right.textContent = free ? 'Free' : look ? 'Not free' : '';
    if (free) right.className = 'free';
    tr.appendChild(left);
    tr.appendChild(right);
    body.appendChild(tr);
  });
}

// A free suggestion goes into the box with what rouh.land said of it. Only the button makes the address, and
// rouh.land decides again then.
function rnameUse(name) {
  RNAME.seq++;
  clearTimeout(RNAME.timer);
  $('rmailNameIn').value = name;
  RNAME.look = RNAME.looks[name];
  rnameDraw();
  $('rmailNameIn').focus();
}

// How every suggestion stands, and Rouh's own full name, asked once for each set of names.
function rnameLooks(again) {
  var d = RMAIL.data || {};
  if (d.state !== 'choose') return;
  var names = (d.suggest || []).slice();
  if (d.own_name && names.indexOf(d.own_name) < 0) names.push(d.own_name);
  if (!names.length || (!again && RNAME.asked === names.join())) return;
  RNAME.asked = names.join();
  RNAME.away = '';
  RNAME.looks = {};
  rnameDraw();
  rmailPost('/api/settings/rouh-address/name/look', { names: names }).then(function (out) {
    if (!out) return;
    names.forEach(function (n, i) { RNAME.looks[n] = out.looks[i]; });
    rnameDraw();
  }).catch(function (err) {
    RNAME.away = RNAME_AWAY + err.message;
    rnameDraw();
  });
}

$('rmailNameOwn').addEventListener('click', function () { rnameUse(RMAIL.data.own_name); });

function rnameLook(wait) {
  var seq = ++RNAME.seq;
  clearTimeout(RNAME.timer);
  var name = $('rmailNameIn').value.trim();
  RNAME.look = name ? { state: 'looking' } : null;
  rnameDraw();
  if (!name) return;
  RNAME.timer = setTimeout(function () {
    rmailPost('/api/settings/rouh-address/name/look', { name: name }).then(function (out) {
      if (!out || seq !== RNAME.seq) return;
      rnameKeep(out);
    }).catch(function (err) {
      if (seq !== RNAME.seq) return;
      RNAME.look = { state: 'trouble', why: RNAME_AWAY + err.message };
      rnameDraw();
    });
  }, wait);
}

// What rouh.land last said of the name in the box, and of the same name in the table: they never disagree.
function rnameKeep(look) {
  RNAME.look = look;
  if (RNAME.looks[look.name]) RNAME.looks[look.name] = look;
  rnameDraw();
}

$('rmailNameIn').addEventListener('input', function () { rnameLook(350); });
$('rmailNameAgain').addEventListener('click', function () {
  $('rmailNameIn').focus();
  if (RNAME.away) rnameLooks(true);
  rnameLook(0);
});

// Enter, or Done on a phone's keyboard, only goes on to the button: an address is for good, so it takes a
// press on the words that say it whole.
$('rmailName').addEventListener('submit', function (e) {
  e.preventDefault();
  if (RNAME.look && RNAME.look.state === 'free') $('rmailNameTake').focus();
  else $('rmailNameIn').blur();
});

$('rmailNameTake').addEventListener('click', function () {
  var pick = RNAME.look;
  if (RNAME.taking || !pick || pick.state !== 'free') return;
  RNAME.taking = true;
  rnameDraw();
  rmailPost('/api/settings/rouh-address/name', { name: pick.name, terms: pick.terms }).then(function (out) {
    RNAME.taking = false;
    if (!out) return;
    if (out.state !== 'ready') { rnameKeep(out); return; }
    RMAIL.data = out.summary;
    RNAME.made = true;
    rmailDraw();
    $('rmailCopy').focus();
  }).catch(function (err) {
    RNAME.taking = false;
    RNAME.look = { state: 'trouble', why: 'The address was not created. ' + err.message };
    rnameDraw();
  });
});
