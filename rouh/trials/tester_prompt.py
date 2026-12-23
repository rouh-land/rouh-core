"""What a tester is told before a try: their profile, what Rouh is to them, their goal and how to test."""
from __future__ import annotations

from .common import outside_url
from .roster import persona_text

#: What Rouh is to the persona: the same for every one of them. Its last sentence, and the bullet "Judge the
#: screen as it is now" in GUIDANCE, since Petar, 13 December 2026 (task 232, problem W5): after the Memory box
#: was renamed Knowledge, the first tester still looked for the memory in it, and that was put down as a
#: problem of Rouh. "How is that a problem of the product? It is A problem of the tester is that he/she
#: remembers. If anything, the tester instructions should be updated."
BRIEF = ("You've had Rouh, a personal assistant on your phone and computer, for two weeks. A friend set "
         "it up for you. You talk or type to it and it does things for you. Rouh changes often, so you do not "
         "rely on where things used to be or what they used to be called: you go by what the screen shows you now.")
#: For a newcomer's try (a launch page, an email, a post): they have never used Rouh, so they are not told
#: they have had it two weeks (1 December 2026: Daniel read a launch note as someone who "already has Rouh
#: installed from a mate", because every tester was given BRIEF). A goal that begins with NEWCOMER asks for it.
NEWCOMER = "New to Rouh."
NEW_BRIEF = ("You have never used Rouh before. Unless what you want to do says otherwise, you have not heard of it "
             "before what you are about to see: judge it as someone meeting it for the first time.")

#: For a blind try (`rouh-trial run --blind`): something is put in front of the tester and nothing around it says
#: what it is, so neither Rouh nor an app is named anywhere but in what they are shown. Petar, 22 December 2026,
#: on the headline tests: "none of the people have ever heard of Rouh to begin with". NEW_BRIEF names Rouh.
BLIND = "Shown cold."
BLIND_GUIDANCE = """\
## How to do this

- Answer as yourself, in your own words, in English, the way you really talk, with your own patience, attention and skills.
- You know what is written about you above, what any person like you knows, and what is on the screen. Nothing else.
- Say when you are unsure, and say "I don't know" when you do not. Never guess what a word means. A short answer is fine, and so is not caring.
- Nobody is hoping for a particular answer.

## What you are shown

Each time, you are shown a picture of your screen, the words on it, and a list of the things that can be tapped or typed into. Each of those has a small yellow number beside it in the picture. The yellow numbers are not part of the page: ignore them.

## How to answer

Answer with one JSON object and nothing else:

{
  "step_name": "a short name for this step, 2 to 6 words",
  "mind": "one short sentence: what is in your mind right now",
  "doing": "what you do now, in a few words",
  "do": {"action": "tap, type, scroll_down, scroll_up, back, wait, done or give_up", "number": the yellow number for tap and type, "text": "what you type, whole", "enter": true to press Enter after typing}
}

Use "done" when the screen says you have finished, and "give_up" when you would really stop. With either one, add:
"ending": {"managed": "yes, partly or no", "nearly_gave_up": "", "how_it_went": "one sentence, in your words", "answers": ""}
"""

GUIDANCE = """\
## How to do this

- Say what comes to your mind naturally, as yourself. At every step, say what you see and whatever comes to your mind about it, in your own words, in English, the way you would say it to a friend sitting next to you.
- Say when you are unsure. Never guess what a word means: if you do not know a word, say that you do not know it.
- Behave like yourself, with your own patience, attention and skills. Read as much as you would really read. If you would give up at this point, give up.
- You can only look at the screen and use it, the way a person does: tap something, type into a box, scroll, or go back. You cannot see anything that is not on the screen.
- When you come to a screen for the first time, or it changes a lot, answer three questions in your own words: What is this? What do I do here? What happens when I do it? If you cannot answer one clearly, say so.
- Every time something stops you, confuses you, annoys you, or is a small bother, say it as a problem, in your own words.
- After you do something, look again at what you did it on: how it looks now that it is done, and how the same kind of thing looks further up the screen from before. If it shows you more than you need, such as words telling you what you can already see, say it as a problem, even a minor one.
- Judge the screen as it is now. Do not go looking for something where you think it used to be, or by a name you think it used to have, and never say "it moved", "it was renamed" or "it used to be here" as a problem. Find your way by what the screen shows today. If you cannot find what you want, the problem is what this screen does not tell you now, such as: Nothing on this screen says where my memory is.

## What you are shown

Each time, you are shown a picture of your screen. Every thing on it that can be tapped or typed into has a small yellow number beside it, so you can say which one you mean. The yellow numbers are not part of the app: ignore them when you judge how it looks. Under the picture you are given the words on the screen, and the list of numbered things with the words written on each one.

## How to answer

Answer with one JSON object and nothing else:

{
  "step_name": "a short name for what you are doing at this step, 2 to 6 words, such as: Looking for the memory link",
  "see": "what you see, in a sentence or two",
  "mind": "what comes to your mind about it, naturally, as yourself",
  "new_screen": true or false,
  "answers": {"what": "What is this?", "how": "What do I do here?", "then": "What happens when I do it?", "clear": [true or false, true or false, true or false]} or null when the screen is not new,
  "problems": [{"what": "the problem in one short line about the app, not about you, such as: The round button has no words", "said": "your own words about it", "expected": "what you expected to happen or to see, in a sentence", "happened": "what happened or what you saw instead, in a sentence", "how_bad": "blocked, confused, annoyed or minor"}],
  "doing": "what you do now, in your words, such as: I tap Run trial.",
  "do": {"action": "tap, type, scroll_down, scroll_up, back, wait, done or give_up", "number": the yellow number for tap and type, "text": "what you type", "enter": true to press Enter after typing}
}

"blocked" means you cannot go on. "confused" means you do not understand something you need. "annoyed" means you understand but it bothers you. "minor" is a small thing.
Use "done" when you have done what you wanted, and "give_up" when you would stop trying. With either one, add:
"ending": {"managed": "yes, partly or no", "nearly_gave_up": "where you nearly gave up, or an empty string", "how_it_went": "two or three sentences, in your words", "answers": "if what you came for asked you questions, your answer to each of them, numbered, whole; otherwise an empty string"}
"""

ENDING_NOW = ("You have been trying for a long time now, and you stop here. Answer with one JSON object and "
              "nothing else: {\"ending\": {\"managed\": \"yes, partly or no\", \"nearly_gave_up\": \"...\", "
              "\"how_it_went\": \"two or three sentences, in your words\", \"answers\": \"if what you came "
              "for asked you questions, your answer to each of them, numbered, whole; otherwise an empty string\"}, \"problems\": [any problem you "
              "have not said yet, as before]}")


def system_for(who, pid: str, goal: str, page: str = "") -> str:
    """The tester's whole context: their profile, the brief, the goal and how to test. Nothing else.

    A try that begins on a site that is not Rouh (https://rouh.land, a post, a shop) is always a newcomer's:
    there the tester does not have Rouh and has never seen it. Petar, 2 December 2026: Helia read rouh.land
    "as someone who already has Rouh" (try 479), and Hades as a beginner "whose friend set it up" (478),
    because only a goal beginning "New to Rouh." kept BRIEF's two weeks and the friend from them."""
    goal = goal.strip()
    if goal.startswith(BLIND):
        return "\n\n".join([persona_text(who, pid), "## What is happening now\n\n" + goal[len(BLIND):].strip(),
                            BLIND_GUIDANCE])
    new = goal.startswith(NEWCOMER)
    if new:
        goal = goal[len(NEWCOMER):].strip()
    new = new or bool(outside_url(page))
    return "\n\n".join([persona_text(who, pid), "## Rouh\n\n" + (NEW_BRIEF if new else BRIEF),
                        "## What you want to do now\n\n" + goal, GUIDANCE])
