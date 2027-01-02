"""The poster of the very place: on a trip's page the suitcase stands in front of that place's own mountain or skyline.

Each trip begins with a painted scene that comes with Rouh (`rouh/static/travelart/`: snow, sun, city, hills). When the
person's own ChatGPT plan can draw (`one/codex_draw.py`, at no cost more), the scene is painted again for the place
itself, once for each trip, upright for a phone and wide for a computer. Only the place, the country and the month are
in the question. Nobody waits for it: until it is there, or where nothing can draw, the page has the scene.
"""
from __future__ import annotations

import asyncio
import io
import logging
import time
from pathlib import Path

log = logging.getLogger("rouh.travel")

ART = Path(__file__).resolve().parent / "static" / "travelart"
#: The two shapes: what the scene's file ends with, and the size kept.
SHAPES = {"tall": ("-tall", (900, 1200)), "wide": ("", (1600, 900))}
#: What the ground of each scene becomes at the picture's foot, where the page goes on in the same colour.
GROUND = {"snow": "#c6d9f4", "sun": "#fccb70", "city": "#dfa0aa", "hills": "#c9da62", "door": "#e97f4f", "home": "#f29a9a",
          "new": "#fdbd80", "list": "#c3d0a2"}
#: Where the plain ground begins and the page's colour is reached, as parts of the height.
FOOT = {"tall": (.845, .975), "wide": (.87, .985)}
#: A poster that did not come is asked for again after this long, and this often at most.
AGAIN, TRIES = 6 * 3600, 3
#: How far ahead a trip gets its poster.
AHEAD_DAYS = 120

WORDS = """Repaint this travel poster for one real place: {place}. {shape} Keep the style, the composition and the traveller exactly: the same thick gouache of a 1930s railway poster, the same honey-tan leather suitcase with its red tag, in the same spot and size with the things around it, the same calm empty {sky}, just as large, with nothing in it, and the same single plain flat colour along the whole lowest fifth of the picture. Change only what stands behind the suitcase: show what this place is known for and nobody would mistake, its real mountain, skyline, harbour, street or building, true to life and large, in the light of {month}, staying below the empty {sky}. When the place has no landmark of its own, show its real kind of landscape and houses. No text, letters, numbers, flags or logos anywhere, and no people."""
SHAPE_SAID = {"tall": "The picture is upright, portrait, 3 wide by 4 high, exactly the shape of the attached one; never wide.",
              "wide": "The picture is wide, 16:9, the shape of the attached one."}


def finish(data: bytes, scene: str, shape: str) -> bytes:
    """The picture at the size kept, its foot brought to the page's own colour, as WebP."""
    from PIL import Image

    size = SHAPES[shape][1]
    with Image.open(io.BytesIO(data)) as raw:
        im = raw.convert("RGB")
    if (im.width > im.height) != (size[0] > size[1]):
        raise ValueError("the picture came in the wrong shape")
    scale = max(size[0] / im.width, size[1] / im.height)
    im = im.resize((max(size[0], round(im.width * scale)), max(size[1], round(im.height * scale))), Image.LANCZOS)
    left, top = (im.width - size[0]) // 2, im.height - size[1]
    im = im.crop((left, top, left + size[0], top + size[1]))
    a, b = (round(size[1] * part) for part in FOOT[shape])
    mask = Image.new("L", (1, size[1]))
    for y in range(size[1]):
        t = min(1.0, max(0.0, (y - a) / (b - a)))
        mask.putpixel((0, y), round(255 * t * t * (3 - 2 * t)))
    im.paste(Image.new("RGB", size, GROUND[scene]), (0, 0), mask.resize(size))
    out = io.BytesIO()
    im.save(out, "WEBP", quality=80, method=6)
    return out.getvalue()


def words(row, shape: str) -> str:
    sky = "wall" if row.scene not in ("snow", "sun", "city", "hills") else "sky"
    return WORDS.format(place=(row.map_name or row.place)[:120], month=f"{row.start:%B}", shape=SHAPE_SAID[shape], sky=sky)


# --- is it a poster the page can use --------------------------------------------------------------

#: Where the title stands on each shape, as parts of the picture: left, top, right, bottom.
TITLE = {"tall": (0, .04, 1, .30), "wide": (0, .03, .38, .34)}
#: How far that part may be from the scene's own, out of 255, before words on it would be hard to read.
CALM = 26


def calm(data: bytes, scene: str, shape: str) -> bool:
    """Whether the sky a title is printed on stayed as empty as the scene's."""
    from PIL import Image, ImageChops, ImageStat

    parts = []
    for raw in (data, (ART / f"{scene}{SHAPES[shape][0]}.webp").read_bytes()):
        with Image.open(io.BytesIO(raw)) as im:
            w, h = im.size
            a, b, c, d = TITLE[shape]
            parts.append(im.convert("RGB").crop((round(a * w), round(b * h), round(c * w), round(d * h))).resize((24, 12), Image.BOX))
    off = ImageChops.difference(*parts).convert("L")
    return max(ImageStat.Stat(off).mean[0], sorted(off.getdata())[-15] / 2) < CALM


# --- kept with the trip ---------------------------------------------------------------------------


def _of(row) -> str:
    """What a poster is of: another place, scene or month is another poster."""
    return f"{row.map_name or row.place}|{row.scene}|{row.start:%m}"


def address(row) -> dict | None:
    """Where the page finds the trip's own poster, by shape, once it is there."""
    art = row.art or {}
    if art.get("of") != _of(row) or not art.get("have"):
        return None
    return {shape: f"/api/travel/{row.id}/poster/{shape}?v={int(art['at'])}" for shape in art["have"]}


def kept(who, number: int, shape: str) -> bytes | None:
    from .models import TravelPoster

    got = TravelPoster.objects.filter(org_id=str(who.org_id or ""), user_id=str(who.user_id), trip_id=number, shape=shape)
    found = got.values_list("data", flat=True).first()
    return None if found is None else bytes(found)


def _keep(who, row, of: str, shape: str, data: bytes) -> None:
    from django.db import transaction

    from . import travel
    from .models import TravelPoster

    with transaction.atomic():
        now = travel.rows(who).select_for_update().filter(id=row.id).first()
        if now is None or _of(now) != of:
            return   # it goes somewhere else by now
        TravelPoster.objects.update_or_create(org_id=now.org_id, user_id=now.user_id, trip_id=now.id, shape=shape,
                                              defaults={"data": data, "at": time.time()})
        art = now.art if (now.art or {}).get("of") == of else {"of": of}
        now.art = {**art, "at": time.time(), "have": sorted({*art.get("have", []), shape})}
        now.save(update_fields=["art"])


def _tried(who, row, of: str) -> None:
    from . import travel

    art = row.art if (row.art or {}).get("of") == of else {"of": of}
    travel.rows(who).filter(id=row.id).update(art={**art, "tries": int(art.get("tries") or 0) + 1, "tried": time.time()})


def _next(who) -> tuple | None:
    """The trip whose poster is wanted most, what is missing of it, and who draws it."""
    from datetime import timedelta

    from . import dream_pictures, media, travel

    m = media.pick(ROLE, str(who.org_id or "") or None)
    if m is None or not dream_pictures._theirs(m, who.user_id):
        return None
    today = travel.today_of(who)
    for row in travel.rows(who).filter(
            state=travel.OPEN, share="", end__gte=today, start__lte=today + timedelta(days=AHEAD_DAYS)).order_by("start")[:6]:
        art = row.art if (row.art or {}).get("of") == _of(row) else {}
        if travel.choosing(row) or int(art.get("tries") or 0) >= TRIES or time.time() - float(art.get("tried") or 0) < AGAIN:
            continue
        missing = [s for s in SHAPES if s not in art.get("have", [])]
        if missing:
            return row, missing, m
    return None


#: The use on the Models page (`rouh/media.py`).
ROLE = "travel_poster"
_BUSY: set[str] = set()


async def draw(who) -> bool:
    """Paints the poster of the next trip that has none. True when something new is there."""
    from . import codex_plan, dream_pictures

    user = str(who.user_id)
    if user in _BUSY:
        return False
    _BUSY.add(user)
    made = False
    try:
        await codex_plan.know()
        found = await asyncio.to_thread(_next, who)
        if found is None:
            return False
        row, missing, m = found
        of = _of(row)
        for shape in missing:
            scene = (ART / f"{row.scene}{SHAPES[shape][0]}.webp").read_bytes()
            try:
                raw = await dream_pictures._asked(m, words(row, shape), scene, who, purpose=ROLE, shape="wide" if shape == "wide" else "portrait")
                done = await asyncio.to_thread(finish, raw, row.scene, shape)
                if not await asyncio.to_thread(calm, done, row.scene, shape):
                    raise ValueError("the sky behind the title is not empty")
            except (dream_pictures.NoPicture, ValueError, OSError) as exc:
                log.info("trip %s has no poster of its own yet: %s", row.id, exc)
                await asyncio.to_thread(_tried, who, row, of)
                return made
            await asyncio.to_thread(_keep, who, row, of, shape, done)
            made = True
        return made
    finally:
        _BUSY.discard(user)


__all__ = ["address", "draw", "kept"]
