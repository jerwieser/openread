"""Open Library client. The data is CC0.

Open Library asks for a User-Agent and not to be hammered.
"""

import http.client
import json
import urllib.parse
import urllib.request

BASE = "https://openlibrary.org"
USER_AGENT = "OpenRead/1.0 (+https://github.com/jerwieser/openread)"
SEARCH_FIELDS = "key,title,author_name,author_key,first_publish_year,cover_i,edition_count,language"


class Unavailable(Exception):
    """Open Library or Wikidata didn't answer, or not in time."""


def get_json(url: str, params: dict | None = None, timeout: float = 20) -> dict:
    full = url + (f"?{urllib.parse.urlencode(params)}" if params else "")
    request = urllib.request.Request(full, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except (OSError, http.client.HTTPException, json.JSONDecodeError) as error:
        raise Unavailable(str(error)) from error
