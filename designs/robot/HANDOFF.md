# Handoff: the Robot page

- Journeys and targets: `journeys.md`. Structure: `ia.md`. States: `states.md`, each drawn in `a-<state>/`.
- In the code: `rouh/static/robotpage.js` and `.css`, at `/anatomy/robot` (Settings, Robot, between Money and Meta), the section `data-section="robot-setup"` in `rouh/templates/rouh/index.html`, `openRobot` in `rouh/static/app/runs.js`, `rouh/web/robotchat.py`.
- Data: GET `/api/robot` answers `robots` (name, chat, starter, waiting, online, last_used_at, file), `voice`, `here_only`, `address` (where a robot finds Rouh, when it is not the page's own address), `projector` (whether a projector screen is set up) and `chat` (the Robot chat there is, or ""). POST `/api/robot/chat` answers `chat`, or `setup` with no robot connected.
- Tokens: Rouh's own, `app.css`. Rouh has one theme, dark, so both colour schemes draw the same. Buttons, states, dialog and toast are the Devices page's (`dv-`).
- Dropped: the robot card on Devices, for a line that leads here.
- The control centre is explained and marked "Not available yet": its software is not part of Rouh.
- Settings' front says "No robot connected", dim, when there is none.
- Open: nobody has run the program on a real Raspberry Pi.
