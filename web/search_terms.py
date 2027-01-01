"""Fixed search terms for the toddler view: an emoji tile and the words it matches. Pure data, no I/O."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SearchTerm:
    id: str                   # url-safe key, lower case: "dog"
    emoji: str                # "🐶"
    label: str                # i18n key shown under the emoji: "Dog"
    words: tuple[str, ...]    # matching words
    image: str = ""           # optional picture under /static/search/, shown instead of the emoji


SEARCH_TERMS: tuple[SearchTerm, ...] = (
    SearchTerm("dog", "🐶", "Dog", ("dog", "puppy")),
    SearchTerm("baby", "👶", "Baby", ("baby", "babies")),
    SearchTerm("cat", "🐱", "Cat", ("cat", "kitten")),
    SearchTerm("bus", "🚌", "Bus", ("bus",)),
    SearchTerm("car", "🚗", "Car", ("car",)),
    SearchTerm("nature", "🌳", "Nature", ("nature", "forest", "animals")),
    SearchTerm("nursery", "🖍", "Nursery", ("nursery", "lullaby")),   # not a teddy: that reads as Bear
    SearchTerm("school", "🏫", "School", ("school",)),
    SearchTerm("park", "🛝", "Park", ("park", "playground")),
    SearchTerm("pig", "🐷", "Pig", ("pig", "piglet", "peppa")),
    SearchTerm("bed", "🛏️", "Bed", ("bed", "bedtime")),
    SearchTerm("doctor", "🩺", "Doctor", ("doctor", "doctors", "nurse", "hospital")),
    SearchTerm("monkey", "🐵", "Monkey", ("monkey", "ape", "chimp")),
    SearchTerm("dentist", "🦷", "Dentist", ("dentist", "teeth", "toothbrush")),
    SearchTerm("potty", "🚽", "Potty", ("potty", "toilet")),
    SearchTerm("swimming", "🏊", "Swimming", ("swimming", "swim", "pool")),
    SearchTerm("splash", "💦", "Splash", ("splash", "puddle", "puddles")),
    SearchTerm("vegan", "🥦", "Vegan", ("vegan", "plant-based", "veggie", "veggies")),
    SearchTerm("sandpit", "🪣", "Sandpit", ("sandpit", "sandbox", "sand pit"),
               image="/static/search/sandpit.png"),
    SearchTerm("beach", "🏖️", "Beach", ("beach", "seaside")),
    SearchTerm("bath", "🛁", "Bath", ("bath", "bathtime", "bath time")),
    SearchTerm("horse", "🐴", "Horse", ("horse", "pony", "ponies")),
    # There is no sea horse emoji: the tile shows a picture, with a fish as the fallback.
    SearchTerm("seahorse", "🐠", "Sea horse", ("seahorse", "sea horse"),
               image="/static/search/seahorse.png"),
    SearchTerm("recycling", "♻️", "Recycling", ("recycling", "recycle", "recycled")),
    SearchTerm("bear", "🐻", "Bear", ("bear", "bears", "teddy")),
    SearchTerm("lion", "🦁", "Lion", ('lion', 'lions')),
    SearchTerm("elephant", "🐘", "Elephant", ('elephant', 'elephants')),
    SearchTerm("giraffe", "🦒", "Giraffe", ('giraffe', 'giraffes')),
    SearchTerm("duck", "🦆", "Duck", ('duck', 'ducks', 'duckling')),
    SearchTerm("chicken", "🐔", "Chicken", ('chicken', 'chick', 'hen')),
    SearchTerm("cow", "🐮", "Cow", ('cow', 'cows', 'moo')),
    SearchTerm("sheep", "🐑", "Sheep", ('sheep', 'lamb')),
    SearchTerm("rabbit", "🐰", "Rabbit", ('rabbit', 'bunny', 'bunnies')),
    SearchTerm("frog", "🐸", "Frog", ('frog', 'frogs')),
    SearchTerm("penguin", "🐧", "Penguin", ('penguin', 'penguins')),
    SearchTerm("shark", "🦈", "Shark", ('shark', 'sharks')),
    SearchTerm("dinosaur", "🦕", "Dinosaur", ('dinosaur', 'dinosaurs', 'dino')),
)

_ID_RE = re.compile(r"[a-z0-9-]+")
_BY_ID = {t.id: t for t in SEARCH_TERMS}
if len(_BY_ID) != len(SEARCH_TERMS) or not all(_ID_RE.fullmatch(i) for i in _BY_ID):
    raise ValueError("SEARCH_TERMS ids must be unique and match [a-z0-9-]+")

# One regex per term: whole word, optional s/es suffix. Words are escaped; no user text enters it.
_PATTERNS = {
    t.id: re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w) for w in t.words) + r")(?:e?s)?(?!\w)", re.IGNORECASE)
    for t in SEARCH_TERMS
}


def term_by_id(term_id: str) -> SearchTerm | None:
    return _BY_ID.get(term_id)


def matches(term: SearchTerm, video: dict) -> bool:
    """True when the video's title or channel name holds one of the term's words as a whole word."""
    pattern = _PATTERNS[term.id]
    return any(pattern.search(video.get(k) or "") for k in ("title", "channel_name"))
