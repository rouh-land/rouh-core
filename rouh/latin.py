"""Words in Latin letters, for the name of a folder (`rouh/objecttree_numbers.py`) or of a file (`rouh/attachments.py`)."""
from __future__ import annotations

import unicodedata

# Cyrillic to Latin for a folder name: the official Bulgarian system (the
# Transliteration Act of 2009), with the Russian, Ukrainian, Serbian and
# Macedonian letters Bulgarian lacks added alongside. A Cyrillic title used to
# lose every letter and become "N.object"; "Годишна инвентаризация на склада"
# is now 6.godishna-inventarizatsiya-na-sklada.
CYRILLIC = str.maketrans({
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n",
    "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
    "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sht", "ъ": "a", "ь": "y",
    "ю": "yu", "я": "ya",
    # Russian and Belarusian
    "ё": "yo", "ы": "y", "э": "e", "ў": "u",
    # Ukrainian
    "є": "ye", "і": "i", "ї": "yi", "ґ": "g",
    # Serbian and Macedonian
    "ђ": "dj", "ћ": "c", "џ": "dz", "ј": "j", "љ": "lj", "њ": "nj",
    "ѓ": "gj", "ќ": "kj", "ѕ": "dz",
})

# Latin letters that are not a plain letter with an accent on it, so taking
# the accent off (below) leaves them as they were and they would be dropped.
LATIN = str.maketrans({
    "ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d", "ð": "d",
    "þ": "th", "ı": "i", "ħ": "h", "ŋ": "ng",
})


def latin(text: str) -> str:
    """The same words in Latin letters with no accents, each letter as big as it was: "Договор за наем" is
    "Dogovor za naem" and "Graça" is "Graca", where a name kept its Latin letters only and became "_ _ _"."""
    out = []
    for ch in unicodedata.normalize("NFC", text or ""):
        small = ch.lower()
        said = small.translate(CYRILLIC).translate(LATIN) if len(small) == 1 else small
        out.append(said[:1].upper() + said[1:] if ch != small and said != small else ch if said == small else said)
    return "".join(c for c in unicodedata.normalize("NFKD", "".join(out)) if not unicodedata.combining(c))
