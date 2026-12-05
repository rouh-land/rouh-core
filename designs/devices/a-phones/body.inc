<div class="dv" id="dvPage">
  <header class="dv-head">
    <p class="dv-verdict" id="dvVerdict" aria-live="polite">Looking for your phones...</p>
    <button type="button" class="dv-primary" id="dvAddPhone">Add phone</button>
  </header>
  <p class="dv-said-bad" id="dvLoadSaid" role="alert" hidden></p>
  <section class="dv-pairing" id="dvPairing" aria-labelledby="dvPairTitle" hidden></section>
  <section class="dv-empty" id="dvEmpty" hidden>
    <h2>Rouh on your phone</h2>
    <p>Rouh Mobile shows this Rouh on your phone, brings its notifications to the lock screen, and lets you approve with Face ID or your fingerprint. The phone holds its own key, and you can remove it here at any time.</p>
    <p>Rouh Mobile is in testing and not in the App Store yet: ask the Rouh team for a TestFlight invite (iPhone) or the test build (Android).</p>
  </section>
  <section class="dv-phones" id="dvPhones" aria-labelledby="dvPhonesTitle" hidden>
    <h2 id="dvPhonesTitle">Your phones</h2>
    <div id="dvPhoneList" class="dv-phones"></div>
    <p class="dv-travel" id="dvTravel"></p>
  </section>
  <section class="dv-places" id="dvPlaces" aria-labelledby="dvPlacesTitle" hidden></section>
<div id="deviceExtras"></div>
<details class="dv-removed" id="dvRemoved" hidden>
    <summary id="dvRemovedCount">Removed</summary>
    <ul id="dvRemovedList"></ul>
  </details>
  <dialog class="dv-sheet" id="dvRemoveSheet" aria-labelledby="dvRemoveTitle">
    <h2 id="dvRemoveTitle">Remove this phone?</h2>
    <p>It loses access at its next request: Rouh on it signs out and its notifications stop. This can't be undone: to use it again, pair it again.</p>
    <div class="dv-sheet-actions">
      <button type="button" class="dv-secondary" id="dvRemoveCancel">Cancel</button>
      <button type="button" class="dv-primary" id="dvRemoveGo">Remove phone</button>
    </div>
  </dialog>
  <div class="dv-toast" id="dvToast" role="status" aria-live="polite" hidden></div>
</div>
