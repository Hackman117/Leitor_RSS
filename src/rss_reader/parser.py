"""Parsing de RSS/Atom com feedparser para o modelo de domínio."""

from __future__ import annotations

from datetime import datetime, timezone

import feedparser

from .errors import InvalidFeedError
from .models import (
    ParsedArticle,
    ParsedFeed,
    clean_summary,
    safe_link,
    validate_image_url,
)


def _entry_datetime(entry: dict) -> str:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return ""
    return datetime(*parsed[:6], tzinfo=timezone.utc).isoformat()


def entry_categories(entry: dict) -> tuple[str, ...]:
    """Extrai termos de categoria, sem vazios e sem duplicatas, preservando a ordem."""
    seen: list[str] = []
    for tag in entry.get("tags", []):
        term = str(tag.get("term", "")).strip()
        if term and term not in seen:
            seen.append(term)
    return tuple(seen)


def entry_image_url(entry: dict) -> str | None:
    """Escolhe a primeira imagem HTTPS entre enclosure, media:content e media:thumbnail."""
    candidates: list[object] = []
    for enclosure in entry.get("enclosures", []) or []:
        if str(enclosure.get("type", "")).lower().startswith("image/"):
            candidates.append(enclosure.get("href"))
    for media in entry.get("media_content", []) or []:
        candidates.append(media.get("url"))
    for thumbnail in entry.get("media_thumbnail", []) or []:
        candidates.append(thumbnail.get("url"))
    for candidate in candidates:
        url = validate_image_url(candidate)
        if url:
            return url
    return None


def parse_feed(data: bytes) -> ParsedFeed:
    """Converte bytes de RSS/Atom em ParsedFeed; lança InvalidFeedError se não for feed."""
    parsed = feedparser.parse(data)
    if not parsed.get("version"):
        raise InvalidFeedError("O conteúdo recebido não é um feed RSS ou Atom válido.")
    raw_feed = parsed.get("feed", {})
    articles: list[ParsedArticle] = []
    for entry in parsed.get("entries", []):
        guid = str(entry.get("id") or entry.get("link") or entry.get("title") or "").strip()
        if not guid:
            continue
        articles.append(
            ParsedArticle(
                guid=guid,
                title=clean_summary(entry.get("title", ""), limit=200) or "(Sem título)",
                link=safe_link(entry.get("link")),
                summary=clean_summary(entry.get("summary", "")),
                published_at=_entry_datetime(entry),
                categories=entry_categories(entry),
                image_url=entry_image_url(entry),
            )
        )
    return ParsedFeed(
        title=clean_summary(raw_feed.get("title", ""), limit=200),
        site_url=safe_link(raw_feed.get("link")),
        articles=tuple(articles),
    )
