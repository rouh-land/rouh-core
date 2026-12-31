# Structure

## The map, and the one way back from each screen

The list is the top. Every other screen has exactly one way back, one level up, and it is the same for the header, the phone's back gesture and the bottom bar's arrow, because all three are one road (`PARENT` in `dreamjournal.js`, `dreamAt` in `app/runs.js`).

```
Rouh (menu, a chat, the Guide, a link)
  0  My dreams                          no way back in its header: leaving is Rouh's menu and bottom bar
       1  Find                       -> My dreams
       1  Write a dream              -> My dreams      the words are kept, and wait there
            2  Choose a PIN          -> Write a dream  the first locked dream
       1  Kept (a locked dream)      -> My dreams
       1  A dream                    -> My dreams
            2  Edit                  -> The dream      what was typed is kept, and offered again
                 3  A picture, large -> Edit
            2  Explore               -> The dream      every answer is kept as it is sent
            2  Who reads it          -> The dream      before exploring a locked one
            2  Choose a PIN          -> The dream      locking it for the first time
       1  Settings                   -> My dreams
            2  Remove a way in       -> Settings
            2  Choose a new PIN      -> Settings
            2  Face or finger        -> Settings
       1  Open the locked ones       -> My dreams
            2  Forgot the PIN        -> Open the locked ones
                 3  Every way lost   -> Forgot the PIN
```

- Arriving on any of them from outside begins at My dreams, with Rouh's own history behind it: back from the list goes to the screen he came from (the chat, the Guide), and never through the journal's inner screens a second time.
- Escape on a computer is the same step up. On the list it leaves the journal.
- Rouh's own "back to the screen before" and its cross are not shown over the journal.

## One header, one foot

- **Header**, one row in the page: the way back, named after where it goes, and on the list Find and Settings. The screen's name is said once, by its own title.
- **Foot**, one row that stays: the things to do here. On a phone Rouh's round menu button has the left end of it, so it stands on nothing. The list: Write a dream. Writing: Say it, Save. A dream: Edit, Lock, and "..." with Delete. Edit: Done, and Save and Cancel once something is typed. Exploring: the answer.
- The "today" sum and the "?" beside the menu button are not shown while the journal is.

## The screens

- **My dreams.** The land (moon, stars, title, how many), then the newest dream large with its first lines, then the others, by the day they were dreamt.
- **Write a dream.** A dim bedside, the question, the day (and Set to today when it is another), PIN lock, a title, the box. Nothing but the words is needed.
- **A dream.** Picture to every edge, the night (date and its moon), title, story, then the next chapter: a door in the dark, or the conclusion on paper.
- **Edit.** Title, day, words; then the picture: every version side by side, each with one press to use it, and "What should change?" with Start from scratch. He goes on writing while it draws.
- **A picture, large.** One version to every edge, what he asked for, the ones before and after it, Use this one, Delete.
- **Kept, locks, who reads it, settings, erasing, no answer.** One painting and one thing to do. On a wide screen the painting has the left half.
- **Exploring.** Two chairs and a lamp at the start; the question of now is large, earlier ones are quiet, answers are on green.
