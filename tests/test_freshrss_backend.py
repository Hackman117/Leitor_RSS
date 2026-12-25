from __future__ import annotations

from dataclasses import replace

import pytest

from rss_reader.errors import DuplicateFeedError, ServerError, ValidationError
from rss_reader.freshrss_backend import READING_LIST_STREAM, FreshRssBackend
from rss_reader.models import Article, Feed, RefreshReport


def feed(feed_id: str = "feed/1", title: str = "Ciência Hoje", url: str = "https://ciencia.example.com/rss") -> Feed:
    return Feed(id=feed_id, url=url, title=title, site_url="https://ciencia.example.com/", created_at="")


def article(
    article_id: str = "item-1",
    feed_id: str = "feed/1",
    title: str = "Foguete",
    summary: str = "Resumo",
    read: bool = False,
    starred: bool = False,
) -> Article:
    return Article(
        id=article_id,
        feed_id=feed_id,
        feed_title="Ciência Hoje",
        guid=article_id,
        title=title,
        link="https://example.com/a",
        summary=summary,
        published_at="2026-12-24T12:00:00+00:00",
        categories=("Espaço",),
        image_url=None,
        read=read,
        starred=starred,
    )


class FakeClient:
    def __init__(self) -> None:
        self.login_calls = 0
        self.feeds_result: list[Feed] = []
        self.articles_result: list[Article] = []
        self.list_error: Exception | None = None
        self.articles_error: Exception | None = None
        self.quickadd_result = "feed/9"
        self.quickadd_error: Exception | None = None
        self.quickadd_calls: list[str] = []
        self.unsubscribe_calls: list[str] = []
        self.unsubscribe_error: Exception | None = None
        self.edit_tag_calls: list[tuple[str, bool]] = []
        self.edit_tag_error: Exception | None = None
        self.edit_starred_calls: list[tuple[str, bool]] = []
        self.edit_starred_error: Exception | None = None
        self.mark_all_calls: list[tuple[str, int]] = []
        self.mark_all_error: Exception | None = None

    def login(self) -> None:
        self.login_calls += 1

    def list_subscriptions(self) -> list[Feed]:
        if self.list_error is not None:
            raise self.list_error
        return list(self.feeds_result)

    def fetch_articles(self) -> list[Article]:
        if self.articles_error is not None:
            raise self.articles_error
        return list(self.articles_result)

    def quickadd(self, feed_url: str) -> str:
        self.quickadd_calls.append(feed_url)
        if self.quickadd_error is not None:
            raise self.quickadd_error
        return self.quickadd_result

    def unsubscribe(self, feed_id: str) -> None:
        self.unsubscribe_calls.append(feed_id)
        if self.unsubscribe_error is not None:
            raise self.unsubscribe_error

    def edit_tag(self, item_id: str, read: bool) -> None:
        self.edit_tag_calls.append((item_id, read))
        if self.edit_tag_error is not None:
            raise self.edit_tag_error

    def edit_starred(self, item_id: str, starred: bool) -> None:
        self.edit_starred_calls.append((item_id, starred))
        if self.edit_starred_error is not None:
            raise self.edit_starred_error

    def mark_all_read(self, stream_id: str, older_than_ns: int) -> None:
        self.mark_all_calls.append((stream_id, older_than_ns))
        if self.mark_all_error is not None:
            raise self.mark_all_error


def connected_backend() -> tuple[FreshRssBackend, FakeClient]:
    client = FakeClient()
    backend = FreshRssBackend(client, clock=lambda: 123456789)
    return backend, client


def test_connect_authenticates_and_refresh_reports_counts() -> None:
    backend, client = connected_backend()
    backend.connect()
    assert client.login_calls == 1

    client.feeds_result = [feed("feed/1", "Um"), feed("feed/2", "Dois")]
    client.articles_result = [
        article("a1", "feed/1", "Notícias", read=False),
        article("a2", "feed/1", "Lido", read=True),
        article("b1", "feed/2", "Esporte", summary="Futebol"),
    ]
    report = backend.refresh()

    assert report == RefreshReport(updated_feeds=2, new_articles=3, errors=())
    assert backend.list_feeds() == client.feeds_result
    assert backend.unread_counts() == {"feed/1": 1, "feed/2": 1}
    assert [a.id for a in backend.list_articles()] == ["a1", "a2", "b1"]
    assert [a.id for a in backend.list_articles(feed_id="feed/2")] == ["b1"]
    assert [a.id for a in backend.list_articles(feed_id="feed/1", unread_only=True)] == ["a1"]
    assert [a.id for a in backend.list_articles(query="noticias")] == ["a1"]
    assert [a.id for a in backend.list_articles(query="futebol")] == ["b1"]
    assert backend.list_articles(feed_id="feed/inexistente") == []


def test_detached_lists_do_not_mutate_internal_state() -> None:
    backend, client = connected_backend()
    client.feeds_result = [feed()]
    client.articles_result = [article()]
    backend.refresh()

    backend.list_feeds().clear()
    backend.list_articles().clear()

    assert len(backend.list_feeds()) == 1
    assert len(backend.list_articles()) == 1


def test_refresh_failure_returns_error_and_keeps_previous_state() -> None:
    backend, client = connected_backend()
    client.feeds_result = [feed()]
    client.articles_result = [article()]
    backend.refresh()

    client.list_error = ServerError("Servidor fora do ar")
    report = backend.refresh()
    assert report == RefreshReport(updated_feeds=0, new_articles=0, errors=("Servidor fora do ar",))
    assert len(backend.list_feeds()) == 1
    assert len(backend.list_articles()) == 1


def test_refresh_handles_article_fetch_error_and_empty_success() -> None:
    backend, client = connected_backend()
    client.articles_error = ServerError("Stream indisponível")
    assert backend.refresh().errors == ("Stream indisponível",)

    client.articles_error = None
    client.feeds_result = []
    client.articles_result = []
    assert backend.refresh() == RefreshReport(0, 0, ())


def test_add_feed_normalizes_url_calls_quickadd_and_returns_listed_feed() -> None:
    backend, client = connected_backend()
    client.feeds_result = [feed("feed/1", "Um")]
    client.articles_result = [article("a1")]
    backend.refresh()
    client.feeds_result = [feed("feed/1", "Um"), feed("feed/9", "Nova", "https://nova.example.com/rss")]
    client.articles_result = [article("a1"), article("n1", "feed/9", "Novo artigo")]

    created = backend.add_feed("  https://nova.example.com/rss#frag  ")

    assert created.id == "feed/9"
    assert client.quickadd_calls == ["https://nova.example.com/rss"]
    assert [f.id for f in backend.list_feeds()] == ["feed/1", "feed/9"]
    assert [a.id for a in backend.list_articles()] == ["a1", "n1"]


def test_add_feed_rejects_invalid_and_duplicate_urls_without_remote_call() -> None:
    backend, client = connected_backend()
    client.feeds_result = [feed("feed/1", "Um", "https://ciencia.example.com/rss")]
    backend.refresh()

    with pytest.raises(ValidationError):
        backend.add_feed("ftp://nova.example.com/rss")
    with pytest.raises(DuplicateFeedError, match="já está cadastrada"):
        backend.add_feed("HTTPS://CIENCIA.EXAMPLE.COM/rss#x")
    assert client.quickadd_calls == []


def test_add_feed_propagates_quickadd_error_and_reports_refresh_or_missing_feed() -> None:
    backend, client = connected_backend()
    backend.refresh()

    client.quickadd_error = ServerError("O servidor recusou a assinatura da fonte")
    with pytest.raises(ServerError, match="recusou a assinatura"):
        backend.add_feed("https://nova.example.com/rss")
    assert client.quickadd_calls == ["https://nova.example.com/rss"]

    client.quickadd_error = None
    client.list_error = ServerError("Falha ao listar assinaturas")
    with pytest.raises(ServerError, match="Falha ao listar assinaturas"):
        backend.add_feed("https://nova.example.com/rss")

    client.list_error = None
    client.feeds_result = []
    with pytest.raises(ServerError, match="não apareceu na lista"):
        backend.add_feed("https://nova.example.com/rss")


def test_remove_feed_unsubscribes_and_removes_local_cache() -> None:
    backend, client = connected_backend()
    client.feeds_result = [feed("feed/1"), feed("feed/2", "Dois")]
    client.articles_result = [article("a1", "feed/1"), article("b1", "feed/2", "Outro")]
    backend.refresh()

    assert backend.remove_feed("feed/inexistente") is False
    assert client.unsubscribe_calls == []

    assert backend.remove_feed("feed/1") is True
    assert client.unsubscribe_calls == ["feed/1"]
    assert [f.id for f in backend.list_feeds()] == ["feed/2"]
    assert [a.id for a in backend.list_articles()] == ["b1"]

    client.unsubscribe_error = ServerError("Falha ao desassinar")
    with pytest.raises(ServerError, match="Falha ao desassinar"):
        backend.remove_feed("feed/2")
    assert [f.id for f in backend.list_feeds()] == ["feed/2"]


def test_set_read_updates_cached_article_after_remote_success() -> None:
    backend, client = connected_backend()
    client.feeds_result = [feed()]
    client.articles_result = [article("a1"), article("a2", title="Outro")]
    backend.refresh()

    assert backend.set_read("nao-existe", True) is False
    assert client.edit_tag_calls == []

    assert backend.set_read("a1", True) is True
    assert client.edit_tag_calls == [("a1", True)]
    assert next(a for a in backend.list_articles() if a.id == "a1").read is True
    assert backend.unread_counts() == {"feed/1": 1}

    assert backend.set_read("a1", False) is True
    assert client.edit_tag_calls[-1] == ("a1", False)
    assert next(a for a in backend.list_articles() if a.id == "a1").read is False

    client.edit_tag_error = ServerError("Falha ao editar tag")
    with pytest.raises(ServerError, match="Falha ao editar tag"):
        backend.set_read("a1", True)
    assert next(a for a in backend.list_articles() if a.id == "a1").read is False


def test_mark_all_read_scopes_stream_updates_cache_and_skips_when_nothing_unread() -> None:
    backend, client = connected_backend()
    client.feeds_result = [feed("feed/1"), feed("feed/2", "Dois")]
    client.articles_result = [
        article("a1", "feed/1", read=False),
        article("a2", "feed/1", read=True),
        article("b1", "feed/2", read=False),
    ]
    backend.refresh()

    assert backend.mark_all_read(feed_id="feed/1") == 1
    assert client.mark_all_calls == [("feed/1", 123456789)]
    assert next(a for a in backend.list_articles() if a.id == "a1").read is True
    assert next(a for a in backend.list_articles() if a.id == "a2").read is True
    assert next(a for a in backend.list_articles() if a.id == "b1").read is False

    assert backend.mark_all_read(feed_id="feed/1") == 0
    assert len(client.mark_all_calls) == 1

    assert backend.mark_all_read() == 1
    assert client.mark_all_calls[-1] == (READING_LIST_STREAM, 123456789)
    assert backend.unread_counts() == {}
    assert backend.mark_all_read() == 0

    client.articles_result = [article("c1", "feed/1", read=False)]
    backend.refresh()
    client.mark_all_error = ServerError("Falha ao marcar tudo")
    with pytest.raises(ServerError, match="Falha ao marcar tudo"):
        backend.mark_all_read()
    assert next(a for a in backend.list_articles() if a.id == "c1").read is False


def test_set_starred_updates_cache_and_filters_favorites() -> None:
    backend, client = connected_backend()
    client.feeds_result = [feed()]
    first = article("a1", title="Favorito", starred=True)
    second = article("a2", title="Outro", read=True)
    client.articles_result = [first, second]
    backend.refresh()

    assert [a.id for a in backend.list_articles(starred_only=True)] == ["a1"]
    assert [a.id for a in backend.list_articles(starred_only=True, unread_only=True)] == ["a1"]
    backend.set_read("a1", True)
    assert backend.list_articles(starred_only=True, unread_only=True) == []
    assert [a.id for a in backend.list_articles(query="favorito", starred_only=True)] == ["a1"]
    assert backend.set_starred("nao-existe", True) is False
    assert client.edit_starred_calls == []

    assert backend.set_starred("a2", True) is True
    assert client.edit_starred_calls == [("a2", True)]
    assert second.starred is False
    assert [a.id for a in backend.list_articles(starred_only=True)] == ["a1", "a2"]
    assert [a.id for a in backend.list_articles(query="favorito", starred_only=True)] == ["a1"]

    assert backend.set_starred("a2", False) is True
    assert client.edit_starred_calls[-1] == ("a2", False)
    assert [a.id for a in backend.list_articles(starred_only=True)] == ["a1"]

    client.edit_starred_error = ServerError("Falha ao favoritar")
    with pytest.raises(ServerError, match="Falha ao favoritar"):
        backend.set_starred("a1", False)
    assert next(a for a in backend.list_articles() if a.id == "a1").starred is True


def test_backend_uses_dataclasses_replace_when_updating_articles() -> None:
    original = article("a1", read=False)
    backend, client = connected_backend()
    client.articles_result = [original]
    backend.refresh()
    backend.set_read("a1", True)
    backend.set_starred("a1", True)
    assert original.read is False
    assert original.starred is False
    assert replace(original, read=True).read is True
    assert replace(original, starred=True).starred is True
