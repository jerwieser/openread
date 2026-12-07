"""Open Library client. The data is CC0.

Open Library asks for a User-Agent and not to be hammered. A dropped connection, which shows up as
an SSL EOF, is tried again.
"""

import http.client
import json
import re
import time
import urllib.parse
import urllib.request

BASE = "https://openlibrary.org"
USER_AGENT = "OpenRead/1.0 (+https://github.com/jerwieser/openread)"
SEARCH_FIELDS = "key,title,author_name,author_key,first_publish_year,cover_i,edition_count,language"
ATTEMPTS = 4


class Unavailable(Exception):
    """Open Library or Wikidata didn't answer, or not in time."""


def fetch(request: urllib.request.Request, timeout: float) -> bytes:
    """Read a response, trying again when the connection is dropped."""
    last: Exception | None = None
    for attempt in range(ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except (OSError, http.client.HTTPException) as error:
            last = error
            if attempt + 1 == ATTEMPTS:
                break
            time.sleep(0.4 * (2**attempt))
    raise Unavailable(str(last)) from last


def isbn13(value: str) -> str | None:
    """Convert an ISBN-10 or ISBN-13 to ISBN-13."""
    digits = value.replace("-", "").upper()
    if re.fullmatch(r"97[89]\d{10}", digits):
        return digits
    if re.fullmatch(r"\d{9}[\dX]", digits):
        core = "978" + digits[:9]
        check = (10 - sum(int(digit) * (1 if index % 2 == 0 else 3) for index, digit in enumerate(core)) % 10) % 10
        return core + str(check)
    return None


def get_json(url: str, params: dict | None = None, timeout: float = 20) -> dict:
    full = url + (f"?{urllib.parse.urlencode(params)}" if params else "")
    request = urllib.request.Request(
        full,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json", "Connection": "close"},
    )
    # fetch already retries a dropped connection; a body cut off mid-way is tried once more
    try:
        return json.loads(fetch(request, timeout))
    except json.JSONDecodeError:
        try:
            return json.loads(fetch(request, timeout))
        except json.JSONDecodeError as error:
            raise Unavailable(str(error)) from error
