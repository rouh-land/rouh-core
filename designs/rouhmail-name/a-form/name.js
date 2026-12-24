/* The name before @rouhmail.com, which the owner picks, once and for good (Petar, 24 December 2026: "let
   people register names they like", then "Do not suggest birth names. Empty input. No changing ever for
   now. Easiest"). rouh.land says as it is typed whether a name is free, and gives the address to whoever
   asks first, once the button, which names it whole, is pressed. */
var RNAME = { seq: 0, timer: 0, look: null, taking: false, made: false };

// An address that has to break breaks before its @, never inside a word.
function rnameShow(el, address) {
  var at = address.indexOf('@');
  el.textContent = at > 0 ? address.slice(0, at) : address;
  if (at > 0) { el.appendChild(document.createElement('wbr')); el.appendChild(document.createTextNode(address.slice(at))); }
}

function rnameDraw() {
  $('rmailName').hidden = (RMAIL.data || {}).state !== 'choose';
  $('rmailNameIn').style.setProperty('--typed', String($('rmailNameIn').value.length || 10));
  // Past this a phone's box puts @rouhmail.com under the name (app.css).
  $('rmailNameIn').parentElement.classList.toggle('long', $('rmailNameIn').value.length > 20);
  var look = RNAME.look;
  var free = !!look && look.state === 'free';
  var no = !!look && !free && look.state !== 'looking';
  var how = $('rmailNameHow');
  how.className = 'rmail-name-how' + (free ? ' free' : no ? ' no' : '');
  how.textContent = !look ? '' : look.state === 'looking' ? 'Checking...' : free ? 'Nobody has this address yet.' : look.why;
  var others = (look && look.others) || [];
  var trouble = !!look && look.state === 'trouble';
  var row = $('rmailNameOthers');
  row.hidden = !others.length && !trouble;
  row.textContent = '';
  if (others.length) {
    var label = document.createElement('span');
    label.className = 'rmail-name-free';
    label.textContent = 'Free now:';
    row.appendChild(label);
  }
  if (trouble) {
    var again = document.createElement('button');
    again.type = 'button';
    again.className = 'ctl';
    again.id = 'rmailNameAgain';
    again.textContent = 'Try again';
    again.addEventListener('click', function () { $('rmailNameIn').focus(); rnameLook(0); });
    row.appendChild(again);
  }
  others.forEach(function (name) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'ctl rmail-name-other';
    b.textContent = name;
    b.addEventListener('click', function () {
      $('rmailNameIn').value = name;
      rnameLook(0);
      $('rmailNameIn').focus();
    });
    row.appendChild(b);
  });
  var take = $('rmailNameTake');
  if (RNAME.taking) take.textContent = 'Creating...';
  else if (free) rnameShow(take, 'Create ' + look.address);
  else take.textContent = 'Create this address';
  take.setAttribute('aria-disabled', String(RNAME.taking || !free));
  // Nothing to press while the line above says why, or offers other names.
  take.hidden = no;
  $('rmailNameIn').readOnly = RNAME.taking;
}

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
      RNAME.look = out;
      rnameDraw();
    }).catch(function (err) {
      if (seq !== RNAME.seq) return;
      RNAME.look = { state: 'trouble', why: err.message };
      rnameDraw();
    });
  }, wait);
}

$('rmailNameIn').addEventListener('input', function () { rnameLook(350); });

// Enter, or Done on a phone's keyboard, only goes on to the button: an address is for good, so it takes a
// press on the words that say it whole.
$('rmailName').addEventListener('submit', function (e) {
  e.preventDefault();
  if (RNAME.look && RNAME.look.state === 'free') $('rmailNameTake').focus();
  else $('rmailNameIn').blur();
});

$('rmailNameTake').addEventListener('click', function () {
  if (RNAME.taking || !RNAME.look || RNAME.look.state !== 'free') return;
  RNAME.taking = true;
  rnameDraw();
  rmailPost('/api/settings/rouh-address/name', { name: RNAME.look.name }).then(function (out) {
    RNAME.taking = false;
    if (!out) return;
    if (out.state !== 'ready') { RNAME.look = out; rnameDraw(); return; }
    RMAIL.data = out.summary;
    RNAME.made = true;
    rmailDraw();
    $('rmailCopy').focus();
  }).catch(function (err) {
    RNAME.taking = false;
    RNAME.look = { state: 'trouble', why: err.message };
    rnameDraw();
  });
});
