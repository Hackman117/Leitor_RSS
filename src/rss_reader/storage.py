"""Persistência local-first em SQLite com migrações aditivas."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .models import Article, Feed, ParsedArticle

_MIGRATIONS: tuple[tuple[int, tuple[str, ...]], ...] = (
    (
        1,
        (
            """
            CREATE TABLE feeds (
                id TEXT PRIMARY KEY,
                url TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                site_url TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """,
            """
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
            )
            """,
            """
            CREATE TABLE app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """,
        ),
    ),
    (
        2,
        (
            "ALTER TABLE articles ADD COLUMN categories TEXT NOT NULL DEFAULT '[]'",
            "ALTER TABLE articles ADD COLUMN image_url TEXT",
        ),
    ),
    (
        3,
        (
            "ALTER TABLE articles ADD COLUMN starred INTEGER NOT NULL DEFAULT 0 CHECK (starred IN (0, 1))",
        ),
    ),
)

_ARTICLE_SELECT = """
SELECT a.id, a.feed_id, f.title AS feed_title, a.guid, a.title, a.link, a.summary,
       a.published_at, a.categories, a.image_url, a.read, a.starred
FROM articles AS a
JOIN feeds AS f ON f.id = a.feed_id
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _feed_from_row(row: sqlite3.Row) -> Feed:
    return Feed(
        id=str(row["id"]),
        url=str(row["url"]),
        title=str(row["title"]),
        site_url=str(row["site_url"]),
        created_at=str(row["created_at"]),
    )


def _article_from_row(row: sqlite3.Row) -> Article:
    return Article(
        id=str(row["id"]),
        feed_id=str(row["feed_id"]),
        feed_title=str(row["feed_title"]),
        guid=str(row["guid"]),
        title=str(row["title"]),
        link=str(row["link"]),
        summary=str(row["summary"]),
        published_at=str(row["published_at"]),
        categories=tuple(json.loads(row["categories"])),
        image_url=row["image_url"],
        read=bool(row["read"]),
        starred=bool(row["starred"]),
    )


class Storage:
    """Repositório SQLite thread-safe com migrações versionadas por user_version."""

    def __init__(self, path: str | Path) -> None:
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._migrate()

    def _migrate(self) -> None:
        version = int(self._conn.execute("PRAGMA user_version").fetchone()[0])
        for target, statements in _MIGRATIONS:
            if target <= version:
                continue
            with self._conn:
                for statement in statements:
                    self._conn.execute(statement)
                self._conn.execute(f"PRAGMA user_version = {target}")
            version = target

    def schema_version(self) -> int:
        with self._lock:
            return int(self._conn.execute("PRAGMA user_version").fetchone()[0])

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def add_feed(self, url: str, title: str, site_url: str) -> Feed:
        feed_id = uuid.uuid4().hex
        created_at = _utc_now()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO feeds (id, url, title, site_url, created_at) VALUES (?, ?, ?, ?, ?)",
                (feed_id, url, title, site_url, created_at),
            )
        return Feed(id=feed_id, url=url, title=title, site_url=site_url, created_at=created_at)

    def update_feed(self, feed_id: str, title: str, site_url: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE feeds SET title = ?, site_url = ? WHERE id = ?",
                (title, site_url, feed_id),
            )

    def get_feed(self, feed_id: str) -> Feed | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, url, title, site_url, created_at FROM feeds WHERE id = ?",
                (feed_id,),
            ).fetchone()
        return _feed_from_row(row) if row is not None else None

    def get_feed_by_url(self, url: str) -> Feed | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, url, title, site_url, created_at FROM feeds WHERE url = ?",
                (url,),
            ).fetchone()
        return _feed_from_row(row) if row is not None else None

    def list_feeds(self) -> list[Feed]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, url, title, site_url, created_at FROM feeds ORDER BY title COLLATE NOCASE, id"
            ).fetchall()
        return [_feed_from_row(row) for row in rows]

    def remove_feed(self, feed_id: str) -> bool:
        with self._lock, self._conn:
            cursor = self._conn.execute("DELETE FROM feeds WHERE id = ?", (feed_id,))
        return cursor.rowcount > 0

    def upsert_article(self, feed_id: str, article: ParsedArticle) -> bool:
        categories = json.dumps(list(article.categories), ensure_ascii=False)
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT id FROM articles WHERE feed_id = ? AND guid = ?",
                (feed_id, article.guid),
            ).fetchone()
            if row is None:
                self._conn.execute(
                    """
                    INSERT INTO articles
                        (id, feed_id, guid, title, link, summary, published_at, categories, image_url, read)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        uuid.uuid4().hex,
                        feed_id,
                        article.guid,
                        article.title,
                        article.link,
                        article.summary,
                        article.published_at,
                        categories,
                        article.image_url,
                    ),
                )
                return True
            self._conn.execute(
                """
                UPDATE articles
                SET title = ?, link = ?, summary = ?, published_at = ?, categories = ?, image_url = ?
                WHERE id = ?
                """,
                (
                    article.title,
                    article.link,
                    article.summary,
                    article.published_at,
                    categories,
                    article.image_url,
                    row["id"],
                ),
            )
            return False

    def list_articles(
        self, feed_id: str | None = None, unread_only: bool = False, starred_only: bool = False
    ) -> list[Article]:
        query = _ARTICLE_SELECT
        clauses: list[str] = []
        params: list[object] = []
        if feed_id is not None:
            clauses.append("a.feed_id = ?")
            params.append(feed_id)
        if unread_only:
            clauses.append("a.read = 0")
        if starred_only:
            clauses.append("a.starred = 1")
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY a.published_at DESC, a.rowid DESC"
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [_article_from_row(row) for row in rows]

    def get_article(self, article_id: str) -> Article | None:
        with self._lock:
            row = self._conn.execute(_ARTICLE_SELECT + " WHERE a.id = ?", (article_id,)).fetchone()
        return _article_from_row(row) if row is not None else None

    def set_read(self, article_id: str, read: bool) -> bool:
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "UPDATE articles SET read = ? WHERE id = ?",
                (int(read), article_id),
            )
        return cursor.rowcount > 0

    def set_starred(self, article_id: str, starred: bool) -> bool:
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "UPDATE articles SET starred = ? WHERE id = ?",
                (int(starred), article_id),
            )
        return cursor.rowcount > 0

    def mark_all_read(self, feed_id: str | None = None) -> int:
        with self._lock, self._conn:
            if feed_id is None:
                cursor = self._conn.execute("UPDATE articles SET read = 1 WHERE read = 0")
            else:
                cursor = self._conn.execute(
                    "UPDATE articles SET read = 1 WHERE read = 0 AND feed_id = ?",
                    (feed_id,),
                )
        return int(cursor.rowcount)

    def unread_counts(self) -> dict[str, int]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT feed_id, COUNT(*) AS total FROM articles WHERE read = 0 GROUP BY feed_id"
            ).fetchall()
        return {str(row["feed_id"]): int(row["total"]) for row in rows}

    def get_setting(self, key: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row is not None else None

    def set_setting(self, key: str, value: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO app_settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )
