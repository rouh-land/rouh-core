# The phone's edges

On an iPhone, Rouh's page is shown edge to edge: in Safari with `viewport-fit=cover`, and in the iPhone app (rouh-mobile, whose web view adds no inset of its own).
So the status bar and the Dynamic Island, the home indicator and, lying sideways, the notch's sides are over the page, and anything pressable that is fixed to an edge has to step in by the safe area itself (`--sa-t`, `--sa-r`, `--sa-b`, `--sa-l` in `rouh/static/app.css`, which are `env(safe-area-inset-*)`).
Petar, 5 December 2026 (task 218): "buttons on the native app are covered and I can't press them. We have to consider all such situations and screens on the native app."

Three checks, for whoever changes a screen a phone shows.

1. **`check.py`**: Rouh's own screens in Chromium at iPhone size (393 x 852, and 852 x 393 sideways), with the iPhone's safe area emulated: the main page, the menu, the open orb with its settings and costs (its controls tapped with a finger), the keyboard up, about 36 pages and 22 dialogs, and sign-in. A control is a fault when it reaches under an edge and no scroller can carry it out, or when something small floats over it.
   ```bash
   ./e2e.sh serve      # prints the address
   .venv-e2e/bin/python tools/design/safearea/check.py http://127.0.0.1:<port> alex correct-horse-battery-staple-42 .one/tmp/edges
   ```
2. **`app_screens.py`**: the iPhone app's own screens (pairing, settings, the request sheets), from a checkout of rouh-mobile's `www`.
3. **On a real iPhone's web view**: rouh-mobile's `.github/workflows/safearea.yml` builds the app for the iPhone simulator, with Xcode 16 and Xcode 26, and loads a page as the app's own, saying what the web view reports for the edges and where the open orb's controls are. It showed on 6 December 2026 that the app's web view does report the edges (62 px at the top, 34 at the foot on an iPhone 16 and 17 Pro) and that the live stylesheet puts the orb's controls at 70 px.

What a real phone sees is in the event log: on a touch screen the page sends `ui.edges` (`rouh/events.py`) once for each way the screen is shown, with the safe area the browser reports, whether it is the iPhone app, and the controls under an edge.
