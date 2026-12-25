from __future__ import annotations

from rss_reader.models import normalize_feed_url
from rss_reader.suggestions import SUGGESTED_FEEDS, SuggestedFeed


def test_suggested_feed_catalog_is_complete_normalized_and_unique() -> None:
    assert len(SUGGESTED_FEEDS) == 19
    urls = [feed.url for feed in SUGGESTED_FEEDS]
    titles = [feed.title for feed in SUGGESTED_FEEDS]
    assert len(set(urls)) == len(urls)
    assert len(set(titles)) == len(titles)
    for feed in SUGGESTED_FEEDS:
        assert isinstance(feed, SuggestedFeed)
        assert feed.title and feed.title == feed.title.strip()
        assert feed.category and feed.category == feed.category.strip()
        assert len(feed.description) >= 20
        assert feed.description == feed.description.strip()
        assert feed.url.startswith("https://")
        assert normalize_feed_url(feed.url) == feed.url


def test_suggested_feed_catalog_covers_curated_areas() -> None:
    by_title = {feed.title: feed for feed in SUGGESTED_FEEDS}
    assert {feed.category for feed in SUGGESTED_FEEDS} == {
        "Aviação",
        "Ciência",
        "Engenharia Espacial",
        "Mecatrônica",
        "Hacking",
        "Engenharia",
        "Linux e Open Source",
        "Atualidades",
        "ENEM",
        "História",
        "Filosofia",
        "Geografia",
        "Geopolítica",
        "Tecnologia",
    }
    assert by_title["NASA · Image of the Day"].url == "https://science.nasa.gov/feed/apod-basic/"
    assert by_title["Agência Brasil · Educação"].category == "ENEM"
    assert by_title["Revista de História · USP"].category == "História"
    assert by_title["Caminhos de Geografia · UFU"].url == (
        "https://seer.ufu.br/index.php/caminhosdegeografia/gateway/plugin/WebFeedGatewayPlugin/rss2"
    )
    assert by_title["CISA · Alertas e avisos"].category == "Hacking"
    assert by_title["The Verge"].category == "Tecnologia"
    assert by_title["TechCrunch"].url == "https://techcrunch.com/feed/"
