from __future__ import annotations

import pytest

from rss_reader.errors import (
    AuthError,
    DuplicateFeedError,
    FetchError,
    InvalidFeedError,
    RssError,
    ServerError,
    ValidationError,
)
from rss_reader.models import (
    Article,
    clean_summary,
    filter_articles,
    format_date,
    normalize_feed_url,
    normalize_text,
    safe_link,
    validate_image_url,
)


def make_article(**overrides: object) -> Article:
    data: dict[str, object] = {
        "id": "1",
        "feed_id": "f1",
        "feed_title": "Ciência Hoje",
        "guid": "g1",
        "title": "Notícias de Engenharia",
        "link": "https://example.com/a",
        "summary": "Robótica e IA",
        "published_at": "2026-12-24T12:00:00+00:00",
        "categories": ("Espaço",),
        "image_url": None,
        "read": False,
    }
    data.update(overrides)
    return Article(**data)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://example.com/feed.xml", "https://example.com/feed.xml"),
        ("  HTTPS://Example.COM/Feed?x=1#frag  ", "https://example.com/Feed?x=1"),
        ("http://example.com", "http://example.com/"),
        ("http://example.com:8080/rss", "http://example.com:8080/rss"),
        (
            "https://[2001:db8::1]:8443/feed",
            "https://[2001:db8::1]:8443/feed",
        ),
    ],
)
def test_normalize_feed_url_accepts_http_and_https(raw: str, expected: str) -> None:
    assert normalize_feed_url(raw) == expected


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("", "Informe a URL do feed."),
        ("   ", "Informe a URL do feed."),
        ("ftp://example.com/feed", "Use uma URL http:// ou https://."),
        ("https://user:pass@example.com/feed", "A URL não pode conter usuário ou senha."),
        ("https://user@example.com/feed", "A URL não pode conter usuário ou senha."),
        ("https:///feed", "A URL precisa conter um endereço válido."),
        ("https://example.com:abc/feed", "A porta da URL é inválida."),
        ("https://example.com/fe\ned", "A URL contém caracteres inválidos."),
    ],
)
def test_normalize_feed_url_rejects_invalid_input(raw: str, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        normalize_feed_url(raw)


def test_safe_link_filters_unsafe_values() -> None:
    assert safe_link("https://example.com/a?b=1") == "https://example.com/a?b=1"
    assert safe_link("  http://example.com/x  ") == "http://example.com/x"
    for value in (
        "",
        "   ",
        None,
        123,
        "javascript:alert(1)",
        "ftp://example.com",
        "https://user:pw@example.com",
        "https:///path",
        "https://example.com/\x00",
    ):
        assert safe_link(value) == ""


def test_validate_image_url_requires_https() -> None:
    assert validate_image_url("https://cdn.example.com/a.jpg") == "https://cdn.example.com/a.jpg"
    assert validate_image_url("http://cdn.example.com/a.jpg") is None
    assert validate_image_url(None) is None


def test_clean_summary_removes_html_and_collapses_whitespace() -> None:
    assert clean_summary(None) == ""
    assert clean_summary("<p>Olá&nbsp;<b>mundo</b></p>") == "Olá mundo"
    assert clean_summary("  a \n\n b  ") == "a b"


def test_clean_summary_truncates_long_text_without_trailing_space() -> None:
    limit = 320
    assert clean_summary("a" * limit) == "a" * limit
    truncated = clean_summary("a" * 400)
    assert len(truncated) == limit
    assert truncated.endswith("…")
    assert truncated == "a" * (limit - 1) + "…"

    boundary = clean_summary("a" * (limit - 2) + " bcd")
    assert boundary == "a" * (limit - 2) + "…"


def test_format_date_formats_utc_and_handles_missing_or_invalid() -> None:
    assert format_date("") == "Sem data"
    assert format_date("not-a-date") == "Sem data"
    assert format_date("2026-12-24T12:30:00+00:00") == "24/12/2026 12:30 UTC"
    assert format_date("2026-12-24T09:30:00-03:00") == "24/12/2026 12:30 UTC"
    assert format_date("2026-12-24T12:30:00") == "24/12/2026 12:30 UTC"


def test_normalize_text_is_case_and_accent_insensitive() -> None:
    assert normalize_text("Notícias Ação Ç") == "noticias acao c"


def test_filter_articles_combines_unread_and_accent_insensitive_query() -> None:
    a1 = make_article()
    a2 = make_article(
        id="2",
        guid="g2",
        title="Futebol",
        summary="Campeonato",
        feed_title="Esportes",
        categories=(),
        read=True,
    )
    a3 = make_article(
        id="3",
        guid="g3",
        title="Mercado",
        summary="Dólar sobe",
        feed_title="Economia",
        categories=("Finanças",),
    )
    articles = [a1, a2, a3]

    assert filter_articles(articles) == [a1, a2, a3]
    assert filter_articles(articles, unread_only=True) == [a1, a3]
    assert filter_articles(articles, query="noticias") == [a1]
    assert filter_articles(articles, query="robotica ia") == [a1]
    assert filter_articles(articles, query="FINANCAS") == [a3]
    assert filter_articles(articles, query="esportes") == [a2]
    assert filter_articles(articles, query="inexistente") == []
    assert filter_articles(articles, query="noticias", unread_only=True) == [a1]
    assert filter_articles(articles, query="   ") == [a1, a2, a3]


def test_filter_articles_starred_only_combines_with_unread_and_query() -> None:
    a1 = make_article(starred=True)
    a2 = make_article(
        id="2",
        guid="g2",
        title="Futebol",
        summary="Campeonato",
        feed_title="Esportes",
        categories=(),
        read=True,
        starred=True,
    )
    a3 = make_article(
        id="3",
        guid="g3",
        title="Mercado",
        summary="Dólar sobe",
        feed_title="Economia",
        categories=("Finanças",),
        starred=False,
    )
    articles = [a1, a2, a3]
    assert make_article().starred is False
    assert a1.starred is True
    assert filter_articles(articles, starred_only=True) == [a1, a2]
    assert filter_articles(articles, starred_only=True, unread_only=True) == [a1]
    assert filter_articles(articles, starred_only=True, query="futebol") == [a2]
    assert filter_articles(articles, starred_only=True, query="inexistente") == []


def test_error_hierarchy_shares_domain_base() -> None:
    for error_type in (
        ValidationError,
        DuplicateFeedError,
        FetchError,
        InvalidFeedError,
        AuthError,
        ServerError,
    ):
        assert issubclass(error_type, RssError)
    assert issubclass(RssError, Exception)
