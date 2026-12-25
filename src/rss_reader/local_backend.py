"""Backend local (sem servidor) e contrato comum de backend de leitura."""

from __future__ import annotations

from typing import Protocol
from urllib.parse import urlsplit

from .errors import DuplicateFeedError, RssError
from .models import (
    Article,
    Feed,
    RefreshReport,
    filter_articles,
    normalize_feed_url,
)
from .parser import parse_feed
from .storage import Storage


class FeedFetcher(Protocol):
    def fetch(self, raw_url: str) -> bytes:
        """Baixa o conteúdo bruto de uma URL de feed."""


class ReaderBackend(Protocol):
    """Contrato comum aos modos local e servidor."""

    def list_feeds(self) -> list[Feed]:
        """Lista as fontes disponíveis."""

    def unread_counts(self) -> dict[str, int]:
        """Conta artigos não lidos por id de fonte."""

    def list_articles(
        self,
        feed_id: str | None = None,
        unread_only: bool = False,
        query: str = "",
        starred_only: bool = False,
    ) -> list[Article]:
        """Lista artigos filtrados, ordenados do mais recente para o mais antigo."""

    def add_feed(self, raw_url: str) -> Feed:
        """Valida, cadastra e carrega uma nova fonte."""

    def refresh(self) -> RefreshReport:
        """Recarrega as fontes e devolve um relatório com erros por fonte."""

    def remove_feed(self, feed_id: str) -> bool:
        """Remove uma fonte e seus artigos locais/cache."""

    def set_read(self, article_id: str, read: bool) -> bool:
        """Marca um artigo como lido ou não lido."""

    def set_starred(self, article_id: str, starred: bool) -> bool:
        """Adiciona ou remove um artigo dos favoritos."""

    def mark_all_read(self, feed_id: str | None = None) -> int:
        """Marca todos os artigos (ou os de uma fonte) como lidos e retorna a quantidade."""


def format_refresh_message(report: RefreshReport) -> str:
    """Mensagem de status legível para o resultado de uma atualização."""
    if not report.errors and report.updated_feeds == 0:
        return "Nenhuma fonte cadastrada para atualizar."
    if report.errors:
        errors = "; ".join(report.errors)
        if report.updated_feeds == 0:
            return f"Falha ao atualizar: {errors}"
        return (
            f"Atualização parcial: {report.new_articles} novo(s) artigo(s) em "
            f"{report.updated_feeds} fonte(s). Erros: {errors}"
        )
    if report.new_articles == 0:
        return "Atualizado: nenhum artigo novo."
    if report.new_articles == 1:
        return "Atualizado: 1 novo artigo."
    return f"Atualizado: {report.new_articles} novos artigos."


def format_mark_all_message(count: int) -> str:
    """Mensagem de status para a ação de marcar tudo como lido."""
    if count == 0:
        return "Nenhum artigo para marcar como lido."
    if count == 1:
        return "1 artigo marcado como lido."
    return f"{count} artigos marcados como lidos."


class LocalBackend:
    """Implementação sem servidor: SQLite local + busca HTTP direta + feedparser."""

    def __init__(self, storage: Storage, fetcher: FeedFetcher) -> None:
        self._storage = storage
        self._fetcher = fetcher

    def list_feeds(self) -> list[Feed]:
        return self._storage.list_feeds()

    def unread_counts(self) -> dict[str, int]:
        return self._storage.unread_counts()

    def list_articles(
        self,
        feed_id: str | None = None,
        unread_only: bool = False,
        query: str = "",
        starred_only: bool = False,
    ) -> list[Article]:
        articles = self._storage.list_articles(
            feed_id=feed_id, unread_only=unread_only, starred_only=starred_only
        )
        return filter_articles(articles, query=query)

    def add_feed(self, raw_url: str) -> Feed:
        url = normalize_feed_url(raw_url)
        if self._storage.get_feed_by_url(url) is not None:
            raise DuplicateFeedError("Esta fonte já está cadastrada.")
        data = self._fetcher.fetch(url)
        parsed = parse_feed(data)
        title = parsed.title or urlsplit(url).hostname or url
        feed = self._storage.add_feed(url=url, title=title, site_url=parsed.site_url)
        for article in parsed.articles:
            self._storage.upsert_article(feed.id, article)
        return feed

    def refresh(self) -> RefreshReport:
        updated_feeds = 0
        new_articles = 0
        errors: list[str] = []
        for feed in self._storage.list_feeds():
            try:
                data = self._fetcher.fetch(feed.url)
                parsed = parse_feed(data)
            except RssError as exc:
                errors.append(f"{feed.title}: {exc}")
                continue
            self._storage.update_feed(
                feed.id,
                parsed.title or feed.title,
                parsed.site_url or feed.site_url,
            )
            updated_feeds += 1
            for article in parsed.articles:
                if self._storage.upsert_article(feed.id, article):
                    new_articles += 1
        return RefreshReport(updated_feeds=updated_feeds, new_articles=new_articles, errors=tuple(errors))

    def remove_feed(self, feed_id: str) -> bool:
        return self._storage.remove_feed(feed_id)

    def set_read(self, article_id: str, read: bool) -> bool:
        return self._storage.set_read(article_id, read)

    def set_starred(self, article_id: str, starred: bool) -> bool:
        return self._storage.set_starred(article_id, starred)

    def mark_all_read(self, feed_id: str | None = None) -> int:
        return self._storage.mark_all_read(feed_id)
