"""Colour fields for a track card. A blank choice follows the slug, so the catalogue
is coloured before anyone picks one."""

PHOTO = "photo"

BACKDROPS = (
    ("citrine", "Citrine"),
    ("lagoon", "Lagoon"),
    ("iris", "Iris"),
    ("ember", "Ember"),
    ("canopy", "Canopy"),
    ("aurora", "Aurora"),
    ("saffron", "Saffron"),
    ("glacier", "Glacier"),
)

_IDS = {key for key, _name in BACKDROPS}


def for_track(track) -> str:
    chosen = (getattr(track, "backdrop", "") or "").strip()
    if chosen == PHOTO and getattr(track, "image", None):
        return PHOTO
    if chosen in _IDS:
        return chosen
    hashed = 0
    for character in track.slug or "":
        hashed = (hashed * 33 + ord(character)) & 0xFFFFFFFF
    ids = [key for key, _name in BACKDROPS]
    return ids[hashed % len(ids)]


def choices_for(track) -> list[tuple[str, str]]:
    options = list(BACKDROPS)
    if getattr(track, "image", None):
        options.append((PHOTO, "Your picture"))
    return options
