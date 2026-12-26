# Handoff: the Robot page

- Journeys and targets: `journeys.md`. Structure: `ia.md`. States: `states.md`, each drawn in `a-<state>/`.
- In the code: `rouh/static/robotpage.js` and `.css`, the section `data-section="robot"` in `rouh/templates/rouh/index.html`, `openRobot` in `rouh/static/app/runs.js`, `rouh/web/robotchat.py`.
- Data: GET `/api/robot` answers `robots` (name, chat, starter, waiting, online, last_used_at, file), `voice`, `here_only`, `address` (where a robot finds Rouh, when it is not the page's own address) and `chat` (the Robot chat there is, or ""). POST `/api/robot/chat` answers `chat`, or `setup` with no robot connected.
- Tokens: Rouh's own, `app.css`. Rouh has one theme, dark, so both colour schemes draw the same. Buttons, states, dialog and toast are the Devices page's (`dv-`).
- Dropped: the robot card on Devices, for a line that leads here.
- Open: nobody has run the program on a real Raspberry Pi.
