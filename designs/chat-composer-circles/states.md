# States

MUST
1. Idle, empty, not focused: one line, + left, microphone and wave right; nothing else drawn.
2. Focused, empty, at 390 px: two rows; Send is not drawn until there is something to send (the wave holds that spot), Fork hidden in an empty chat.
3. Typing a long message at 390 px in a chat with history: Fork and Send at the right end of the first control line; the tools wrap, never Send.
4. A turn running: Stop in Send's spot, idle box still shows Stop (a turn can be stopped without focusing).
5. Dictating: the microphone filled, the note "Dictating..." above the box, the box stays two rows.
6. Sound waiting for a press: the wave asks for the press.
7. No voice key: microphone and wave still drawn; a press opens the note that says what voice needs.
8. Voice replies off: the toggle under answers reads off, Chat Settings row reads off; on: both read on.
9. Light theme and dark theme.
10. Reading one answer aloud: its speaker turns into a stop square.

SHOULD
- An attachment chip waiting: the box stays expanded.
- A picture being asked for: the box stays expanded.
