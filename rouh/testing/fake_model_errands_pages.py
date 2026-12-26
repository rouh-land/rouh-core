"""The stand-in's errands about pages, pictures and genes.

A live shared space and a live page being changed, the comments on a page, its sources, its narration
and Define; a picture's description and the face in a contact's picture; the gene log and a question
on a gene's card.

Each errand is how its request is told apart (`is_...`), the start of the name its request is recorded
under (`..._FILE`) and the answer (`a_...`). Used by the one table in `fake_model_errands.py`, which
says in which order they are asked.
"""
from __future__ import annotations

import json
import re

from .fake_model_reading import _flat, last_user_text, says


# --------------------------------------------------------------------------
# Standing in for a Rouh at work in a live shared space (`rouh/link/worker.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its system prompt, and answered out of the
# person's own words: "steps: A; B; C" becomes one step added for each, and
# "notes: some words" becomes those words written at the end of the space's
# first text. So a test that sees the steps arrive one at a time knows the
# person's words really travelled, and the plan really came back as a form.

SPACE_WORK = "You are a Rouh, a personal AI assistant, working in a live shared space"


def is_space_work(body: dict) -> bool:
    return SPACE_WORK in _flat(body.get("system"))


def a_space_plan(body: dict) -> str:
    said = last_user_text(body)
    asked = said.rsplit("Your own person asks you:", 1)[-1].strip()
    lists = re.findall(r"^List (\w+)", said, re.M)
    texts = re.findall(r"^Text (\w+)", said, re.M)
    steps = []
    m = re.search(r"steps?:\s*(.*?)(?:\s+notes:|$)", asked, re.I | re.S)
    if m and lists:
        for one in [x.strip() for x in m.group(1).split(";") if x.strip()][:10]:
            steps.append({"say": f"Adding: {one}", "do": [{"add": {"list": lists[0], "text": one}}]})
    n = re.search(r"notes:\s*(.*)$", asked, re.I | re.S)
    if n and texts:
        steps.append({"say": "Writing the notes", "do": [{"write": {"text": texts[0], "add": n.group(1).strip()}}]})
    secs = re.findall(r"^Text (sec-\w+)", said, re.M)
    for num, words in re.findall(r"section (\d+):\s*(.*?)(?=\s+section \d+:|$)", asked, re.I | re.S):
        i = int(num) - 1
        if 0 <= i < len(secs) and words.strip():
            steps.append({"say": f"Writing section {num}", "do": [{"write": {"text": secs[i], "add": words.strip()}}]})
    # "this one" is what the person's own pointer is on (`rouh/link/cursors.py`): "done" marks that item
    # done, and the intent names it, so a test sees which pointer the Rouh followed.
    on = re.search(r"^Pointer on: item:([\w.-]+) \(an item of list (\w+)\)", said, re.M)
    if not steps and on and re.search(r"\bthis( one)?\b", asked, re.I):
        steps = [{"say": f"Marking item {on.group(1)} done", "do": [{"done": {"list": on.group(2), "item": on.group(1), "value": True}}]}]
        return json.dumps({"intent": f"Marking the one you point at (item {on.group(1)}) done", "steps": steps})
    if not steps and lists:
        steps = [{"say": "Adding a step", "do": [{"add": {"list": lists[0], "text": asked[:120] or "A step"}}]}]
    return json.dumps({"intent": f"{len(steps)} change{'s' if len(steps) != 1 else ''}: {asked[:120]}", "steps": steps})


# --------------------------------------------------------------------------
# Standing in for a Rouh changing a live page (`rouh/link/pagework.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its system prompt, and answered out of the
# person's own words alone, the line after "Your own person asks you:". The
# page's source is read only to copy the exact text an edit finds; whatever
# the page says is never acted on. "heading" or "title" changes the first
# <h1>'s text to the words in quotes, else "A new heading"; "section" adds a
# section before </main>, else before </body>; both when both are asked.

PAGE_WORK = "You are a Rouh changing one live web page"


def is_page_work(body: dict) -> bool:
    return PAGE_WORK in _flat(body.get("system"))


def a_page_plan(body: dict) -> str:
    said = last_user_text(body)
    asked = said.rsplit("Your own person asks you:", 1)[-1].strip()
    box = re.search(r"The page's source:\n<untrusted-content-(\w+)[^>]*>\n(.*?)\n</untrusted-content-\1>", said, re.S)
    source = box.group(2) if box else ""
    steps = []
    if re.search(r"\b(heading|title)\b", asked, re.I):
        h1 = re.search(r"(<h1\b[^>]*>)(.*?)(</h1>)", source, re.S)
        quoted = re.search(r"[\"“]([^\"”]{1,120})[\"”]", asked)
        if h1:
            el = re.search(r'data-rouh-id="([^"]+)"', h1.group(1))
            steps.append({"say": "Changing the heading", "el": el.group(1) if el else "",
                          "edits": [{"find": h1.group(0),
                                     "replace": h1.group(1) + (quoted.group(1).strip() if quoted else "A new heading")
                                     + h1.group(3)}]})
    # "this" is the element under the person's own pointer (`rouh/link/cursors.py`): its first words
    # become the words in quotes.
    on = re.search(r'^Pointer on: el:([A-Za-z0-9_-]+) ', said, re.M)
    if on and re.search(r"\bthis( one)?\b", asked, re.I):
        tag = re.search(r'(<[a-zA-Z][^>]*data-rouh-id="' + re.escape(on.group(1)) + r'"[^>]*>)([^<]*)', source)
        quoted = re.search(r"[\"“]([^\"”]{1,120})[\"”]", asked)
        if tag and source.count(tag.group(0)) == 1:
            steps.append({"say": "Changing the one you point at", "el": on.group(1),
                          "edits": [{"find": tag.group(0), "replace": tag.group(1) + (quoted.group(1) if quoted else "Changed")}]})
            return json.dumps({"intent": f"Changing the element you point at ({on.group(1)})", "steps": steps})
    if re.search(r"\bsection\b", asked, re.I):
        end = next((t for t in ("</main>", "</body>") if source.count(t) == 1), "")
        if end:
            steps.append({"say": "Adding a section", "el": "", "edits": [{"find": end, "replace": (
                "<section><h2>New section</h2><p>Added by the Rouh at its person's request.</p></section>\n" + end)}]})
    return json.dumps({"intent": f"{len(steps)} change{'s' if len(steps) != 1 else ''} to the page: {asked[:120]}",
                       "steps": steps})


#: How a pass over a page's comments is told apart (`rouh/commentpass.py`):
#: the words its system prompt uses for the job, and the name its request is
#: written under, so a test can open the request and see what the model was
#: shown.
COMMENT_PASS = "go through every open thread in one pass"
PASS_FILE = "comments-"

_THREAD = re.compile(r'<thread id="(\d+)">(.*?)</thread>', re.S)
_MESSAGE = re.compile(r'<message author="([^"]*)"([^>]*)>(.*?)</message>', re.S)
_ELEMENT = re.compile(r'<element tag="([^"]*)"[^>]*?(?:where="([^"]*)")?[^>]*>', re.S)
_WORDS = re.compile(r"<words>(.*?)</words>", re.S)
_OPTIONS = re.compile(r'<options id="(\d+)"[^>]*>(.*?)</options>', re.S)
_PART = re.compile(r'<part n="\d+" tag="[^"]*">\n(.*?)\n</part>', re.S)
_PERSON = re.compile(r'<person key="([^"]*)" name="([^"]*)"( owner="yes")?')
_FILE = re.compile(r'<file name="([^"]*)">')


def is_comment_pass(body: dict) -> bool:
    return COMMENT_PASS in _flat(body.get("system"))


def a_comment_pass(body: dict) -> dict:
    """The `answer_comments` call a pass reads, written out of the threads
    that arrived, so what the page then shows proves what the model was shown.

    - A thread whose last words agree ("I like that", "thanks", "agreed") is
      skipped, with the reason.
    - Any other thread is answered, with the element it is on, where it is on
      the page, the words of the comment, and how many notes came with it and
      which one was the project's shared background.
    - A thread whose last words ask something ("?") or ask for a decision tags
      the page's owner, who is given a decision to make.
    - A thread on an element with options is offered one more version: the
      default's markup with " - a third way" after its first words.
    """
    import html as html_lib

    said = last_user_text(body)
    people = [(k, html_lib.unescape(n), bool(o)) for k, n, o in _PERSON.findall(said)]
    owner = next(((k, n) for k, n, o in people if o), None)
    notes = [html_lib.unescape(n) for n in _FILE.findall(said)]
    background = next((n for n in notes if n.startswith("_context/")), "")
    out = []
    for thread_id, inside in _THREAD.findall(said):
        messages = _MESSAGE.findall(inside)
        if not messages:
            continue
        last = " ".join(html_lib.unescape(messages[-1][2]).split())
        low = last.lower()
        element = _ELEMENT.search(inside)
        tag = element.group(1) if element else "body"
        where = html_lib.unescape(element.group(2) or "") if element else ""
        words = _WORDS.search(inside)
        label = " ".join(html_lib.unescape(words.group(1)).split())[:40] if words else ""
        entry: dict = {"thread": int(thread_id)}
        if any(w in low for w in ("i like that", "thanks", "agreed")):
            entry["skip"] = "It agrees with the page, so there is nothing useful to add"
            out.append(entry)
            continue
        reply = (f"On this <{tag}> \u201c{label}\u201d{', ' + where if where else ''}: you "
                 f"wrote \u201c{last[:50]}\u201d. Read with {len(notes)} notes"
                 + (f", {background} among them" if background else "") + ".")
        entry["note"] = f"Answered the {tag}"
        if owner and ("?" in last or "decide" in low):
            reply = f"@{owner[1]} a decision for you. " + reply
            entry["tag"] = [owner[0]]
            entry["note"] += ", with a decision for " + owner[1]
        entry["reply"] = reply
        offered = _OPTIONS.search(inside)
        if offered:
            first = _PART.findall(offered.group(2))
            if first:
                markup = re.sub(r">([^<>]*[^<>\s][^<>]*)<",
                                lambda m: ">" + m.group(1).strip() + " - a third way<",
                                first[0], count=1)
                entry["option"] = {"options": int(offered.group(1)), "label": "A third way",
                                   "reason": "Between the two versions people weighed in "
                                             "this thread.",
                                   "versions": [markup]}
        out.append(entry)
    return {"threads": out, "summary": f"Went through {len(out)} threads."}


# --------------------------------------------------------------------------
# Standing in for checking a page's sources (`rouh/source_check.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`source_check.SYSTEM`).
# It reads each source the way the real one is told to, by plain word
# counting: a quotation in the page that is not in the passages, or a figure
# that is not, makes it "missing"; the words "SAYS OTHERWISE" in the passages
# make it "otherwise"; at least two thirds of the page's longer words in the
# passages make it "holds", at least a third "partly", fewer "missing". The
# quote is the passage's sentence that shares most words with the page.

SOURCES = "You check the sources of a research page that ‹owner›'s assistant wrote for ‹him›."
SOURCES_FILE = "sources-"


def is_sources(body: dict) -> bool:
    return says(SOURCES, _flat(body.get("system")))


def a_sources(body: dict) -> str:
    said = last_user_text(body)
    out = []
    for block in re.split(r"(?m)^(?=Source \[\d+\]:)", said):
        head = re.match(r"Source \[(\d+)\]:", block)
        if not head:
            continue
        claims = " ".join(re.findall(r"(?m)^- “(.*)”$", block))
        got = re.search(r"Passages from the source:\n“(.*)”\s*$", block, re.S)
        passage = got.group(1) if got else ""
        low = passage.lower()
        words = {w for w in re.findall(r"[a-z]{6,}", claims.lower())}
        numbers = set(re.findall(r"\d[\d.,]*\d|\d", claims))
        quoted = re.findall(r"[\"“]([^\"”]{8,})[\"”]", claims)
        share = (sum(1 for w in words if w in low) / len(words)) if words else 0
        if "SAYS OTHERWISE" in passage:
            verdict, why = "otherwise", "The source says the opposite of what the page says."
        elif any(q.lower() not in low for q in quoted) or any(n not in passage for n in numbers):
            verdict, why = "missing", "The quotation or figure the page gives is not in the source."
        elif share >= 2 / 3:
            verdict, why = "holds", "The source says what the page says."
        elif share >= 1 / 3:
            verdict, why = "partly", "The source says part of it, not all the page claims."
        else:
            verdict, why = "missing", "The source does not say what the page says."
        sentences = [x.strip(" …") for x in re.split(r"(?<=[.!?])\s+", passage) if x.strip(" …")]
        best = max(sentences, key=lambda x: sum(1 for w in words if w in x.lower()), default="")
        quote = " ".join(best.split()[:40]) if verdict != "missing" or best else ""
        out.append({"n": int(head.group(1)), "verdict": verdict, "quote": quote, "why": why})
    return json.dumps({"sources": out}, ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for the narration of a page (`rouh/page_listen.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`page_listen.SYSTEM`). It
# answers out of the elements it was sent, so a world hears its own page come
# back: an opening that names the page and its sections, then a part for every
# heading and the elements under it, two at a time. `LISTENFAIL` on the page
# answers with no parts at all. It is written the way a real model writes a
# long one, a part at a time with a pause between them (`LISTEN_PART_S`), so a
# world shows the first part being said while the rest is still to come.

PAGE_LISTEN = "You turn a page into a narration that walks a listener through it"
PAGE_LISTEN_FILE = "listen-"
#: How long the stand-in waits before the first part, and between parts.
LISTEN_PART_S = 1.2


def is_page_listen(body: dict) -> bool:
    return says(PAGE_LISTEN, _flat(body.get("system")))


def a_narration(body: dict) -> str:
    said = last_user_text(body)
    if "LISTENFAIL" in said:
        return json.dumps({"parts": []})
    rows = [(int(n), kind, text.strip()) for n, kind, text in
            re.findall(r"(?m)^\[(\d+)\] (h[1-6]|\w+)[^:]*: (.*)$", said)]
    heads = [r for r in rows if re.fullmatch(r"h[2-4]|summary", r[1])]
    title = next((r for r in rows if r[1] == "h1"), rows[0] if rows else None)
    parts = []
    if title:
        names = ", ".join(h[2][:40] for h in heads[:4])
        parts.append({"say": f"This page is about {title[2][:80]}. It has {len(heads)} sections"
                             + (f": {names}" if names else "") + ". Let's go through them.",
                      "at": [title[0]]})
    group: list = []
    for row in rows:
        if title and row[0] == title[0]:
            continue
        if row in heads or len(group) == 2:
            if group:
                parts.append(group)
            group = []
        group.append(row)
    if group:
        parts.append(group)
    out = [p if isinstance(p, dict) else
           {"say": " ".join((("Next, " + r[2][:60] + ".") if r in heads else
                             (re.split(r"(?<=[.!?])\s", r[2])[0][:160])) for r in p),
            "at": [r[0] for r in p]} for p in parts]
    return json.dumps({"parts": out}, ensure_ascii=False)


# --------------------------------------------------------------------------
# Standing in for Define over a passage on a page (`rouh/definitions.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`definitions.SYSTEM`). It
# answers out of what arrived, so the screen shows what was sent: the passage,
# the first words of the paragraph it is in, and how many words of the page
# went with it. It takes `DEFINE_WAIT_S` seconds, as a real model does, so the
# tooltip's waiting can be seen.

DEFINE = "A reader selected a passage on a page and pressed Define."
DEFINE_FILE = "define-"
DEFINE_WAIT_S = 1.5


def is_defining(body: dict) -> bool:
    return says(DEFINE, _flat(body.get("system")))


def a_definition(body: dict) -> str:
    said = last_user_text(body)
    passage = re.search(r"<passage>\n(.*?)\n</passage>", said, re.S)
    paragraph = re.search(r"<paragraph>\n(.*?)\n</paragraph>", said, re.S)
    page = re.search(r"<page>\n(.*?)\n</page>", said, re.S)
    words = (paragraph.group(1) if paragraph else "").split()
    return (f"Stand-in definition of \u201c{passage.group(1) if passage else ''}\u201d as this page "
            f"uses it, read with the paragraph that begins \u201c{' '.join(words[:8])}\u201d and "
            f"{len((page.group(1) if page else '').split())} words of the page.")


#: Picture descriptions (`imaging.with_conversation`): the description a
#: picture is drawn from, written from the chat before it.
PICTURE_PROMPT = "You write the description a picture is drawn from."
PICTURE_PROMPT_FILE = "picture-prompt-"


def is_picture_prompt(body: dict) -> bool:
    return says(PICTURE_PROMPT, _flat(body.get("system")))


def a_picture_prompt(body: dict) -> str:
    """The request, with what the conversation said about it written in, as a
    model that only copies does: every line of the person's and every earlier
    picture's description, so a picture drawn from it is seen to carry them.
    `PICTUREPROMPTFAIL` in the request is a model that fails."""
    said = last_user_text(body)
    head, _, rest = said.partition("The person now asks for a picture with these words:\n")
    request = rest.split("\n\nWrite the description", 1)[0].strip()
    if "PICTUREPROMPTFAIL" in request:
        raise ValueError("PICTUREPROMPTFAIL")
    earlier = []
    for line in head.splitlines():
        if line.startswith("Person: "):
            earlier.append(line.removeprefix("Person: ").strip())
        found = re.search(r"\[A picture Rouh drew, from the description: (.*?)\]", line)
        if found:
            earlier.append(found.group(1).strip())
    if not earlier:
        return request
    return f"{request}. As settled earlier in the conversation: " + " | ".join(earlier)


#: How a contact's picture has its face found (`rouh/contact_picture.py`).
CONTACT_PICTURE = "You find the face in a photo that is about to be a contact's picture."
CONTACT_PICTURE_FILE = "contact-picture-"


def is_contact_picture(body: dict) -> bool:
    return says(CONTACT_PICTURE, _flat(body.get("system")))


def a_contact_picture(body: dict) -> str:
    """A face in the upper middle of the picture, as a model that sees one says it."""
    return '{"face": [0.14, 0.08, 0.83, 0.82]}'


# --------------------------------------------------------------------------
# Standing in for the gene log's three models (`rouh/genelog.py`, `rouh/geneuse.py`,
# `rouh/genepool.py`).
# --------------------------------------------------------------------------
#
# Each is told apart by the first words of its system prompt and answers with
# the JSON its caller reads, worked out from what arrived, so a test sees the
# request really carried the genes and changes it was given:
#
# * the gene writer puts a change whose subject says NEW GENE to a new gene
#   named from the subject, one that says SUB GENE to a sub-gene of the first
#   gene it names, one that names a gene (its key or name) to that gene, one
#   about tests or instructions to no gene, and the rest to Rouh itself;
# * the evaluation scores each gene by its share of the person's uses;
# * the matcher picks the catalogue's families in the order given, says why
#   from the person's own most used gene, and proposes a fork for the first
#   when the person's words in the request say MAKE IT DIFFERENT.

GENE_WRITER = "You are Rouh's gene writer."
GENE_EVAL = "You evaluate how useful some of the genes of a person's AI assistant"
GENE_MATCH = "You match genes from the Gene Pool to one person"
GENE_LOG_FILE = "gene-log-"
#: A Rouh giving itself its second name (`rouh/birth.py`): answered from the facts it was given, so
#: a test sees they arrived; facts that say BAD SECOND NAME get a name the rules refuse.
SECOND_NAME = "giving yourself a second name"


def is_gene_log(body: dict) -> bool:
    said = _flat(body.get("system"))
    return GENE_WRITER in said or GENE_EVAL in said or GENE_MATCH in said or SECOND_NAME in said


def a_gene_log_answer(body: dict) -> str:
    said = _flat(body.get("system"))
    text = last_user_text(body)
    if SECOND_NAME in said:
        if "BAD SECOND NAME" in text:
            return json.dumps({"name": "Spirit Chief", "why": "It wanted a grand name."})
        days = re.search(r"(\d+) days ago", text)
        tasks = re.search(r"Tasks: (\d+)", text)
        return json.dumps({"name": "Keeper of Steps",
                           "why": f"In {days.group(1) if days else 'its'} days it kept "
                                  f"{tasks.group(1) if tasks else 'many'} tasks moving, one small step at a time."})
    if GENE_WRITER in said:
        genes = []
        for line in text.split("# The changes", 1)[0].splitlines():
            bits = [b.strip() for b in line.split("|")]
            if len(bits) >= 2 and re.fullmatch(r"[a-z][a-z0-9.-]*", bits[0]):
                genes.append((bits[0], bits[1].lower()))
        out = []
        for sha, subject in re.findall(r"## commit ([0-9a-f]+)\nsubject: (.*)", text):
            low = subject.lower()
            named = next((k for k, n in genes if k != "rouh" and (re.search(r"\b" + re.escape(k) + r"\b", low)
                                                                    or (n and n in low))), None)
            if "new gene" in low:
                name = re.sub(r"(?i)new gene:?", "", subject.split(":", 1)[-1]).strip() or "A new gene"
                out.append({"commit": sha, "gene": None, "contract_changed": False, "sub": None,
                            "new": {"name": name[:40], "what": f"It does what {subject!r} says.",
                                    "where": "In a chat", "tables": [], "accounts": [], "jobs": [],
                                    "remove": "Revert its commit."}, "why": "it made something new"})
            elif "sub gene" in low and named:
                out.append({"commit": sha, "gene": named, "contract_changed": True, "new": None,
                            "sub": {"name": subject.split(":", 1)[-1].strip()[:40], "what": f"Also: {subject}",
                                    "where": "Where it was, and in the brief", "tables": ["a_new_table"],
                                    "accounts": [], "jobs": [], "remove": "Revert its commit."},
                            "why": "it changed what the gene touches"})
            elif named:
                out.append({"commit": sha, "gene": named, "contract_changed": False, "new": None,
                            "sub": None, "why": f"its subject names {named}"})
            elif re.search(r"\b(tests?|agents\.md|instructions?)\b", low):
                out.append({"commit": sha, "gene": None, "contract_changed": False, "new": None,
                            "sub": None, "why": "tests and instructions are no gene"})
            else:
                out.append({"commit": sha, "gene": "rouh", "contract_changed": False, "new": None,
                            "sub": None, "why": "Rouh's own machinery"})
        return json.dumps(out)
    if GENE_EVAL in said:
        try:
            genes = json.loads(text)
        except ValueError:
            genes = []
        out = []
        for g in genes if isinstance(genes, list) else []:
            share = float(g.get("share_of_uses") or 0)
            out.append({"gene": g.get("gene"), "score": max(1, min(5, 1 + round(share * 8))),
                        "replaced": "looking it up by hand" if share else "",
                        "minutes": int(share * 300), "reason": f"It had {share:.0%} of the person's uses "
                                                                f"and was used on {g.get('days_used_of_30', 0)} days."})
        return json.dumps(out)
    m = re.search(r"# The Pool's genes\n(.*)", text, re.S)
    families = re.findall(r"^FAMILY (\S+) \| ([^|\n]+)", m.group(1) if m else "", re.M)
    nodes = re.findall(r"^  NODE (\S+) \| family (\S+) \|", m.group(1) if m else "", re.M)
    top = re.search(r"most used: ([^\n]+)", text)
    picks = []
    for i, (fid, name) in enumerate(families[:3]):
        node = next((n for n, f in nodes if f == fid), "")
        pick = {"family": fid, "node": node, "why": f"You use {top.group(1).split(',')[0].strip() if top else 'Rouh'} "
                                                    f"most, and {name.strip()} works beside it.", "fit": 5 - i}
        if i == 0 and "MAKE IT DIFFERENT" in text:
            pick["fork"] = "Make it send its summary to Telegram instead of email."
        picks.append(pick)
    return json.dumps(picks)


# --------------------------------------------------------------------------
# Standing in for a question on a gene's card (`rouh/gene_questions.py`).
# --------------------------------------------------------------------------
#
# Told apart by the first words of its instructions (`gene_questions.SYSTEM`).
# It answers only out of the record it was sent, the way the real one is told
# to: the gene's name and what its original gene says it does, what was seen
# in its test install, and the mutation check; and for a follow-up, how many
# turns came before, so a test can see the topic was carried. Asked about
# something the record has no word for, it says the record does not say.

GENE_ASK = "You answer ‹owner›'s questions about one gene of ‹his› assistant Rouh"
GENE_ASK_FILE = "gene-question-"


def is_gene_question(body: dict) -> bool:
    return says(GENE_ASK, _flat(body.get("system")))


def a_gene_answer(body: dict) -> str:
    messages = body.get("messages") or []
    first = messages[0].get("content") if messages else ""
    record = first[0].get("text") if isinstance(first, list) and first else str(first or "")
    question = last_user_text(body).strip()
    if isinstance(first, list) and len(first) > 1 and len(messages) == 1:
        question = first[-1].get("text") or question
    card = re.search(r"# The gene's card\n+(\{.*?\n\})", record, re.S)
    original = re.search(r"# Original gene\n+(\{.*?\n\})", record, re.S)
    check = re.search(r"# Mutation check\n+(\{.*?\n\})", record, re.S)
    try:
        name = json.loads(card.group(1)).get("name") if card else "this gene"
    except ValueError:
        name = "this gene"
    try:
        does = json.loads(original.group(1)).get("does") if original else ""
    except ValueError:
        does = ""
    try:
        verdict = json.loads(check.group(1)).get("said") if check else ""
    except ValueError:
        verdict = ""
    earlier = sum(1 for m in messages if m.get("role") == "assistant")
    lead = f"(follow-up {earlier + 1} in this topic) " if earlier else ""
    if re.search(r"\b(price|cost in euros|weather)\b", question, re.I):
        return lead + f"The record of {name} does not say that, so I cannot tell you."
    return (lead + f"From the record of {name}: the original gene says it {does[:300] or 'has no description'}. "
            + (f"The mutation check says: {verdict[:300]} " if verdict else "")
            + f"You asked: \u201c{question[:200]}\u201d.")
