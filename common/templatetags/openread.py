from django import forms, template

from common.languages import language_name

register = template.Library()


@register.filter
def language(code: str) -> str:
    return language_name(code or "")


@register.filter
def surname(authors: str) -> str:
    """The last word of the first author: "Jane Austen, ..." becomes "Austen"."""
    first = (authors or "").split(",", 1)[0].strip()
    parts = first.split()
    return parts[-1] if parts else ""


def _cover_url(work) -> str:
    source = ""
    for expression in work.expressions.all():
        for edition in expression.editions.all():
            if edition.cover:
                return edition.cover.url
            if edition.cover_source and not source:
                source = edition.cover_source
    return source


def _excerpt(text: str, length: int = 280) -> str:
    words = (text or "").strip()
    if len(words) <= length:
        return words
    cut = words.rfind(" ", 0, length)
    return f"{words[: cut if cut > 0 else length]}…"


def _scene(slug: str) -> int:
    hashed = 0
    for character in slug:
        hashed = (hashed * 33 + ord(character)) & 0xFFFFFFFF
    return hashed % 6


@register.inclusion_tag("includes/track_card.html")
def track_card(track, showcase=False):
    """The track card from openread.cloud: covers on a shelf, then why the track exists."""
    stops = list(track.stops.all())
    shown = stops[:10]
    count = len(shown) or 1
    width = 26
    overlap = max(0.05, (1 - 88 / (count * width)) / 2)
    spread = max(0.02, min(overlap - 0.04, (1 - 94 / (count * width)) / 2))
    tilt = min(5, 24 / count)
    middle = (len(shown) - 1) / 2 if shown else 0
    covers = []
    for index, stop in enumerate(shown):
        offset = index - middle
        covers.append(
            {
                "src": _cover_url(stop.work),
                "rotate": f"{offset * tilt:.2f}",
                "z": 10 - round(abs(offset)),
            }
        )
    total = getattr(track, "book_count", None)
    if total is None:
        total = len(stops)
    year_from = getattr(track, "year_from", None)
    year_to = getattr(track, "year_to", None)
    span = f"{year_from} – {year_to}" if year_from and year_to and total > 1 else ""
    description = track.description or ""
    tagline = track.tagline or ""
    return {
        "track": track,
        "covers": covers,
        "more": max(total - len(shown), 0),
        "overlap": f"{overlap:.3f}",
        "spread": f"{spread:.3f}",
        "cover_width": width,
        "total": total,
        "span": span,
        "showcase": showcase,
        "tags": list(track.tags or [])[:3],
        "scene": _scene(track.slug),
        "tagline": tagline,
        "why": _excerpt(description) if description and description != tagline else "",
    }


@register.filter
def bootstrap(field):
    """Render a bound field with Bootstrap's form classes."""
    widget = field.field.widget
    css = "check" if isinstance(widget, forms.CheckboxInput) else "form-control"
    return field.as_widget(attrs={**widget.attrs, "class": css})
