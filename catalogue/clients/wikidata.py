"""Wikidata titles for works, looked up in batches. The data is CC0."""

import json
import re
import urllib.parse
import urllib.request
from collections.abc import Callable

from catalogue.clients.openlibrary import USER_AGENT, Unavailable, fetch
from common.languages import LANGUAGE_CODE, main_language

SPARQL = "https://query.wikidata.org/sparql"
NOT_LANGUAGES = {"mul", "und", "zxx"}
# A file name that says the picture is a cover or a title page. A work's own picture is often a portrait.
COVERISH = re.compile(
    r"cover|title.?page|titelblad|titelseite|first.?edition|front|jacket|omslag|couverture|umschlag|portada|copertina",
    re.IGNORECASE,
)


def query(text: str, timeout: float = 60) -> list[dict]:
    """Run a SPARQL query, sent as a form so a long list of works fits."""
    data = urllib.parse.urlencode({"query": text, "format": "json"}).encode()
    request = urllib.request.Request(
        SPARQL,
        data=data,
        headers={"User-Agent": USER_AGENT, "Accept": "application/sparql-results+json", "Connection": "close"},
    )
    try:
        return json.loads(fetch(request, timeout))["results"]["bindings"]
    except (json.JSONDecodeError, KeyError) as error:
        raise Unavailable(str(error)) from error


def _item(row: dict) -> str:
    return row["item"]["value"].rsplit("/", 1)[-1]


def items_of_ol_works(ol_ids: list[str], run: Callable[[str], list[dict]] = query) -> dict[str, str]:
    """Return the Wikidata items that name these Open Library works, { ol_id: item }, 100 per query."""
    ol_ids = [ol for ol in ol_ids if re.fullmatch(r"OL\d+W", ol)]
    found: dict[str, str] = {}
    for start in range(0, len(ol_ids), 100):
        values = " ".join(f'"{ol}"' for ol in ol_ids[start : start + 100])
        for row in run(f"SELECT ?item ?ol WHERE {{ VALUES ?ol {{ {values} }} ?item wdt:P648 ?ol }}"):
            found.setdefault(row["ol"]["value"], _item(row))
    return found


def _literal(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def cover_of(item: str, run: Callable[[str], list[dict]] = query) -> str | None:
    """Return a Wikimedia Commons cover, 500 pixels wide.

    An edition's picture (P18 of a P747 edition) comes first. The work's own picture counts only
    when its file name says it is a cover: otherwise it is often a portrait or an illustration.
    """
    if not re.fullmatch(r"Q\d+", item):
        return None
    rows = run(
        f"SELECT ?image ?of WHERE {{ {{ wd:{item} wdt:P747 ?edition . ?edition wdt:P18 ?image BIND(1 AS ?of) }}"
        f" UNION {{ wd:{item} wdt:P18 ?image BIND(2 AS ?of) }} }}"
    )
    found = []
    for row in rows:
        filename = urllib.parse.unquote(row["image"]["value"].rsplit("/", 1)[-1])
        found.append((int(row["of"]["value"]), filename))
    editions = sorted(name for of, name in found if of == 1)
    named = [name for name in editions if COVERISH.search(name)]
    own = [name for of, name in found if of == 2 and COVERISH.search(name)]
    name = next(iter([*named, *editions, *own]), None)
    if name is None:
        return None
    return f"https://commons.wikimedia.org/wiki/Special:FilePath/{urllib.parse.quote(name)}?width=500"


def item_by_title(
    title: str, author: str, language: str = "en", run: Callable[[str], list[dict]] = query
) -> str | None:
    """Return the Wikidata item with this title whose author matches, if there is one."""
    surname = author.split()[-1].casefold() if author.strip() else ""
    if not title.strip() or not surname:
        return None
    languages = [language] if re.fullmatch(r"[a-z]{2,3}", language) else ["en"]
    if "en" not in languages:
        languages.append("en")
    labels = " UNION ".join(f'{{ ?item rdfs:label "{_literal(title)}"@{code} }}' for code in languages)
    rows = run(
        "SELECT ?item ?author WHERE { "
        f"{{ {labels} }} "
        'OPTIONAL { ?item wdt:P50 ?person . ?person rdfs:label ?author FILTER(LANG(?author) = "en") } '
        "} LIMIT 20"
    )
    for row in rows:
        if surname in row.get("author", {}).get("value", "").casefold():
            return _item(row)
    return None


def cover_url(
    *,
    item: str | None,
    ol_id: str | None,
    title: str,
    author: str,
    language: str = "en",
    run: Callable[[str], list[dict]] = query,
) -> str | None:
    """A Commons cover for this work: its Wikidata item, else the Open Library id, else the title."""
    found = item if item and re.fullmatch(r"Q\d+", item) else None
    if found is None and ol_id:
        found = items_of_ol_works([ol_id], run).get(ol_id)
    if found is None:
        found = item_by_title(title, author, language, run)
    return cover_of(found, run) if found else None


def labels(items: list[str], run: Callable[[str], list[dict]] = query) -> dict[str, dict[str, str]]:
    """Return each item's label per language: { item: { language: label } }, 100 items per query."""
    found: dict[str, dict[str, str]] = {}
    for start in range(0, len(items), 100):
        values = " ".join(f"wd:{item}" for item in items[start : start + 100])
        for row in run(f"SELECT ?item ?label WHERE {{ VALUES ?item {{ {values} }} ?item rdfs:label ?label }}"):
            language = row["label"].get("xml:lang", "").lower()
            if language and language not in NOT_LANGUAGES and LANGUAGE_CODE.fullmatch(language):
                found.setdefault(_item(row), {})[language] = row["label"]["value"]
    return found


def titles(items: list[str], run: Callable[[str], list[dict]] = query) -> dict[str, dict]:
    """Return each item's titles: { item: { language, titles: { language: title }, authors } }."""
    found: dict[str, dict] = {}
    for start in range(0, len(items), 100):
        values = " ".join(f"wd:{item}" for item in items[start : start + 100])
        originals: dict[str, dict] = {}
        rows = run(
            f"SELECT ?item ?original ?written ?by ?author WHERE {{ VALUES ?item {{ {values} }} "
            "OPTIONAL { ?item wdt:P1476 ?original } "
            'OPTIONAL { ?item wdt:P50 ?by . ?by rdfs:label ?author FILTER(LANG(?author) = "en") } '
            "OPTIONAL { ?item wdt:P407 ?language . "
            "OPTIONAL { ?language wdt:P218 ?one } OPTIONAL { ?language wdt:P219 ?two } "
            "BIND(COALESCE(?one, ?two) AS ?written) } }"
        )
        for row in rows:
            entry = originals.setdefault(_item(row), {"originals": [], "written": [], "authors": []})
            if "author" in row:
                author = (row["by"]["value"].rsplit("/", 1)[-1], row["author"]["value"])
                if author not in entry["authors"]:
                    entry["authors"].append(author)
            if "original" in row and row["original"].get("xml:lang"):
                pair = (main_language(row["original"]["xml:lang"]), row["original"]["value"])
                if pair not in entry["originals"]:
                    entry["originals"].append(pair)
            if "written" in row and main_language(row["written"]["value"]) not in entry["written"]:
                entry["written"].append(main_language(row["written"]["value"]))
        names_of = labels(items[start : start + 100], run)
        for item in set(originals) | set(names_of):
            entry = originals.get(item, {"originals": [], "written": [], "authors": []})
            names = names_of.get(item, {})
            given = dict(reversed(entry["originals"]))
            if entry["written"]:
                language = next((code for code in entry["written"] if code in given), entry["written"][0])
            else:
                language = entry["originals"][0][0] if entry["originals"] else None
            if language and language not in names and given.get(language):
                names[language] = given[language]
            found[item] = {"language": language, "titles": names, "authors": entry["authors"]}
    return found
