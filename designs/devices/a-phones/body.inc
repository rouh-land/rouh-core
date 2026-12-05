<main class="page">
  <a class="back" href="/">Back to Rouh</a>
  <header class="head">
    <h1>Devices</h1>
    <p class="verdict" id="verdict" aria-live="polite">Looking for your phones...</p>
    <button type="button" class="primary" id="addPhone">Add phone</button>
  </header>
  <p class="said-bad" id="loadSaid" role="alert" hidden></p>

  <section class="pairing" id="pairing" aria-labelledby="pairTitle" hidden></section>

  <section class="empty" id="empty" hidden>
    <h2>Rouh on your phone</h2>
    <p>Rouh Mobile shows this Rouh on your phone, brings its notifications to the lock screen, and lets you approve with Face ID or your fingerprint. The phone holds its own key, and you can remove it here at any time.</p>
    <p>Rouh Mobile is in testing and not in the App Store yet: ask the Rouh team for a TestFlight invite (iPhone) or the test build (Android).</p>
  </section>

  <section class="phones" id="phones" aria-labelledby="phonesTitle" hidden>
    <h2 id="phonesTitle">Your phones</h2>
    <div id="phoneList" class="phones"></div>
    <p class="travel" id="travel"></p>
  </section>

  <details class="removed" id="removed" hidden>
    <summary id="removedCount">Removed</summary>
    <ul id="removedList"></ul>
  </details>

  <dialog class="sheet" id="removeSheet" aria-labelledby="removeTitle">
    <h2 id="removeTitle">Remove this phone?</h2>
    <p>It loses access at its next request: Rouh on it signs out and its notifications stop. This can't be undone: to use it again, pair it again.</p>
    <div class="sheet-actions">
      <button type="button" class="secondary" id="removeCancel">Cancel</button>
      <button type="button" class="primary" id="removeGo">Remove phone</button>
    </div>
  </dialog>
  <div class="toast" id="toast" role="status" aria-live="polite" hidden></div>
</main>
