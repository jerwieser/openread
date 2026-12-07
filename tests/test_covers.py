from catalogue.clients.wikidata import cover_of, cover_url


def image(name: str, of: str) -> dict:
    return {"of": {"value": of}, "image": {"value": f"https://commons.wikimedia.org/wiki/Special:FilePath/{name}"}}


def test_an_edition_cover_beats_a_portrait():
    def run(_query: str) -> list[dict]:
        return [image("Jane_Austen.jpg", "2"), image("Pride_and_Prejudice_cover.jpg", "1"), image("Map.jpg", "1")]

    url = cover_of("Q170583", run)
    assert url is not None
    assert "Pride_and_Prejudice_cover.jpg" in url
    assert url.endswith("?width=500")


def test_a_portrait_is_not_a_cover():
    def run(_query: str) -> list[dict]:
        return [image("Jane_Austen.jpg", "2")]

    assert cover_of("Q170583", run) is None
    assert cover_of("not-an-item", run) is None


def test_cover_url_uses_wikidata_when_there_is_no_open_library_picture():
    def run(query: str) -> list[dict]:
        if "P648" in query:
            return [{"item": {"value": "http://www.wikidata.org/entity/Q8092"}, "ol": {"value": "OL1W"}}]
        if "P18" in query:
            assert "wd:Q8092" in query
            return [image("Emma_title_page.jpg", "2")]
        raise AssertionError(query)

    url = cover_url(item=None, ol_id="OL1W", title="Emma", author="Jane Austen", run=run)
    assert url is not None
    assert "Emma_title_page.jpg" in url


def test_cover_url_searches_by_title_and_author():
    def run(query: str) -> list[dict]:
        if "rdfs:label" in query:
            assert "Emma" in query
            return [
                {"item": {"value": "http://www.wikidata.org/entity/Q1"}, "author": {"value": "Someone Else"}},
                {"item": {"value": "http://www.wikidata.org/entity/Q8092"}, "author": {"value": "Jane Austen"}},
            ]
        return [image("Emma_cover.jpg", "1")]

    url = cover_url(item=None, ol_id=None, title="Emma", author="Jane Austen", run=run)
    assert url is not None
    assert "Emma_cover.jpg" in url
