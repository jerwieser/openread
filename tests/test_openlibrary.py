import json

import pytest

from catalogue.clients.openlibrary import Unavailable, get_json


def test_a_dropped_connection_is_tried_again(monkeypatch):
    calls = {"n": 0}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"docs": [{"name": "Jane Austen"}]}'

    def urlopen(request, timeout=0):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("[SSL: UNEXPECTED_EOF_WHILE_READING]")
        return Response()

    monkeypatch.setattr("catalogue.clients.openlibrary.urllib.request.urlopen", urlopen)
    monkeypatch.setattr("catalogue.clients.openlibrary.time.sleep", lambda _seconds: None)

    assert get_json("https://openlibrary.org/search/authors.json", {"q": "Jane Austen"}) == {
        "docs": [{"name": "Jane Austen"}]
    }
    assert calls["n"] == 2


def test_a_connection_that_keeps_dropping_is_reported(monkeypatch):
    monkeypatch.setattr("catalogue.clients.openlibrary.time.sleep", lambda _seconds: None)

    def urlopen(request, timeout=0):
        raise OSError("[SSL: UNEXPECTED_EOF_WHILE_READING]")

    monkeypatch.setattr("catalogue.clients.openlibrary.urllib.request.urlopen", urlopen)
    with pytest.raises(Unavailable, match="UNEXPECTED_EOF"):
        get_json("https://openlibrary.org/search/authors.json", {"q": "Jane Austen"})


def test_a_cut_off_body_is_tried_again(monkeypatch):
    bodies = iter([b"{", json.dumps({"ok": True}).encode()])

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return next(bodies)

    monkeypatch.setattr("catalogue.clients.openlibrary.urllib.request.urlopen", lambda *args, **kwargs: Response())
    monkeypatch.setattr("catalogue.clients.openlibrary.time.sleep", lambda _seconds: None)
    assert get_json("https://openlibrary.org/search.json") == {"ok": True}
