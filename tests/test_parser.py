from __future__ import annotations

import pytest

from rss_reader.errors import InvalidFeedError
from rss_reader.parser import entry_categories, entry_image_url, parse_feed


def test_parse_rss_feed_extracts_metadata_and_entries(rss_xml: bytes) -> None:
    parsed = parse_feed(rss_xml)

    assert parsed.title == "Ciência Hoje"
    assert parsed.site_url == "https://ciencia.example.com/"
    assert len(parsed.articles) == 2

    first = parsed.articles[0]
    assert first.guid == "artigo-1"
    assert first.title == "Foguete reutilizável testado"
    assert first.link == "https://ciencia.example.com/foguete"
    assert first.summary == "Um foguete pousou com sucesso."
    assert first.published_at == "2026-12-24T12:00:00+00:00"
    assert first.categories == ("Espaço", "Engenharia")
    assert first.image_url == "https://cdn.example.com/foguete.jpg"

    second = parsed.articles[1]
    assert second.guid == "artigo-2"
    assert second.link == "http://ciencia.example.com/robotica"
    assert second.published_at == "2026-12-23T09:30:00+00:00"
    assert second.categories == ()
    assert second.image_url is None


def test_parse_atom_feed(atom_xml: bytes) -> None:
    parsed = parse_feed(atom_xml)

    assert parsed.title == "Canal Atom"
    assert parsed.site_url == "https://atom.example.com/"
    assert len(parsed.articles) == 1
    entry = parsed.articles[0]
    assert entry.guid == "urn:uuid:entrada-1"
    assert entry.title == "Entrada Atom"
    assert entry.link == "https://atom.example.com/entrada-1"
    assert entry.published_at == "2026-12-24T10:00:00+00:00"
    assert entry.categories == ("Ciência",)


def test_parse_media_thumbnail_falls_back_when_first_candidate_is_insecure(media_rss_xml: bytes) -> None:
    parsed = parse_feed(media_rss_xml)

    assert parsed.articles[0].image_url == "https://cdn.example.com/thumb.jpg"


def test_parse_invalid_content_raises_invalid_feed(invalid_html: bytes) -> None:
    with pytest.raises(InvalidFeedError, match="não é um feed RSS ou Atom válido"):
        parse_feed(invalid_html)


def test_parse_feed_without_title_and_with_unusable_entries() -> None:
    data = b"""<?xml version="1.0"?>
    <rss version="2.0"><channel>
      <item><title>Sem guid, link ou titulo usavel?</title></item>
      <item><link>https://example.com/sem-titulo</link></item>
      <item><description>Sem identificacao</description></item>
    </channel></rss>"""
    parsed = parse_feed(data)

    assert parsed.title == ""
    assert parsed.site_url == ""
    assert len(parsed.articles) == 2
    assert parsed.articles[0].guid == "Sem guid, link ou titulo usavel?"
    assert parsed.articles[1].guid == "https://example.com/sem-titulo"
    assert parsed.articles[1].title == "(Sem título)"
    assert parsed.articles[1].published_at == ""
    assert parsed.articles[0].published_at == ""


def test_entry_categories_ignores_empty_and_duplicate_terms() -> None:
    entry = {
        "tags": [
            {"term": "  Espaço "},
            {"term": ""},
            {"term": "Espaço"},
            {"term": "Engenharia"},
            {},
        ]
    }
    assert entry_categories(entry) == ("Espaço", "Engenharia")
    assert entry_categories({}) == ()


def test_entry_image_url_checks_enclosures_media_and_thumbnails() -> None:
    entry = {
        "enclosures": [
            {"type": "audio/mpeg", "href": "https://cdn.example.com/a.mp3"},
            {"type": "image/png", "href": "http://cdn.example.com/inseguro.png"},
            {"type": "image/jpeg", "href": "https://cdn.example.com/ok.jpg"},
        ],
        "media_content": [{"url": "https://cdn.example.com/media.jpg"}],
        "media_thumbnail": [{"url": "https://cdn.example.com/thumb.jpg"}],
    }
    assert entry_image_url(entry) == "https://cdn.example.com/ok.jpg"

    only_media = {"media_content": [{"url": "https://cdn.example.com/media.jpg"}]}
    assert entry_image_url(only_media) == "https://cdn.example.com/media.jpg"

    only_thumb = {"media_thumbnail": [{"url": "https://cdn.example.com/thumb.jpg"}]}
    assert entry_image_url(only_thumb) == "https://cdn.example.com/thumb.jpg"

    assert entry_image_url({}) is None
    assert entry_image_url({"media_content": [{"url": "http://inseguro.example.com/a.jpg"}]}) is None
