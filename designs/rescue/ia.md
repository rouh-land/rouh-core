# Structure

One address, `/recover`. Its views, each a plain page with real forms:

- **Home**: headline (what is wrong), the row of versions, one filled button for this state, then the other things that can be done, each a line with its own button.
- **Sure?** for going back, updating and starting again: what will happen, how long, what happens to the data, the button, and Not now.
- **Going on**: what is being done now, follows by itself.
- **Problem report**: a box for your own words, then the exact text that is sent, Send.
- **Sign in**: email; then code or password.
- **Rouh is not running**: what every other address shows while Rouh is down; leads to `/recover` and opens Rouh by itself when it is back.
- **On the dead screen**: the message in Rouh's own page. Open the recovery page, Try again.

| Must keep | Where |
|---|---|
| Version, last update finished | Home, headline and row of versions |
| Go back, update, start again, report | Home; the one that fits the state is the filled button |
| Sign in | Every view when signed out |
| Data | Sure? of each action |
