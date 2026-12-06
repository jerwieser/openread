"""Wikidata titles for works, looked up in batches. The data is CC0."""

import http.client
import json
import re
import urllib.parse
import urllib.request
from collections.abc import Callable

from catalogue.clients.openlibrary import USER_AGENT, Unavailable
from common.languages import LANGUAGE_CODE, main_language

SPARQL = "https://query.wikidata.org/sparql"
NOT_LANGUAGES = {"mul", "und", "zxx"}


def query(text: str, timeout: float = 8) -> list[dict]:
    """Run a SPARQL query, sent as a form so a long list of works fits."""
    data = urllib.parse.urlencode({"query": text, "format": "json"}).encode()
    request = urllib.request.Request(
        SPARQL, data=data, headers={"User-Agent": USER_AGENT, "Accept": "application/sparql-results+json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)["results"]["bindings"]
    except (OSError, http.client.HTTPException, json.JSONDecodeError, KeyError) as error:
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
