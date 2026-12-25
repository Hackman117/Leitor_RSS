from __future__ import annotations

from pathlib import Path

import pytest

from rss_reader.errors import (
    DuplicateFeedError,
    FetchError,
    InvalidFeedError,
    RssError,
    ValidationError,
)
from rss_reader.local_backend import (
    LocalBackend,
    format_mark_all_message,
    format_refresh_message,
)
from rss_reader.models import RefreshReport
from rss_reader.storage import Storage


def rss_bytes(title: str, items: list[tuple[str, str, str]]) -> bytes:
    body = "".join(
        f"<item><guid>{guid}</guid><title>{item_title}</title>"
        f"<link>https://example.com/{guid}</link><description>{summary}</description>"
        f"<pubDate>Wed, 24 Dec 2026 12:00:00 GMT</pubDate></item>"
        for guid, item_title, summary in items
    )
    channel = f"<title>{title}</title><link>https://example.com/</link>" if title else ""
    return f'<?xml version="1.0"?><rss version="2.0"><channel>{channel}{body}</channel></rss>'.encode()


class FakeFetcher:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.responses: dict[str, bytes | Exception] = {}

    def fetch(self, raw_url: str) -> bytes:
        self.calls.append(raw_url)
        response = self.responses[raw_url]
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def storage(tmp_path: Path) -> Storage:
    db = Storage(tmp_path / "rss.sqlite")
    yield db
    db.close()


@pytest.fixture
def fetcher() -> FakeFetcher:
    return FakeFetcher()


@pytest.fixture
def backend(storage: Storage, fetcher: FakeFetcher) -> LocalBackend:
    return LocalBackend(storage, fetcher)


FEED_URL = "https://feeds.example.com/rss.xml"


def test_add_feed_persists_feed_and_articles(backend: LocalBackend, fetcher: FakeFetcher, rss_xml: bytes) -> None:
    fetcher.responses[FEED_URL] = rss_xml
    feed = backend.add_feed("  https://feeds.example.com/rss.xml#topo  ")

    assert feed.url == FEED_URL
    assert feed.title == "Ciência Hoje"
    assert feed.site_url == "https://ciencia.example.com/"
    assert feed.id
    assert fetcher.calls == [FEED_URL]

    assert backend.list_feeds() == [feed]
    articles = backend.list_articles()
    assert [a.title for a in articles] == ["Foguete reutilizável testado", "Robótica na indústria"]
    assert articles[0].feed_title == "Ciência Hoje"
    assert articles[0].categories == ("Espaço", "Engenharia")
    assert articles[0].image_url == "https://cdn.example.com/foguete.jpg"
    assert articles[0].read is False
    assert backend.unread_counts() == {feed.id: 2}


def test_add_feed_falls_back_to_hostname_when_feed_has_no_title(backend: LocalBackend, fetcher: FakeFetcher) -> None:
    fetcher.responses[FEED_URL] = rss_bytes("", [("g1", "Sem canal", "Resumo")])
    feed = backend.add_feed(FEED_URL)
    assert feed.title == "feeds.example.com"
    assert feed.site_url == ""


def test_add_feed_rejects_duplicate_before_fetching(backend: LocalBackend, fetcher: FakeFetcher, rss_xml: bytes) -> None:
    fetcher.responses[FEED_URL] = rss_xml
    backend.add_feed(FEED_URL)
    fetcher.responses[FEED_URL] = AssertionError("não deveria buscar novamente")

    with pytest.raises(DuplicateFeedError, match="já está cadastrada"):
        backend.add_feed("HTTPS://FEEDS.EXAMPLE.COM/rss.xml#outro")
    assert fetcher.calls == [FEED_URL]


def test_add_feed_validation_fetch_and_parse_errors_do_not_persist(backend: LocalBackend, fetcher: FakeFetcher) -> None:
    with pytest.raises(ValidationError):
        backend.add_feed("ftp://feeds.example.com/rss")
    assert fetcher.calls == []

    fetcher.responses[FEED_URL] = FetchError("A fonte respondeu com erro HTTP 500.")
    with pytest.raises(FetchError, match="HTTP 500"):
        backend.add_feed(FEED_URL)

    fetcher.responses[FEED_URL] = b"<html>sem feed</html>"
    with pytest.raises(InvalidFeedError):
        backend.add_feed(FEED_URL)
    assert backend.list_feeds() == []
    assert backend.list_articles() == []


def test_refresh_updates_metadata_adds_new_articles_and_preserves_read_state(
    backend: LocalBackend, fetcher: FakeFetcher
) -> None:
    fetcher.responses[FEED_URL] = rss_bytes("Canal", [("g1", "Antigo", "Resumo 1"), ("g2", "Estável", "Resumo 2")])
    backend.add_feed(FEED_URL)
    first = next(a for a in backend.list_articles() if a.guid == "g1")
    assert backend.set_read(first.id, True) is True

    fetcher.responses[FEED_URL] = rss_bytes(
        "Canal Atualizado",
        [("g1", "Novo título", "Resumo novo"), ("g2", "Estável", "Resumo 2"), ("g3", "Recém-chegado", "Resumo 3")],
    )
    report = backend.refresh()

    assert report == RefreshReport(updated_feeds=1, new_articles=1, errors=())
    assert backend.list_feeds()[0].title == "Canal Atualizado"
    by_guid = {a.guid: a for a in backend.list_articles()}
    assert set(by_guid) == {"g1", "g2", "g3"}
    assert by_guid["g1"].title == "Novo título"
    assert by_guid["g1"].read is True
    assert by_guid["g2"].read is False
    assert fetcher.calls == [FEED_URL, FEED_URL]


def test_refresh_keeps_previous_title_and_site_when_refreshed_feed_omits_them(
    backend: LocalBackend, fetcher: FakeFetcher
) -> None:
    fetcher.responses[FEED_URL] = rss_bytes("Canal", [("g1", "Item", "Resumo")])
    backend.add_feed(FEED_URL)
    fetcher.responses[FEED_URL] = rss_bytes("", [("g1", "Item", "Resumo")])

    report = backend.refresh()
    assert report == RefreshReport(updated_feeds=1, new_articles=0, errors=())
    feed = backend.list_feeds()[0]
    assert feed.title == "Canal"
    assert feed.site_url == "https://example.com/"


def test_refresh_collects_errors_and_continues_with_other_feeds(
    backend: LocalBackend, fetcher: FakeFetcher
) -> None:
    url_a = "https://a.example.com/rss"
    url_b = "https://b.example.com/rss"
    fetcher.responses[url_a] = rss_bytes("Fonte A", [("a1", "Item A", "Resumo A")])
    fetcher.responses[url_b] = rss_bytes("Fonte B", [("b1", "Item B", "Resumo B")])
    backend.add_feed(url_a)
    backend.add_feed(url_b)

    fetcher.responses[url_a] = FetchError("A fonte respondeu com erro HTTP 503.")
    fetcher.responses[url_b] = rss_bytes("Fonte B", [("b1", "Item B", "Resumo B"), ("b2", "Item B2", "Resumo B2")])
    report = backend.refresh()

    assert report.updated_feeds == 1
    assert report.new_articles == 1
    assert report.errors == ("Fonte A: A fonte respondeu com erro HTTP 503.",)

    fetcher.responses[url_a] = b"<html>quebrado</html>"
    report = backend.refresh()
    assert report.updated_feeds == 1
    assert report.new_articles == 0
    assert report.errors[0].startswith("Fonte A: O conteúdo recebido não é um feed RSS ou Atom válido.")


def test_refresh_empty_library_returns_zero_report(backend: LocalBackend) -> None:
    assert backend.refresh() == RefreshReport(updated_feeds=0, new_articles=0, errors=())


def test_list_articles_filters_through_backend(backend: LocalBackend, fetcher: FakeFetcher) -> None:
    url_a = "https://a.example.com/rss"
    url_b = "https://b.example.com/rss"
    fetcher.responses[url_a] = rss_bytes("Ciência Hoje", [("a1", "Notícias de Robótica", "Braços mecânicos")])
    fetcher.responses[url_b] = rss_bytes("Esportes", [("b1", "Futebol", "Campeonato")])
    feed_a = backend.add_feed(url_a)
    backend.add_feed(url_b)

    assert [a.guid for a in backend.list_articles(query="noticias robotica")] == ["a1"]
    assert [a.guid for a in backend.list_articles(query="campeonato")] == ["b1"]
    assert [a.guid for a in backend.list_articles(feed_id=feed_a.id)] == ["a1"]
    assert [a.guid for a in backend.list_articles(feed_id="nao-existe")] == []

    first = backend.list_articles(query="futebol")[0]
    backend.set_read(first.id, True)
    assert backend.list_articles(unread_only=True) == backend.list_articles(feed_id=feed_a.id)
    assert backend.list_articles(query="futebol", unread_only=True) == []

    assert backend.set_starred(first.id, True) is True
    assert backend.set_starred("nao-existe", True) is False
    assert [a.guid for a in backend.list_articles(starred_only=True)] == ["b1"]
    assert backend.list_articles(starred_only=True, unread_only=True) == []
    ciencia = backend.list_articles(query="noticias")[0]
    assert backend.set_starred(ciencia.id, True) is True
    assert [a.guid for a in backend.list_articles(starred_only=True, unread_only=True)] == ["a1"]
    assert backend.set_starred(first.id, False) is True
    assert [a.guid for a in backend.list_articles(starred_only=True)] == ["a1"]


def test_set_read_mark_all_read_and_remove_feed(backend: LocalBackend, fetcher: FakeFetcher) -> None:
    fetcher.responses[FEED_URL] = rss_bytes("Canal", [("g1", "Item 1", "R1"), ("g2", "Item 2", "R2")])
    feed = backend.add_feed(FEED_URL)
    articles = backend.list_articles()

    assert backend.set_read(articles[0].id, True) is True
    assert backend.set_read("nao-existe", True) is False
    assert next(a for a in backend.list_articles() if a.id == articles[0].id).read is True

    assert backend.mark_all_read(feed.id) == 1
    assert backend.mark_all_read() == 0
    assert backend.remove_feed(feed.id) is True
    assert backend.remove_feed(feed.id) is False
    assert backend.list_feeds() == []


def test_format_refresh_message_covers_all_states() -> None:
    assert format_refresh_message(RefreshReport(0, 0, ())) == "Nenhuma fonte cadastrada para atualizar."
    assert format_refresh_message(RefreshReport(0, 0, ("A: erro",))) == "Falha ao atualizar: A: erro"
    assert (
        format_refresh_message(RefreshReport(1, 2, ("B: falhou",)))
        == "Atualização parcial: 2 novo(s) artigo(s) em 1 fonte(s). Erros: B: falhou"
    )
    assert format_refresh_message(RefreshReport(1, 0, ())) == "Atualizado: nenhum artigo novo."
    assert format_refresh_message(RefreshReport(1, 1, ())) == "Atualizado: 1 novo artigo."
    assert format_refresh_message(RefreshReport(1, 3, ())) == "Atualizado: 3 novos artigos."


def test_format_mark_all_message_covers_all_states() -> None:
    assert format_mark_all_message(0) == "Nenhum artigo para marcar como lido."
    assert format_mark_all_message(1) == "1 artigo marcado como lido."
    assert format_mark_all_message(4) == "4 artigos marcados como lidos."


def test_rss_errors_are_catchable_as_domain_error() -> None:
    with pytest.raises(RssError):
        raise FetchError("x")
