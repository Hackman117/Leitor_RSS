from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

from rss_reader.models import ParsedArticle
from rss_reader.storage import Storage

V1_SCHEMA = """
CREATE TABLE feeds (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    site_url TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE articles (
    id TEXT PRIMARY KEY,
    feed_id TEXT NOT NULL REFERENCES feeds(id) ON DELETE CASCADE,
    guid TEXT NOT NULL,
    title TEXT NOT NULL,
    link TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    published_at TEXT NOT NULL DEFAULT '',
    read INTEGER NOT NULL DEFAULT 0 CHECK (read IN (0, 1)),
    UNIQUE(feed_id, guid)
);
CREATE TABLE app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
PRAGMA user_version = 1;
"""

V2_SCHEMA = """
CREATE TABLE feeds (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    site_url TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE articles (
    id TEXT PRIMARY KEY,
    feed_id TEXT NOT NULL REFERENCES feeds(id) ON DELETE CASCADE,
    guid TEXT NOT NULL,
    title TEXT NOT NULL,
    link TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    published_at TEXT NOT NULL DEFAULT '',
    read INTEGER NOT NULL DEFAULT 0 CHECK (read IN (0, 1)),
    categories TEXT NOT NULL DEFAULT '[]',
    image_url TEXT,
    UNIQUE(feed_id, guid)
);
CREATE TABLE app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
PRAGMA user_version = 2;
"""


def parsed(guid: str = "g1", **overrides: object) -> ParsedArticle:
    data: dict[str, object] = {
        "guid": guid,
        "title": "Título inicial",
        "link": "https://example.com/a",
        "summary": "Resumo inicial",
        "published_at": "2026-12-24T12:00:00+00:00",
        "categories": ("Espaço", "Engenharia"),
        "image_url": "https://cdn.example.com/a.jpg",
    }
    data.update(overrides)
    return ParsedArticle(**data)  # type: ignore[arg-type]


@pytest.fixture
def storage(tmp_path: Path) -> Storage:
    db = Storage(tmp_path / "rss.sqlite")
    yield db
    db.close()


def test_migrates_new_database_and_persists_feed(tmp_path: Path) -> None:
    db = Storage(tmp_path / "rss.sqlite")
    try:
        assert db.schema_version() == 3
        feed = db.add_feed("https://example.com/rss", "Exemplo", "https://example.com/")
        assert feed.id
        assert feed.title == "Exemplo"
        datetime.fromisoformat(feed.created_at)

        assert db.get_feed(feed.id) == feed
        assert db.get_feed("nao-existe") is None
        assert db.get_feed_by_url("https://example.com/rss") == feed
        assert db.get_feed_by_url("https://outro.example.com/rss") is None

        db.update_feed(feed.id, "Exemplo Atualizado", "https://novo.example.com/")
        updated = db.get_feed(feed.id)
        assert updated is not None
        assert updated.title == "Exemplo Atualizado"
        assert updated.site_url == "https://novo.example.com/"
    finally:
        db.close()


def test_list_feeds_orders_case_insensitively_and_rejects_duplicate_urls(storage: Storage) -> None:
    zeta = storage.add_feed("https://zeta.example.com/rss", "zeta", "")
    alfa = storage.add_feed("https://alfa.example.com/rss", "Alfa", "")
    beta = storage.add_feed("https://beta.example.com/rss", "beta", "")
    assert [feed.id for feed in storage.list_feeds()] == [alfa.id, beta.id, zeta.id]

    with pytest.raises(sqlite3.IntegrityError):
        storage.add_feed("https://alfa.example.com/rss", "Duplicada", "")


def test_migrates_v1_database_additively_and_preserves_data(tmp_path: Path) -> None:
    path = tmp_path / "legado.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript(V1_SCHEMA)
    conn.execute(
        "INSERT INTO feeds (id, url, title, site_url, created_at) VALUES (?, ?, ?, ?, ?)",
        ("f1", "https://legado.example.com/rss", "Legado", "https://legado.example.com/", "2026-01-01T00:00:00+00:00"),
    )
    conn.execute(
        "INSERT INTO articles (id, feed_id, guid, title, link, summary, published_at, read) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("a1", "f1", "g-antigo", "Artigo antigo", "https://legado.example.com/1", "Resumo antigo", "2026-01-02T03:04:05+00:00", 1),
    )
    conn.execute("INSERT INTO app_settings (key, value) VALUES (?, ?)", ("server_url", "https://rss.example.com"))
    conn.commit()
    conn.close()

    db = Storage(path)
    try:
        assert db.schema_version() == 3
        articles = db.list_articles()
        assert len(articles) == 1
        antigo = articles[0]
        assert antigo.id == "a1"
        assert antigo.feed_id == "f1"
        assert antigo.feed_title == "Legado"
        assert antigo.categories == ()
        assert antigo.image_url is None
        assert antigo.read is True
        assert antigo.starred is False
        assert db.get_setting("server_url") == "https://rss.example.com"

        assert db.upsert_article("f1", parsed("g-novo")) is True
        assert db.get_article("a1") == antigo
    finally:
        db.close()

    reopened = Storage(path)
    try:
        assert reopened.schema_version() == 3
        assert len(reopened.list_articles()) == 2
    finally:
        reopened.close()


def test_migrates_v2_database_additively_preserving_categories_and_read(tmp_path: Path) -> None:
    path = tmp_path / "v2.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript(V2_SCHEMA)
    conn.execute(
        "INSERT INTO feeds (id, url, title, site_url, created_at) VALUES (?, ?, ?, ?, ?)",
        ("f1", "https://v2.example.com/rss", "V2", "https://v2.example.com/", "2026-01-01T00:00:00+00:00"),
    )
    conn.execute(
        """
        INSERT INTO articles
            (id, feed_id, guid, title, link, summary, published_at, read, categories, image_url)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "a1",
            "f1",
            "g-v2",
            "Artigo v2",
            "https://v2.example.com/1",
            "Resumo v2",
            "2026-01-02T03:04:05+00:00",
            1,
            '["Espaço", "Engenharia"]',
            "https://cdn.example.com/v2.jpg",
        ),
    )
    conn.commit()
    conn.close()

    db = Storage(path)
    try:
        assert db.schema_version() == 3
        artigo = db.get_article("a1")
        assert artigo is not None
        assert artigo.categories == ("Espaço", "Engenharia")
        assert artigo.image_url == "https://cdn.example.com/v2.jpg"
        assert artigo.read is True
        assert artigo.starred is False
        assert db.set_starred("a1", True) is True
        assert db.set_starred("nao-existe", True) is False
        assert db.get_article("a1").starred is True
    finally:
        db.close()

    reopened = Storage(path)
    try:
        assert reopened.schema_version() == 3
        assert reopened.list_articles(starred_only=True)[0].id == "a1"
    finally:
        reopened.close()


def test_upsert_inserts_updates_metadata_and_preserves_read_state(storage: Storage) -> None:
    feed = storage.add_feed("https://example.com/rss", "Exemplo", "")
    other = storage.add_feed("https://outro.example.com/rss", "Outro", "")

    assert storage.upsert_article(feed.id, parsed()) is True
    article = storage.list_articles()[0]
    assert article.guid == "g1"
    assert article.title == "Título inicial"
    assert article.categories == ("Espaço", "Engenharia")
    assert article.image_url == "https://cdn.example.com/a.jpg"
    assert article.read is False
    assert article.starred is False
    assert storage.set_read(article.id, True) is True
    assert storage.set_starred(article.id, True) is True

    updated = parsed(
        title="Título atualizado",
        summary="Resumo atualizado",
        categories=("Nova",),
        image_url=None,
    )
    assert storage.upsert_article(feed.id, updated) is False
    articles = storage.list_articles()
    assert len(articles) == 1
    same = articles[0]
    assert same.id == article.id
    assert same.title == "Título atualizado"
    assert same.summary == "Resumo atualizado"
    assert same.categories == ("Nova",)
    assert same.image_url is None
    assert same.read is True
    assert same.starred is True

    assert storage.upsert_article(other.id, parsed()) is True
    assert len(storage.list_articles()) == 2


def test_list_articles_filters_orders_and_joins_feed_title(storage: Storage) -> None:
    f1 = storage.add_feed("https://um.example.com/rss", "Fonte Um", "")
    f2 = storage.add_feed("https://dois.example.com/rss", "Fonte Dois", "")
    storage.upsert_article(f1.id, parsed("a", title="A", published_at="2026-12-20T10:00:00+00:00"))
    storage.upsert_article(f1.id, parsed("b", title="B", published_at="2026-12-22T10:00:00+00:00"))
    storage.upsert_article(f2.id, parsed("c", title="C", published_at="2026-12-21T10:00:00+00:00"))
    storage.upsert_article(f2.id, parsed("d", title="D", published_at=""))

    by_title = {a.title: a for a in storage.list_articles()}
    assert [a.title for a in storage.list_articles()] == ["B", "C", "A", "D"]
    assert by_title["B"].feed_title == "Fonte Um"
    assert by_title["C"].feed_title == "Fonte Dois"

    b_id = by_title["B"].id
    storage.set_read(b_id, True)
    assert storage.set_starred(b_id, True) is True
    assert storage.set_starred(by_title["A"].id, True) is True
    assert storage.set_starred("nao-existe", True) is False

    assert {a.title for a in storage.list_articles(feed_id=f1.id)} == {"A", "B"}
    assert {a.title for a in storage.list_articles(unread_only=True)} == {"A", "C", "D"}
    assert {a.title for a in storage.list_articles(feed_id=f1.id, unread_only=True)} == {"A"}
    assert {a.title for a in storage.list_articles(starred_only=True)} == {"A", "B"}
    assert {a.title for a in storage.list_articles(starred_only=True, unread_only=True)} == {"A"}
    assert {a.title for a in storage.list_articles(feed_id=f2.id, starred_only=True)} == set()
    assert storage.get_article(b_id) == storage.list_articles(feed_id=f1.id)[0]
    assert storage.get_article("nao-existe") is None
    assert storage.set_starred(by_title["B"].id, False) is True
    assert {a.title for a in storage.list_articles(starred_only=True)} == {"A"}


def test_set_read_and_mark_all_read(storage: Storage) -> None:
    f1 = storage.add_feed("https://um.example.com/rss", "Um", "")
    f2 = storage.add_feed("https://dois.example.com/rss", "Dois", "")
    storage.upsert_article(f1.id, parsed("a"))
    storage.upsert_article(f1.id, parsed("b"))
    storage.upsert_article(f2.id, parsed("c"))

    a_id = storage.list_articles()[0].id
    assert storage.set_read(a_id, True) is True
    assert storage.set_read(a_id, False) is True
    assert storage.set_read("nao-existe", True) is False

    assert storage.mark_all_read(feed_id=f1.id) == 2
    assert storage.mark_all_read(feed_id=f1.id) == 0
    assert storage.mark_all_read() == 1
    assert storage.mark_all_read() == 0
    assert storage.list_articles(unread_only=True) == []


def test_unread_counts_groups_by_feed(storage: Storage) -> None:
    f1 = storage.add_feed("https://um.example.com/rss", "Um", "")
    f2 = storage.add_feed("https://dois.example.com/rss", "Dois", "")
    storage.upsert_article(f1.id, parsed("a"))
    storage.upsert_article(f1.id, parsed("b"))
    storage.upsert_article(f2.id, parsed("c"))
    assert storage.unread_counts() == {f1.id: 2, f2.id: 1}

    article_a = next(a for a in storage.list_articles() if a.guid == "a")
    storage.set_read(article_a.id, True)
    assert storage.unread_counts() == {f1.id: 1, f2.id: 1}
    storage.mark_all_read()
    assert storage.unread_counts() == {}


def test_remove_feed_cascades_articles(storage: Storage) -> None:
    feed = storage.add_feed("https://example.com/rss", "Exemplo", "")
    storage.upsert_article(feed.id, parsed())
    assert storage.remove_feed(feed.id) is True
    assert storage.remove_feed(feed.id) is False
    assert storage.list_feeds() == []
    assert storage.list_articles() == []


def test_settings_roundtrip_and_overwrite(storage: Storage) -> None:
    assert storage.get_setting("server_url") is None
    storage.set_setting("server_url", "https://rss.example.com")
    assert storage.get_setting("server_url") == "https://rss.example.com"
    storage.set_setting("server_url", "https://novo.example.com")
    assert storage.get_setting("server_url") == "https://novo.example.com"
