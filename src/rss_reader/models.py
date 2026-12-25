"""Modelos de domínio e funções puras compartilhadas entre backends e UI."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from html import unescape
from urllib.parse import urlsplit, urlunsplit

from .errors import ValidationError

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class Feed:
    id: str
    url: str
    title: str
    site_url: str
    created_at: str


@dataclass(frozen=True)
class ParsedArticle:
    guid: str
    title: str
    link: str
    summary: str
    published_at: str
    categories: tuple[str, ...]
    image_url: str | None


@dataclass(frozen=True)
class ParsedFeed:
    title: str
    site_url: str
    articles: tuple[ParsedArticle, ...]


@dataclass(frozen=True)
class Article:
    id: str
    feed_id: str
    feed_title: str
    guid: str
    title: str
    link: str
    summary: str
    published_at: str
    categories: tuple[str, ...]
    image_url: str | None
    read: bool
    starred: bool = False


@dataclass(frozen=True)
class RefreshReport:
    updated_feeds: int
    new_articles: int
    errors: tuple[str, ...]


def normalize_feed_url(raw: str) -> str:
    """Valida e normaliza uma URL http(s) sem credenciais e sem fragmento."""
    value = raw.strip()
    if not value:
        raise ValidationError("Informe a URL do feed.")
    if _CONTROL_RE.search(value):
        raise ValidationError("A URL contém caracteres inválidos.")
    parts = urlsplit(value)
    if parts.scheme.lower() not in {"http", "https"}:
        raise ValidationError("Use uma URL http:// ou https://.")
    if parts.username is not None or parts.password is not None:
        raise ValidationError("A URL não pode conter usuário ou senha.")
    if not parts.hostname:
        raise ValidationError("A URL precisa conter um endereço válido.")
    try:
        port = parts.port
    except ValueError as exc:
        raise ValidationError("A porta da URL é inválida.") from exc
    netloc = parts.hostname.lower()
    if ":" in netloc:
        netloc = f"[{netloc}]"
    if port is not None:
        netloc = f"{netloc}:{port}"
    return urlunsplit((parts.scheme.lower(), netloc, parts.path or "/", parts.query, ""))


def safe_link(raw: object) -> str:
    """Retorna a URL apenas se for http(s) pública em formato básico; senão vazio."""
    if not isinstance(raw, str):
        return ""
    value = raw.strip()
    if not value or _CONTROL_RE.search(value):
        return ""
    parts = urlsplit(value)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        return ""
    if parts.username is not None or parts.password is not None:
        return ""
    return value


def validate_image_url(raw: object) -> str | None:
    """Aceita somente imagens HTTPS; qualquer outro valor retorna None."""
    link = safe_link(raw)
    if not link or urlsplit(link).scheme.lower() != "https":
        return None
    return link


def clean_summary(raw: object, limit: int = 320) -> str:
    """Remove HTML, decodifica entidades, colapsa espaços e limita o tamanho."""
    if not isinstance(raw, str):
        return ""
    text = unescape(_TAG_RE.sub(" ", raw))
    text = _SPACE_RE.sub(" ", text).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def format_date(iso: str) -> str:
    """Formata data ISO em UTC para exibição; valores ausentes/inválidos viram 'Sem data'."""
    if not iso:
        return "Sem data"
    try:
        value = datetime.fromisoformat(iso)
    except ValueError:
        return "Sem data"
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")


def normalize_text(text: str) -> str:
    """Minúsculas e sem acentos para busca tolerante."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def filter_articles(
    articles: Sequence[Article],
    query: str = "",
    unread_only: bool = False,
    starred_only: bool = False,
) -> list[Article]:
    """Filtra por não lidos, favoritos e por todos os termos da busca."""
    terms = [term for term in normalize_text(query).split() if term]
    result: list[Article] = []
    for article in articles:
        if unread_only and article.read:
            continue
        if starred_only and not article.starred:
            continue
        if terms:
            haystack = normalize_text(
                " ".join(
                    (
                        article.title,
                        article.summary,
                        article.feed_title,
                        " ".join(article.categories),
                    )
                )
            )
            if not all(term in haystack for term in terms):
                continue
        result.append(article)
    return result
