# Journeys: the wall's live view (Petar's five points are the spine)

Tier: full (a new layout of a screen: its structure changes). Each journey starts with Petar in the room, looking at the wall, the live view on.

1. **"Does it hear my voice at all, or only sound, or nothing?"** (most frequent). He says something to the robot. Question: is the microphone getting a voice? Data: the robot's own speech model on each 80 ms of sound (quiet / sound / voice), the level against the room. Action: none, look. Target: 0 presses, on the wall within 0.5 s of speaking, in his own turn on the right (the microphone with its bars and the word Voice / Sound / Quiet), and in the status's Sound row.
2. **"What exactly is going on right now?"** (most frequent). Question: asleep, listening, updating, executing, mic for the wake word or for a question, answering? Data: the robot's mode, its ears, Rouh's flags. Target: 0 presses, every state visible at once, top left, a 2 s glance; one-of groups light exactly one.
3. **"Is it transcribing, and what came out?"** Data: Rouh's speech to text, words as they come and the final words, and how long they took. Target: 0 presses, words on the wall within 0.5 s of Rouh having them, the final words marked "heard" with "words back +0.3 s".
4. **"Is it thinking, which tool is it running, is it answering in text and in voice?"** Data: Rouh's state, each tool call start and end, the answer's words as they come, its voice going out. Target: 0 presses, each step as a row under Rouh with its time, live; lamps Thinking / Running tool (with its name) / Writing / Voice out.
5. **"Where did this question get lost?"** Data: the turn's steps and times; the robot's own moments (wake taken or dropped, question ended, went to sleep). Target: the cause readable within 5 s of it happening, without scrolling (e.g. "Robot took Rouh's idle as no words and went to sleep" in amber, and a status warning while it lasts).
6. **"Follow several turns."** Target: the chat scrolls by itself, newest at the bottom, older ones fading off the top; 0 presses.
7. **"Show / hide the orb; live view on / off."** He says it to Rouh (robot or chat). Target: one sentence, the wall changes within 2 s; the resting wall comes back as it was when the live view is off.

## Small change, step 200-10: a steady sound reading (29 November 2026)

Petar, 11:53: "currently it is very very quiet ... room stays steady at around 67-70 number. what unit is that? 67-70 of how much? ... the level jumps regularly from 80 to 150 sometimes to 300 without anyone doing anything. the white bar is constantly jiggling between 30 and 70%. The quiet and sound pills constantly switch between themselves."

Touches journey 1 and journey 2 (the Sound row). Tier: small (the row keeps its place, lamps and meter; only the meter's scale, a mark on it and its words change).

- **1a. "Is the room quiet right now?"** Question: is the robot hearing nothing, and does the wall agree with the room? Data: the robot's 0.2 s level (not one 20 ms moment), the room, the line where "sound" begins. Target: 0 presses, a 2 s glance: in a silent room the Quiet lamp stays lit and the bar stays nearly empty (it starts at the room), no flicker.
- **1b. "How loud is that, of how much?"** Target: the numbers say what they are out of ("(of 32,767)"), and the bar has a mark where Sound begins, so a level under the mark reads as quiet without arithmetic.
- Must keep (touched): every lamp of the Sound row always shown, one lit; the level and room numbers; Voice in the accent colour.
