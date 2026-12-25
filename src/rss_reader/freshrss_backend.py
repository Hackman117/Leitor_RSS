"""Backend do modo servidor: adapta o cliente FreshRSS ao contrato ReaderBackend."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace
from typing import Protocol

from .errors import DuplicateFeedError, RssError, ServerError
from .models import (
    Article,
    Feed,
    RefreshReport,
    filter_articles,
    normalize_feed_url,
)

READING_LIST_STREAM = "user/-/state/com.google/reading-list"


class FreshRssApi(Protocol):
    """Operações do cliente FreshRSS usadas pelo backend (facilita testes com fake)."""

    def login(self) -> None:
        """Autentica no servidor."""

    def list_subscriptions(self) -> list[Feed]:
        """Lista as assinaturas do usuário."""

    def fetch_articles(self) -> list[Article]:
        """Busca os artigos do stream de leitura."""

    def quickadd(self, feed_url: str) -> str:
        """Assina uma nova fonte e retorna o id do stream."""

    def unsubscribe(self, feed_id: str) -> None:
        """Cancela a assinatura de uma fonte."""

    def edit_tag(self, item_id: str, read: bool) -> None:
        """Marca um item como lido ou não lido."""

    def edit_starred(self, item_id: str, starred: bool) -> None:
        """Adiciona ou remove um item dos favoritos."""

    def mark_all_read(self, stream_id: str, older_than_ns: int) -> None:
        """Marca tudo como lido em um stream até o instante informado."""


class FreshRssBackend:
    """Implementação com servidor FreshRSS: cache em memória espelhando a API."""

    def __init__(
        self,
        client: FreshRssApi,
        clock: Callable[[], int] = time.time_ns,
    ) -> None:
        self._client = client
        self._clock = clock
        self._feeds: list[Feed] = []
        self._articles: list[Article] = []

    def connect(self) -> None:
        self._client.login()

    def list_feeds(self) -> list[Feed]:
        return list(self._feeds)

    def unread_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for article in self._articles:
            if not article.read:
                counts[article.feed_id] = counts.get(article.feed_id, 0) + 1
        return counts

    def list_articles(
        self,
        feed_id: str | None = None,
        unread_only: bool = False,
        query: str = "",
        starred_only: bool = False,
    ) -> list[Article]:
        articles = [
            article
            for article in self._articles
            if feed_id is None or article.feed_id == feed_id
        ]
        return filter_articles(
            articles,
            query=query,
            unread_only=unread_only,
            starred_only=starred_only,
        )

    def refresh(self) -> RefreshReport:
        try:
            feeds = self._client.list_subscriptions()
            articles = self._client.fetch_articles()
        except RssError as exc:
            return RefreshReport(updated_feeds=0, new_articles=0, errors=(str(exc),))
        self._feeds = feeds
        self._articles = articles
        return RefreshReport(
            updated_feeds=len(feeds),
            new_articles=len(articles),
            errors=(),
        )

    def add_feed(self, raw_url: str) -> Feed:
        url = normalize_feed_url(raw_url)
        if any(feed.url == url for feed in self._feeds):
            raise DuplicateFeedError("Esta fonte já está cadastrada.")
        stream_id = self._client.quickadd(url)
        report = self.refresh()
        if report.errors:
            raise ServerError(report.errors[0])
        for feed in self._feeds:
            if feed.id == stream_id:
                return feed
        raise ServerError("A fonte foi adicionada, mas não apareceu na lista de assinaturas.")

    def remove_feed(self, feed_id: str) -> bool:
        if not any(feed.id == feed_id for feed in self._feeds):
            return False
        self._client.unsubscribe(feed_id)
        self._feeds = [feed for feed in self._feeds if feed.id != feed_id]
        self._articles = [
            article for article in self._articles if article.feed_id != feed_id
        ]
        return True

    def set_read(self, article_id: str, read: bool) -> bool:
        for index, article in enumerate(self._articles):
            if article.id == article_id:
                self._client.edit_tag(article_id, read)
                self._articles[index] = replace(article, read=read)
                return True
        return False

    def set_starred(self, article_id: str, starred: bool) -> bool:
        for index, article in enumerate(self._articles):
            if article.id == article_id:
                self._client.edit_starred(article_id, starred)
                self._articles[index] = replace(article, starred=starred)
                return True
        return False

    def mark_all_read(self, feed_id: str | None = None) -> int:
        pending = [
            article
            for article in self._articles
            if not article.read and (feed_id is None or article.feed_id == feed_id)
        ]
        if not pending:
            return 0
        stream_id = feed_id if feed_id is not None else READING_LIST_STREAM
        self._client.mark_all_read(stream_id, self._clock())
        pending_ids = {article.id for article in pending}
        self._articles = [
            replace(article, read=True) if article.id in pending_ids else article
            for article in self._articles
        ]
        return len(pending)
