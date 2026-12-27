"""Bulgarian name days in the morning brief, beside the birthdays: whose name day it was
yesterday, is today and is tomorrow, among the person's contacts.

Petar, 27 December 2026, on Stefanovden, when Rouh had said nothing about the Stefans he
knows: "we already have birthdays in the morning brief. We should have name days too, in the
same spot."

**The days.** `FIXED` are the feasts with a date and `MOVABLE` the ones counted from Orthodox
Easter (`easter`), each with the names that celebrate it. Every name is on **one** day. The
calendars list many names on several (Petar on 29 June and, in some, on 14 October), so the
one here is the day most of them give it: Bulgarian Wikipedia's list, checked in December 2026
against imenata.com, imenidni.eu, pozdravche.com and actualno.com. A name they do not agree
on at all, such as Desislava, is left out rather than guessed.

**Whose name it is.** Only a card's first name is read, never its surname, company or note, so
Stefanova, San Stefano and Stefan's garage are nobody's name day. The names are kept in
Cyrillic, and `spellings` gives each the ways it is written in Latin letters (Стоян is Stoyan,
Stoian and Stojan). A title or a family word in front (Dr, uncle) is passed over.

**Who celebrates.** Martin and Daniel are names everywhere, so a card counts when something on
it is Bulgarian: Cyrillic letters, a surname ending such as -ov or -eva, a +359 number or a .bg
address. A card with a first name and nothing else to go by counts only in an address book
that is itself largely Bulgarian. Somebody with no Bulgarian contacts sees no name days.

**Who is said first.** Synapse already works out how much each contact matters from the mail,
meetings and messages they are on (`synapse/people.py`, `value`). The people the person was in
touch with in the last year, or whose relationship he wrote down, come first, at most `MOST`
of them; with fewer than `LEAST` the others fill up to that, and the rest are only counted and
folded away.

**Whose.** The contacts are read by the person's `user_id` and `org_id`, through their Master.
"""
from __future__ import annotations

import itertools
import re
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

from . import vcard

#: The most people named on a day, and how many are named when nobody is in touch.
MOST = 5
LEAST = 3

#: How long ago somebody last in touch still counts as in touch, in days.
IN_TOUCH_DAYS = 365

#: (month, day) -> the feast, and the names that celebrate it.
FIXED: dict[tuple[int, int], tuple[str, str]] = {
    (1, 1): ("Vasilovden", "Васил Василий Васила Василка Василена Василен Васко Васка Весел Весела "
             "Веселин Веселина Веско Веска Вълко Вълчо"),
    (1, 2): ("St Silvester", "Силвестър Силвия Силва Силвана Силвена Силвина Силви Горан Горица "
             "Сребрин Сребрина Серафим"),
    (1, 4): ("Seventy Apostles", "Тихомир Тихомира"),
    (1, 6): ("Yordanovden", "Йордан Йорданка Данчо Божидар Божидара Божан Божана Божена Божил Божо "
             "Богдан Богдана Богомил Богомила Бончо Боньо Найден Теофан Теофана"),
    (1, 7): ("Ivanovden", "Иван Ивана Иванка Иванина Иванчо Ванчо Ванко Ваньо Ваня Ванина Ванеса Ива Иво "
             "Ивайло Ивайла Ивелин Ивелина Ивет Ивета Ивона Ивка Ивко Йоан Йоана Йоанна Йонко Йонка Йовко Йовка "
             "Йото Калоян Калояна Жан Жана Жанет Жанета"),
    (1, 11): ("St Theodosius", "Теодоси Теодосий Теодосия"),
    (1, 12): ("Tatyanovden", "Татяна Татиана Таня"),
    (1, 14): ("St Nina", "Нина Адам Калчо"),
    (1, 17): ("Antonovden", "Антон Антония Антонио Антоан Антоанета Антонина Андон Тони Тонка Тонко Тончо "
              "Дончо Донка Доньо Доника"),
    (1, 18): ("Atanasovden", "Атанас Атанаска Наско Наска Насо Нася Начо"),
    (1, 20): ("St Euthymius", "Евтим Ефтим"),
    (1, 21): ("St Maximus", "Максим Неофит"),
    (1, 24): ("St Xenia", "Ксения Аксения Аксиния Оксана"),
    (1, 25): ("St Gregory", "Григор Григорий Григория Гриша"),
    (2, 1): ("Trifon Zarezan", "Трифон Трифонка Лозан Лозана Лозанка Гроздан Гроздана Грозданка"),
    (2, 2): ("Sretenie Gospodne", "Радост Радостин Радостина Сретен Момчил"),
    (2, 3): ("St Simeon", "Симеон Симеонка Симона Симо Моника Мона Мончо"),
    (2, 4): ("St Isidore", "Желязко Желязка Жечо Жечка Жечко Жельо Желю Жеко"),
    (2, 5): ("St Agatha", "Добри Добра Добрин Добрина Добринка Добромир Добромира Добрил Агата"),
    (2, 6): ("St Photius", "Огнян Огняна Доротея Доротей Светла Светлан Светлана Светлин Светлина "
             "Светлозар Светлозара Светозар Светозара Светослав Светослава Светльо Фотин Фотини"),
    (2, 10): ("St Haralambos", "Валентин Валентина Вальо Валя Харалампи Хараламби Ламби"),
    (2, 13): ("St Zoe", "Зоя Евлоги"),
    (3, 1): ("St Eudokia", "Евдокия"),
    (3, 4): ("St Gerasimos", "Герасим"),
    (3, 9): ("Mladentsi", "Младен Младена Младенка Горян"),
    (3, 10): ("St Galina", "Галина Галин Галя Галена"),
    (3, 17): ("St Alexius", "Алекси Алексей"),
    (3, 19): ("St Daria", "Дария Дарина Дарин"),
    (3, 24): ("St Zachary", "Захари Захарина"),
    (3, 25): ("Blagoveshtenie", "Благовест Благовеста Благой Благо Блага Благойна Вангелия Ванга "
              "Евелина Евангелина"),
    (3, 26): ("Archangel Gabriel", "Гавраил Гаврил Габриел Габриела Габи"),
    (3, 28): ("St Boyan", "Боян Бояна Боянка Бойко Бойка Бойчо Албена"),
    (4, 14): ("St Martin", "Мартин Мартина Марта"),
    (4, 25): ("St Mark", "Марк Марко Марчела"),
    (5, 1): ("St Tamara", "Тамара Мая"),
    (5, 2): ("St Boris", "Борис Борислав Борислава Боряна Борил Боримир Боримира Борко"),
    (5, 5): ("St Irene", "Ирина Ирена Иринка Ириней Мирослав Мирослава Миро Мирчо Мира Мирена"),
    (5, 6): ("Gergyovden", "Георги Георгия Гергана Герга Гергина Гергин Гошо Жоро Жорж Генко Генка "
             "Гинка Ганчо Ганка Гюрга"),
    (5, 9): ("St Christopher", "Христофор"),
    (5, 11): ("Sts Cyril and Methodius", "Кирил Кирила Кирилка Киро Кирчо Методи Методий Методия"),
    (5, 12): ("St Herman", "Герман Геро"),
    (5, 20): ("St Lydia", "Лидия Лида"),
    (5, 21): ("Sts Constantine and Helena", "Константин Константина Костадин Костадинка Коста Косьо "
              "Динко Елена Еленка Елина Елин Елка Ели Елеонора Лена Кочо Койчо Кунчо Трайко"),
    (6, 7): ("St Valeria", "Валери Валерий Валерия"),
    (6, 24): ("Enyovden", "Еньо Енчо Биляна Билян Деница Денислав Денислава Денис Деян Деяна Диан Диана "
              "Диян Дияна Ян Яна Яне Яни Янко Янка Янчо Янаки Яница Янислав Янина"),
    (6, 28): ("Vidovden", "Видо Вида Видин Виден Видослав"),
    (6, 29): ("Petrovden", "Петър Петра Петранка Петрана Петрина Петромир Петя Петьо Петю Пешо Пепи Пепа Павел "
              "Павлин Павлина Павлета Полина Поли Поля Паола Камен Кремена Пенчо Пенка Пенко Пеньо"),
    (6, 30): ("Twelve Apostles", "Апостол Цоло"),
    (7, 1): ("Sts Cosmas and Damian", "Красимир Красимира Красен Красена Краси Красьо Дамян Дамяна Кузман"),
    (7, 3): ("St Anatolius", "Анатоли Анатолий"),
    (7, 7): ("St Nedelya", "Неделя Недялко Недялка Неделчо Недко Недка Неда Делян Деляна Делчо Нели "
             "Ненко Ненка Нено Ненчо Нейко Нейчо Нешка"),
    (7, 11): ("St Olga", "Олга Олег Оля"),
    (7, 12): ("St Veronica", "Вероника"),
    (7, 15): ("St Vladimir", "Владимир Владимира Владислав Владислава Владо Владко Влади Господин"),
    (7, 16): ("St Julia", "Юлия Юли Юлий Юлиян Юлияна Юлиан Юлиана"),
    (7, 17): ("St Marina", "Марина Марин Маринка Маринела Маринчо"),
    (7, 18): ("St Emilian", "Емил Емилия Емилиян Емилиан Емо Ема"),
    (7, 20): ("Ilinden", "Илия Илиян Илиан Илияна Илиана Илина Илко Илка Илчо"),
    (7, 22): ("St Mary Magdalene", "Магдалена Магдалина Магда Мадлен Мадлена Миглена Меглена Миглен"),
    (7, 27): ("St Panteleimon", "Панчо Панко Пантелей Пантелеймон Горазд"),
    (8, 15): ("Golyama Bogoroditsa", "Мария Марийка Мариян Марияна Мариан Мариана Мариела Мариета Марио "
              "Марица Маруся Мими Мима Мара Маша Панайот"),
    (8, 20): ("St Samuel", "Самуил"),
    (8, 26): ("Sts Adrian and Natalia", "Адриан Адриана Адриян Адрияна Наталия Наташа Натали"),
    (8, 29): ("St Anastasius", "Анастас"),
    (8, 30): ("St Alexander", "Александър Александра Александрина Алекс Алек Алеко Алекса Сашо Саша Сашка "
              "Сандра"),
    (8, 31): ("St Gennadius", "Генади Гена Гено Генчо"),
    (9, 5): ("Sts Zechariah and Elizabeth", "Елисавета Елизабет Елиза Зарко Бетина Лиза"),
    (9, 14): ("Krastovden", "Кръстьо Кръстю Кръстина Кръстинка Кръстан Кристина Кристиян Кристияна Кристиан "
              "Кристин Кънчо"),
    (9, 16): ("St Ludmila", "Людмила Людмил"),
    (9, 17): ("Sts Sofia, Vyara, Nadezhda and Lyubov", "София Софи Софка Соня Вяра Вера Верка "
              "Надежда Надя Надка Любов Люба Любка Любен Любомир Любомира Любо Любчо Любослав Любослава Севда"),
    (9, 22): ("St Jonah", "Гълъбин Гълъбина"),
    (9, 25): ("St Sergius", "Сергей"),
    (10, 6): ("St Thomas", "Тома Томислав Томислава Томи"),
    (10, 14): ("Petkovden", "Петко Петка Петкан Петкана Параскев Параскева Парашкев Парашкева"),
    (10, 18): ("St Zlata", "Злата Златка Златко Златина Златан Златомир Златомира Лука Лукан"),
    (10, 26): ("Dimitrovden", "Димитър Димитрина Димитричка Димитрия Димо Димка Димчо Дима Димана Митко Митка "
               "Митьо Митака Мита Драган Драгана Драго Драгомир Драгомира"),
    (10, 27): ("St Nestor", "Нестор"),
    (11, 8): ("Arhangelovden", "Ангел Ангелина Ангелинка Михаил Михаела Мишо Мишел Михо Милен Милена Мила Милан "
              "Милко Милка Милчо Милица Райна Райчо Райко Рая Раяна Рангел Рафаел Рафаил Руслан Руси Руска"),
    (11, 11): ("St Menas", "Виктор Виктория Вики Мина Минчо Минка Минко"),
    (11, 14): ("St Philip", "Филип Филипа Фильо"),
    (11, 16): ("St Matthew", "Матей"),
    (11, 24): ("St Catherine", "Екатерина Катерина Катя Катрин"),
    (11, 25): ("St Clement", "Климент Климентина Клементина"),
    (11, 26): ("St Stylianos", "Стилян Стиляна Стилиян Стилияна Стелян Стела Щерьо"),
    (11, 30): ("Andreevden", "Андрей Андреа Андрея Андриан Андриана Андрейка Първан"),
    (12, 4): ("St Barbara", "Варвара Барбара"),
    (12, 5): ("St Sabbas", "Сава Савка Савчо Савин Савина Събин Събина Съби Сабина"),
    (12, 6): ("Nikulden", "Николай Никола Николина Николета Никол Ники Кольо"),
    (12, 9): ("St Anna", "Анна Ана Ани Анка Анета Анелия Анита Аня"),
    (12, 12): ("St Spyridon", "Спиридон Спиро"),
    (12, 14): ("St Leucius", "Снежана Снежа Снежка Снежина Белослава Белослав Белчо"),
    (12, 15): ("St Eleutherius", "Свобода"),
    (12, 17): ("St Daniel", "Данаил Даниел Даниела Дани Данислав"),
    (12, 20): ("Ignazhden", "Игнат Искра Искрен Пламен Пламена"),
    (12, 22): ("St Anastasia", "Анастасия Ася Сия Сияна Сийка"),
    (12, 23): ("St Naum", "Наум"),
    (12, 24): ("St Eugenia", "Евгения Евгени Евгений Жени Женя"),
    (12, 25): ("Koleda", "Христо Христина Христиан Христиана Християн Християна Христин Христомир Ицо "
               "Радослав Радослава Радомир Радомира Радина Радка Радко Рада Радо Емануил Емануел Емануела"),
    (12, 26): ("Sts Joseph and David", "Йосиф Давид"),
    (12, 27): ("Stefanovden", "Стефан Стефана Стефанка Стефи Стефани Стефания Стефка Стефко Стефчо Стоян Стояна Стоянка "
               "Стойчо Стойко Стойна Стоил Стоилка Стоимен Стоичко Станимир Станимира Станислав Станислава "
               "Станко Станка Станчо Стана Стамен Стамена Венцислав Венцислава Венци Венчо Цанко Цанка Цонко "
               "Цонка Запрян"),
}

#: Days from Orthodox Easter Sunday -> the feast, and the names that celebrate it.
MOVABLE: dict[int, tuple[str, str]] = {
    -43: ("Todorovden", "Тодор Тодора Тодорка Теодор Теодора Дора Тошо Тотьо Тотка Тотко"),
    -8: ("Lazarovden", "Лазар Лазарина Лазарка"),
    -7: ("Tsvetnitsa", "Цветан Цветана Цветанка Цвета Цветелин Цветелина Цветомир Цветомира Цветослав Цветослава "
         "Цветко Цветка Цеца Цецо Цвети Маргарита Маргарит Роза Росен Росица Росина Ралица Лилия Лили "
         "Лиляна Виолета Калина Калин Камелия Невена Невен Невяна Явор Явора Ясен Ясена Елица Дилян Диляна "
         "Детелина Здравко Здравка Иглика Аглика Божура Върбан Върбинка Гергинка Далия Жасмина Ясмина Карамфил "
         "Карамфила Латинка Лора Малина Ружа Теменужка Трендафил Фиданка Ягода Люляна"),
    0: ("Velikden", "Велико Велика Величко Величка Велко Велка Велин Велина Велислав Велислава Велизар Велизара "
        "Велимир Велимира Вили Паскал"),
    5: ("Bright Friday", "Живко Живка"),
    39: ("Spasovden", "Спас Спаска Спасимир Спасимира Спасена Сотир"),
    63: ("All Bulgarian Saints", "Румен Румяна Асен Крум Чавдар Аспарух"),
}

#: Spellings no letter-by-letter rule gives, by the name they are.
ALSO = {
    "Александър": "aleksander alexander aleksandur alexandre", "Георги": "george", "Петър": "peter",
    "Стефан": "stephan stephen", "Стефани": "stephanie", "Михаил": "michael", "Михаела": "michaela",
    "Николай": "nicholas nicolas nikolas", "Тодор": "theodor", "Теодор": "theodore", "Теодора": "theodora",
    "Елизабет": "elizabeth", "Елисавета": "elizaveta", "Кирил": "cyril", "Димитър": "dimiter dimitur dimitri",
    "София": "sofia sophia", "Йосиф": "joseph josif iosif", "Йоан": "johan", "Ивайло": "ivaylo",
    "Росен": "rossen", "Веселин": "vesselin", "Веселина": "vesselina", "Росица": "rossitsa rossitza",
    "Анна": "anna", "Матей": "matthew", "Антон": "anthony", "Андрей": "andrew", "Емилия": "emily",
    "Виолета": "violetta", "Димитрия": "dimitria", "Самуил": "samuel", "Косьо": "kosio kossio",
    "Любо": "lubo", "Гергана": "gerganna", "Илиян": "ilian iliyan", "Марк": "mark",
}

#: Spellings the rules give that are another name's: Jana is Yana, not Zhana.
NOT = {"Жан": "jan", "Жана": "jana", "Божан": "bojan", "Божана": "bojana", "Кънчо": "kuncho cuncho"}

#: How each letter is written in Latin letters, the usual way first (`vcard.latin`).
_WAYS = {
    "в": "v w", "ж": "zh j", "й": "y i j", "к": "k c", "ф": "f ph", "х": "h ch", "ц": "ts tz c",
    "ъ": "a u", "ю": "yu iu ju u", "я": "ya ia ja q", "ь": "y i j", "щ": "sht", "ш": "sh", "ч": "ch",
}

#: Words in front of a first name that are not it.
_TITLES = {"dr", "mr", "mrs", "ms", "miss", "prof", "adv", "advokat", "eng", "ing", "dj", "sir", "father", "uncle",
           "aunt", "chicho", "lelya", "lelia", "lelq", "bate", "bai", "baba", "babi", "dyado", "diado", "vuicho",
           "kaka", "gospodin", "д-р", "др", "г-н", "г-жа", "проф", "адв", "инж", "чичо", "леля", "бате", "бай",
           "баба", "дядо", "вуйчо", "кака", "отец"}

_SURNAME = re.compile(r"(?:[oe]v|[oe]va|[oe]ff|[st]ki|[st]ka|ов|ев|ова|ева|ски|ска|шки|шка|чки|чка)$")
_CYRILLIC = re.compile(r"[а-яѝ]", re.I)


# --- the days --------------------------------------------------------------------------------


def easter(year: int) -> date:
    """Orthodox Easter Sunday, in today's calendar (Meeus's Julian rule, right for 1900 to 2099)."""
    d = (19 * (year % 19) + 15) % 30
    e = (2 * (year % 4) + 4 * (year % 7) - d + 34) % 7
    month, day = divmod(d + e + 114, 31)
    return date(year, month, day + 1) + timedelta(days=13)


def feasts(day: date) -> list[tuple[str, tuple[str, ...]]]:
    """The feasts on a day, each with its names. A movable one may meet one with a date."""
    found = [FIXED.get((day.month, day.day)), MOVABLE.get((day - easter(day.year)).days)]
    return [(name, tuple(dict.fromkeys(names.split()))) for name, names in (f for f in found if f)]


@lru_cache(maxsize=2048)
def spellings(name: str) -> frozenset[str]:
    """A name in Cyrillic and in the ways it is written in Latin letters, all in lower case."""
    low = name.lower()
    ways = []
    for n, letter in enumerate(low):
        said = _WAYS.get(letter, "").split() or [vcard.latin(letter)]
        if letter == "с" and 0 < n < len(low) - 1:
            said = ["s", "ss"]
        if low[n:n + 2] == "кс":
            said = ["ks", "x"]
        elif letter == "с" and low[n - 1:n] == "к":
            said = [""]
        if letter == "и" and low[n + 1:n + 2] in ("я", "й"):
            said = ["i", ""] if low[n + 1:n + 2] == "я" else ["i"]
        ways.append(said)
    out = {"".join(one) for one in itertools.product(*ways)}
    out |= {low, vcard.latin(low)} | set(ALSO.get(name, "").split())
    # A contact's name is read with its marks off, which makes й an и, so both are here.
    return frozenset((out | {vcard.normalise(one) for one in out}) - set(NOT.get(name, "").split()))


# --- whose name ------------------------------------------------------------------------------


def words_of(name: str) -> list[str]:
    """A card's name as words in lower case, its first name first: titles are passed over, and
    "Petrov, Stefan" is Stefan Petrov."""
    if name.count(",") == 1:
        last, first = name.split(",")
        name = f"{first} {last}" if first.strip() else last
    words = [w for w in re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", vcard.normalise(name))]
    while len(words) > 1 and words[0] in _TITLES:
        words.pop(0)
    return words


def is_bulgarian(card: dict, words: list[str]) -> bool:
    """Whether something on a card says its person is Bulgarian (the module says what)."""
    if any(_CYRILLIC.search(w) for w in words) or any(_SURNAME.search(w) for w in words[1:]):
        return True
    if any(re.sub(r"[^\d+]", "", p).startswith(("+359", "00359")) for p in card.get("phones") or []):
        return True
    return any(str(e).lower().rstrip(">").endswith(".bg") for e in card.get("emails") or [])


def celebrates(card: dict, names: frozenset[str] | set[str], bulgarian_book: bool) -> bool:
    """Whether a contact's first name is one of these spellings, and the day is theirs to keep."""
    words = words_of(card.get("name") or "")
    if not words or words[0].split("-")[0] not in names:
        return False
    if vcard.normalise(card.get("name") or "") == vcard.normalise(card.get("company") or ""):
        return False  # a firm's own card
    return is_bulgarian(card, words) or (len(words) == 1 and bulgarian_book)


def in_touch(card: dict, day: date) -> bool:
    """Whether the person is really in touch with them: a relationship he wrote down, or
    something with both of them on it in the last year."""
    if card.get("relationship"):
        return True
    try:
        latest = datetime.fromisoformat(card.get("latest") or "")
    except ValueError:
        return False
    if latest.tzinfo is not None:
        latest = latest.astimezone(timezone.utc)
    return latest.date() >= day - timedelta(days=IN_TOUCH_DAYS)


def _shown(card: dict) -> dict:
    return {"name": card["name"], "company": card.get("company") or "", "contact_id": card["id"]}


def of_day(day: date, cards: list[dict], bulgarian_book: bool) -> dict | None:
    """A day's name days: the feasts anybody of his keeps, who to name, and the rest."""
    found: dict[str, dict] = {}
    names: list[str] = []
    for feast, celebrated in feasts(day):
        spelled = set().union(*(spellings(one) for one in celebrated))
        theirs = [c for c in cards if celebrates(c, spelled, bulgarian_book)]
        if theirs:
            names.append(feast)
            found.update({c["id"]: c for c in theirs})
    if not found:
        return None
    ordered = sorted(found.values(), key=lambda c: (not in_touch(c, day), -float(c.get("value") or 0),
                                                    vcard.normalise(c["name"])))
    # Two cards of the same person, by the whole name, are one line.
    seen: set[str] = set()
    people = []
    for card in ordered:
        key = " ".join(words_of(card["name"]))
        if len(key.split()) > 1 and key in seen:
            continue
        seen.add(key)
        people.append(card)
    close = sum(1 for c in people if in_touch(c, day))
    named = max(min(close, MOST), min(LEAST, len(people)))
    if len(people) == named + 1:
        named += 1  # a fold that holds one name costs more than the name
    return {"feast": " and ".join(names), "people": [_shown(c) for c in people[:named]],
            "more": [_shown(c) for c in people[named:]]}


def gather(who, days: dict[str, date]) -> dict:
    """The name days of the days given, by their keys, and whether they are for this person."""
    from .synapse.sources import contacts

    wanted = sorted({way for day in days.values() for _feast, names in feasts(day)
                     for name in names for way in spellings(name)})
    book = contacts.with_a_name_of(str(who.user_id), who.org_id or "", wanted)
    mostly = book["bulgarian"] * 3 >= book["cards"] > 0
    cards = [c for c in book["found"] if not c["me"]]
    return {"on": mostly, "days": {key: of_day(day, cards, mostly) for key, day in days.items()}}
