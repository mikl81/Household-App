"""Sorts a Google entry into one of the app's six kinds, from its words. Nothing leaves the server.

The rules run from the surest sign to the weakest, and an entry with no sign at all is an event.
When one is wrong, people change the item's kind and the import follows them (importing.py).
"""
import re

from app.modules.calendar.models import ItemType

E, T, R, C, B, I = ItemType.event, ItemType.task, ItemType.errand, ItemType.chore, ItemType.bill, ItemType.income

NAMES = {
    "event": E, "events": E, "task": T, "tasks": T, "to do": T, "todo": T, "to-do": T, "to dos": T, "to-dos": T,
    "reminder": T, "reminders": T, "errand": R, "errands": R, "chore": C, "chores": C, "bill": B, "bills": B, "income": I,
}


def _any(*words: str) -> re.Pattern:
    return re.compile(rf"\b(?:{'|'.join(words)})\b", re.I)


def _starts(*words: str) -> re.Pattern:
    return re.compile(rf"^(?:{'|'.join(words)})\b", re.I)


_LABEL = re.compile(r"^\s*[#\[(]?\s*([a-z][a-z -]{2,9}?)\s*[\])]?\s*[:\-–]\s+(?=\S)", re.I)

# Checked in this order; the first match decides.
RULES: list[tuple[re.Pattern, ItemType]] = [
    (_starts("pay (?!day|period|review)"), B),
    (_starts("pick ?up", "drop ?off", "buy", "return", "grab", "get (?:gas|groceries|stamps|milk)", "shop for"), R),
    (_starts(
        "clean", "vacuum", "mop", "sweep", "dust", "tidy", "wash", "mow", "rake", "shovel", "weed", "feed", "fold",
        "water (?!park|polo|aerobics|bill)", "walk the", "take out", "empty the", "load the", "unload", "make (?:the |your )?beds?",
        "change (?:the )?(?:sheets|litter|bedding)", "scrub", "wipe", "cook",
    ), C),
    # What an entry ends in says most: "book club", "budget meeting", "trash talk game".
    (re.compile(
        r"\b(?:meeting|party|club|class|practice|game|match|lesson|fair|concert|recital|rehearsal|birthday|"
        r"anniversary|wedding|dinner|lunch|brunch|breakfast|interview|conference|holiday|vacation|trip|tour|show)$", re.I,
    ), E),
    (_starts(
        "call (?!with)", "email", "text", "schedule", "book (?!club|fair|signing)", "renew", "file", "submit", "finish",
        "fix", "repair", "order", "sign ?up", "register", "send", "prepare", "prep", "pack", "plan", "write", "cancel",
        "update", "check (?!-?in|-?out)", "install", "remember", "remind", "apply", "research", "replace", "print", "set ?up",
    ), T),
    (_any(
        "pay ?checks?", "pay ?day(?! loans?)", "payroll(?! tax(?:es)?)", "salary(?! review)", "wages", "get paid",
        "direct deposit(?! form)", "income(?! tax(?:es)?)",
    ), I),
    (_any(
        "(?<!uncle )(?<!with )(?<!aunt )bill(?:s)? (?:due|payment)", "mortgage", "rent (?:due|payment)", "payment", "premium",
        "invoice", "tuition", "hoa", "(?:insurance|loan|tax|taxes|card|subscription|membership) due", "dues", "autopay",
        "(?:electric|electricity|power|water|gas|internet|wifi|phone|cable|sewer|utility|utilities|credit card|medical) bills?",
    ), B),
    (re.compile(r"^rent$", re.I), B),
    (_any(
        "appointment", "appt", "dentist", "doctor", "dr", "vet", "orthodontist", "checkup", "check-up", "therapy", "meeting",
        "party", "birthday", "flight", "concert", "festival", "church", "practice", "lesson", "camp", "visit", "visiting",
    ), E),
    (_any(
        "chores?", "laundry", "dishes", "dishwasher", "vacuuming", "mopping", "trash", "garbage", "recycling", "bins",
        "lawn", "litter ?box", "cleaning", "housework", "yard ?work",
    ), C),
    (_any(
        "errands?", "groceries", "grocery", "shopping", "pharmacy", "prescription", "post office", "dry cleaning",
        "dry cleaners", "costco", "oil change", "car wash", "pick ?up", "drop ?off",
    ), R),
    (_any("due", "deadline", "to-?do", "reminder", "homework", "paperwork"), T),
]
PLAIN = RULES[:3]  # titles that open with paying, fetching or cleaning


def label(title: str) -> tuple[ItemType | None, str]:
    """A kind written in front by hand, as in "Chore: dishes", and the title without it."""
    found = _LABEL.match(title)
    kind = NAMES.get(found[1].strip().lower()) if found else None
    return (kind, title[found.end():].strip()) if kind else (None, title)


def sort(title: str, calendar: str = "", guests: bool = False) -> ItemType:
    """The kind for a title (without its label), the name of the calendar it is in, and whether others are invited."""
    if by_calendar := NAMES.get(calendar.strip().lower()):
        return by_calendar
    title = title.strip()
    if guests:
        # People in a household invite each other to "Pay rent" too, but most entries with guests are get-togethers.
        return next((kind for pattern, kind in PLAIN if pattern.search(title)), E)
    fallback = B if amount_cents(title) else E  # "Netflix $15.99"
    return next((kind for pattern, kind in RULES if pattern.search(title)), fallback)


_AMOUNT = re.compile(r"\$\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{2}))?(?!\d)")


def amount_cents(*texts: str) -> int | None:
    """The first dollar amount written in the title or the notes."""
    for text in texts:
        if found := _AMOUNT.search(text):
            return (int(found[1].replace(",", "")) * 100 + int(found[2] or 0)) or None
    return None


# For the categories a household starts with, as long as it still has them.
_CATEGORIES = [
    ("housing", _any("rent", "mortgage", "hoa", "home insurance", "property tax(?:es)?")),
    ("transport", _any("car", "auto", "vehicle", "toll", "parking")),
    ("kids", _any("tuition", "daycare", "school", "childcare", "camp")),
    ("utilities", _any(
        "electric(?:ity)?", "power", "water", "gas", "internet", "wifi", "phone", "cable", "sewer", "trash", "utility", "utilities",
    )),
    ("fun", _any("netflix", "spotify", "hulu", "disney", "youtube", "gym")),
]


def category(title: str, names: list[str]) -> str | None:
    """The household's budget category for a bill, when its title makes that plain. Names are in small letters."""
    for name in names:
        if re.search(rf"\b{re.escape(name)}\b", title, re.I):
            return name
    return next((name for name, words in _CATEGORIES if name in names and words.search(title)), None)
