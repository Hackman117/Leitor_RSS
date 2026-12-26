"""Aplicativo Flet do Leitor RSS: shell escuro, navegação lateral, lista e leitor."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from itertools import groupby
from pathlib import Path
from typing import Protocol

import flet as ft

from .errors import RssError
from .fetcher import HttpFetcher
from .freshrss_backend import FreshRssApi, FreshRssBackend
from .freshrss_client import FreshRssClient
from .local_backend import (
    LocalBackend,
    ReaderBackend,
    format_mark_all_message,
    format_refresh_message,
)
from .models import Article, Feed, format_date
from .opml import (
    export_opml,
    format_opml_export_message,
    format_opml_import_message,
    parse_opml,
)
from .storage import Storage
from .suggestions import (
    FALLBACK_CATEGORY,
    SUGGESTED_FEEDS,
    SuggestedFeed,
    categorize_feed,
)
from .ui_theme import (
    ARTICLE_LIST_WIDTH,
    READING_MAX_WIDTH,
    SIDEBAR_WIDTH,
    Palette,
    palette_for,
)

TITLE = "Leitor RSS"
COMPACT_BREAKPOINT = 900
LOCAL_MODE_LABEL = "Modo local (sem servidor)"
SERVER_MODE_LABEL = "Servidor FreshRSS"
SEARCH_HINT = "Pesquisar artigos, fontes e assuntos..."
NAV_ALL = "all"
NAV_UNREAD = "unread"
NAV_STARRED = "starred"
NAV_FEED = "feed"
COLLAPSED_CATEGORIES_KEY = "collapsed_categories"


def estimate_reading_minutes(text: str) -> int:
    """Estima minutos de leitura do texto disponível (200 palavras por minuto)."""
    words = len(text.split())
    return max(1, (words + 199) // 200)


class ServerClient(FreshRssApi, Protocol):
    """Cliente de servidor usado pela UI: API do backend mais URL e fechamento."""

    api_url: str

    def close(self) -> None:
        """Fecha recursos HTTP quando o cliente é propriedade da UI."""


class RssApp:
    """Controlador e composição da interface Flet, independente de host Flutter."""

    def __init__(
        self,
        page: ft.Page,
        storage: Storage,
        local_backend: LocalBackend,
        client_factory: Callable[[str, str, str], ServerClient] = FreshRssClient,
        open_url: Callable[[str], None] | None = None,
    ) -> None:
        self._page = page
        self._storage = storage
        self._local_backend = local_backend
        self._client_factory = client_factory
        self._open_url_callback = open_url
        self._backend: ReaderBackend = local_backend
        self._server_client: ServerClient | None = None
        self._mode = "local"
        self._compact = self._is_compact()
        self._compact_view = "feeds"
        self._nav = NAV_ALL
        self._selected_feed_id: str | None = None
        self._selected_article_id: str | None = None
        self._collapsed_categories: set[str] = set()
        self._query = ""
        self._unread_only = False
        self._status = "Pronto."
        self._feeds: list[Feed] = []
        self._articles: list[Article] = []
        self._counts: dict[str, int] = {}
        self._total_unread = 0
        self._all_count = 0
        self._starred_count = 0
        self._starred_unread = 0
        self._view_title = "Todas as notícias"
        self._view_unread = 0
        self._palette: Palette = palette_for(ft.ThemeMode.DARK)

    def _logical_width(self) -> float | None:
        """Converte a largura física reportada pelo Flet em pixels lógicos (DPR)."""
        raw = self._page.width
        if raw is None:
            return None
        media = getattr(self._page, "media", None)
        ratio = getattr(media, "device_pixel_ratio", None) or 1
        return raw / ratio

    def _is_compact(self) -> bool:
        width = self._logical_width()
        return width is not None and width < COMPACT_BREAKPOINT

    def _reader_width(self) -> int:
        width = self._logical_width()
        if width is None:
            return READING_MAX_WIDTH
        available = int(width - SIDEBAR_WIDTH - ARTICLE_LIST_WIDTH - 48)
        return max(280, min(READING_MAX_WIDTH, available))

    def mount(self) -> None:
        """Configura a página e monta os controles persistentes."""
        self._page.title = TITLE
        saved_theme = self._storage.get_setting("theme_mode")
        self._page.theme_mode = (
            ft.ThemeMode.LIGHT if saved_theme == "light" else ft.ThemeMode.DARK
        )
        self._palette = palette_for(self._page.theme_mode)
        self._collapsed_categories = self._load_collapsed_categories()
        self._page.theme = ft.Theme(color_scheme_seed=ft.Colors.BLUE_GREY)
        self._page.padding = 0
        self._page.on_resize = self._on_resize

        self._mode_badge_text = ft.Text(LOCAL_MODE_LABEL, size=11, weight=ft.FontWeight.W_600)
        self._mode_badge = ft.Container(
            content=self._mode_badge_text,
            padding=ft.Padding.symmetric(horizontal=10, vertical=5),
            border_radius=14,
        )
        self._status_icon = ft.Icon(ft.Icons.INFO_OUTLINE, size=13)
        self._status_text = ft.Text(self._status, size=11, expand=True)
        self._search_field = ft.TextField(
            hint_text=SEARCH_HINT,
            prefix_icon=ft.Icons.SEARCH,
            expand=True,
            dense=True,
            border_radius=10,
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            on_change=self._on_search_change,
        )
        self._unread_filter = ft.Checkbox(
            label="Somente não lidos",
            value=False,
            on_change=self._on_unread_change,
        )
        self._articles_list = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)
        self._detail_box = ft.Column(spacing=12, scroll=ft.ScrollMode.AUTO, expand=True)
        self._reload()

    # ------------------------------------------------------------------ dados

    def _reload(self) -> None:
        self._feeds = self._backend.list_feeds()
        feed_ids = {feed.id for feed in self._feeds}
        if self._selected_feed_id not in feed_ids:
            self._selected_feed_id = None
            if self._nav == NAV_FEED:
                self._nav = NAV_ALL
        unread_only = self._nav == NAV_UNREAD or (
            self._nav in (NAV_STARRED, NAV_FEED) and self._unread_only
        )
        starred_only = self._nav == NAV_STARRED
        feed_id = self._selected_feed_id if self._nav == NAV_FEED else None
        self._articles = self._backend.list_articles(
            feed_id=feed_id,
            unread_only=unread_only,
            query=self._query,
            starred_only=starred_only,
        )
        article_ids = {article.id for article in self._articles}
        if self._selected_article_id not in article_ids:
            self._selected_article_id = None
        self._counts = self._backend.unread_counts()
        self._total_unread = sum(self._counts.values())
        self._all_count = len(self._backend.list_articles())
        starred_articles = self._backend.list_articles(starred_only=True)
        self._starred_count = len(starred_articles)
        self._starred_unread = sum(1 for article in starred_articles if not article.read)
        if self._nav == NAV_UNREAD:
            self._view_title = "Não lidos"
            self._view_unread = self._total_unread
        elif self._nav == NAV_STARRED:
            self._view_title = "Favoritos"
            self._view_unread = self._starred_unread
        elif self._nav == NAV_FEED:
            self._view_title = next(
                feed.title for feed in self._feeds if feed.id == self._selected_feed_id
            )
            self._view_unread = self._counts.get(self._selected_feed_id, 0)
        else:
            self._view_title = "Todas as notícias"
            self._view_unread = self._total_unread
        self._render()

    def _selected_article(self) -> Article | None:
        return next(
            (article for article in self._articles if article.id == self._selected_article_id),
            None,
        )

    # ---------------------------------------------------------------- desenho

    def _apply_palette(self) -> None:
        palette = self._palette
        server = self._mode == "server"
        self._mode_badge_text.value = SERVER_MODE_LABEL if server else LOCAL_MODE_LABEL
        self._mode_badge_text.color = palette.accent if server else palette.muted
        self._mode_badge.bgcolor = palette.accent_soft if server else palette.card
        self._mode_badge.border = ft.Border.all(
            1, palette.accent if server else palette.border
        )
        self._status_icon.color = palette.muted
        self._status_text.color = palette.muted
        self._status_text.value = self._status
        self._search_field.bgcolor = palette.input_bg
        self._search_field.color = palette.text
        self._search_field.border_color = palette.border
        self._search_field.focused_border_color = palette.accent
        self._search_field.hint_style = ft.TextStyle(color=palette.muted, size=13)
        self._search_field.text_size = 13

    def _render(self) -> None:
        self._apply_palette()
        self._update_articles_list()
        self._update_detail()
        self._page.clean()
        self._page.add(self._build_root())

    def _build_root(self) -> ft.Control:
        palette = self._palette
        status_bar = ft.Container(
            content=ft.Row(
                [self._status_icon, self._status_text, self._mode_badge],
                spacing=6,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.symmetric(horizontal=16, vertical=5),
            bgcolor=palette.background,
        )
        if self._compact:
            content: ft.Control = self._build_compact_view()
        else:
            content = ft.Row(
                [
                    self._build_sidebar(SIDEBAR_WIDTH),
                    self._build_articles_panel(),
                    self._build_reader_panel(),
                ],
                spacing=0,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                expand=True,
            )
        return ft.Container(
            width=self._logical_width(),
            content=ft.Column(
                [self._build_topbar(), status_bar, content],
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                expand=True,
            ),
            bgcolor=palette.background,
            expand=True,
        )

    def _build_topbar(self) -> ft.Control:
        palette = self._palette
        brand = ft.Row(
            [
                ft.Container(
                    content=ft.Icon(ft.Icons.RSS_FEED, size=18, color="#0B1016"),
                    bgcolor=palette.orange,
                    border_radius=8,
                    padding=5,
                ),
                ft.Text(TITLE, size=18, weight=ft.FontWeight.BOLD, color=palette.text),
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        label_style = ft.ButtonStyle(
            color=palette.text,
            icon_color=palette.text,
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
        )
        actions = ft.Row(
            [
                ft.TextButton(
                    content="Atualizar",
                    icon=ft.Icons.REFRESH,
                    on_click=self._on_refresh,
                    style=label_style,
                ),
                ft.TextButton(
                    content="Configurações",
                    icon=ft.Icons.SETTINGS,
                    on_click=self._on_open_settings_dialog,
                    style=label_style,
                ),
            ],
            spacing=2,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        compact_actions = ft.Row(
            [
                ft.IconButton(
                    icon=ft.Icons.REFRESH,
                    tooltip="Atualizar",
                    icon_color=palette.muted,
                    icon_size=20,
                    on_click=self._on_refresh,
                ),
                ft.IconButton(
                    icon=ft.Icons.SETTINGS,
                    tooltip="Configurações",
                    icon_color=palette.muted,
                    icon_size=20,
                    on_click=self._on_open_settings_dialog,
                ),
            ],
            spacing=2,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        if self._compact:
            content: ft.Control = ft.Column(
                [
                    ft.Row(
                        [brand, compact_actions],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        tight=True,
                    ),
                    self._search_field,
                ],
                spacing=8,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        else:
            content = ft.Row(
                [brand, self._search_field, actions],
                spacing=14,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        return ft.Container(
            content=content,
            padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            bgcolor=palette.panel,
            border=ft.Border.only(bottom=ft.BorderSide(1, palette.border)),
        )

    def _build_compact_view(self) -> ft.Control:
        if self._compact_view == "articles":
            return self._build_articles_panel()
        if self._compact_view == "detail":
            return self._build_reader_panel()
        return self._build_sidebar(None)

    def _nav_row(
        self,
        data: str,
        icon: str,
        label: str,
        count_key: str,
        count: int,
        selected: bool,
        handler: Callable[[], None],
    ) -> ft.Container:
        palette = self._palette
        return ft.Container(
            data=data,
            on_click=lambda event=None: handler(),
            bgcolor=palette.accent_soft if selected else None,
            border_radius=8,
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            content=ft.Row(
                [
                    ft.Icon(icon, size=18, color=palette.accent if selected else palette.muted),
                    ft.Text(
                        label,
                        size=13,
                        color=palette.text if selected else palette.muted,
                        weight=ft.FontWeight.W_600 if selected else ft.FontWeight.NORMAL,
                        expand=True,
                    ),
                    ft.Text(
                        str(count),
                        data=f"count:{count_key}",
                        size=12,
                        color=palette.accent if selected or count > 0 else palette.muted,
                        weight=ft.FontWeight.W_600,
                    ),
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    def _build_sidebar(self, width: int | None) -> ft.Control:
        palette = self._palette
        nav_rows = [
            self._nav_row(
                "nav:all",
                ft.Icons.ARTICLE_OUTLINED,
                "Todas as notícias",
                "all",
                self._all_count,
                self._nav == NAV_ALL,
                lambda: self._on_select_nav(NAV_ALL),
            ),
            self._nav_row(
                "nav:unread",
                ft.Icons.MARK_EMAIL_UNREAD,
                "Não lidos",
                "unread",
                self._total_unread,
                self._nav == NAV_UNREAD,
                lambda: self._on_select_nav(NAV_UNREAD),
            ),
            self._nav_row(
                "nav:starred",
                ft.Icons.STAR_OUTLINE,
                "Favoritos",
                "starred",
                self._starred_count,
                self._nav == NAV_STARRED,
                lambda: self._on_select_nav(NAV_STARRED),
            ),
        ]
        feed_controls: list[ft.Control] = []
        grouped: dict[str, list[Feed]] = {}
        for feed in self._feeds:
            category = categorize_feed(feed.title, feed.url)
            grouped.setdefault(category, []).append(feed)
        ordered_categories = sorted(
            grouped, key=lambda category: (category == FALLBACK_CATEGORY, category)
        )
        for category in ordered_categories:
            feeds = grouped[category]
            collapsed = category in self._collapsed_categories
            unread_total = sum(self._counts.get(feed.id, 0) for feed in feeds)
            feed_controls.append(
                ft.Container(
                    data=f"nav:category:{category}",
                    on_click=lambda event=None, cat=category: self._toggle_category(cat),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=6, vertical=5),
                    content=ft.Row(
                        [
                            ft.Icon(
                                ft.Icons.CHEVRON_RIGHT
                                if collapsed
                                else ft.Icons.EXPAND_MORE,
                                size=16,
                                color=palette.muted,
                            ),
                            ft.Text(
                                category.upper(),
                                size=10,
                                weight=ft.FontWeight.W_700,
                                color=palette.muted,
                                expand=True,
                            ),
                            ft.Text(
                                str(unread_total),
                                data=f"count:category:{category}",
                                size=10,
                                color=palette.accent if unread_total > 0 else palette.muted,
                                weight=ft.FontWeight.W_600,
                            ),
                        ],
                        spacing=2,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                )
            )
            if collapsed:
                continue
            for feed in feeds:
                selected = self._nav == NAV_FEED and feed.id == self._selected_feed_id
                count = self._counts.get(feed.id, 0)
                feed_controls.append(
                    ft.Container(
                        bgcolor=palette.accent_soft if selected else None,
                        border_radius=8,
                        padding=ft.Padding.only(left=0, right=2, top=2, bottom=2),
                        content=ft.Row(
                            [
                                ft.Container(
                                    data=f"nav:feed:{feed.id}",
                                    on_click=lambda event=None, fid=feed.id: self._select_feed(fid),
                                    bgcolor=palette.accent_soft if selected else None,
                                    border_radius=8,
                                    padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                    expand=True,
                                    content=ft.Row(
                                        [
                                            ft.Icon(
                                                ft.Icons.RSS_FEED,
                                                size=16,
                                                color=palette.accent if selected else palette.muted,
                                            ),
                                            ft.Text(
                                                feed.title,
                                                size=12,
                                                color=palette.text if selected else palette.muted,
                                                max_lines=1,
                                                overflow=ft.TextOverflow.ELLIPSIS,
                                                expand=True,
                                            ),
                                            ft.Text(
                                                str(count),
                                                data=f"count:feed:{feed.id}",
                                                size=11,
                                                color=palette.accent
                                                if selected or count > 0
                                                else palette.muted,
                                                weight=ft.FontWeight.W_600,
                                            ),
                                        ],
                                        spacing=6,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                    ),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE,
                                    tooltip=f"Remover {feed.title}",
                                    icon_size=14,
                                    icon_color=palette.muted,
                                    on_click=lambda event=None, fid=feed.id: self._on_remove_feed(fid),
                                ),
                            ],
                            spacing=0,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )
        if not self._feeds:
            feed_controls.append(
                ft.Container(
                    content=ft.Text(
                        "Nenhuma fonte cadastrada. Adicione um feed.",
                        size=11,
                        color=palette.muted,
                    ),
                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                )
            )
        add_button = ft.FilledButton(
            content="Adicionar fonte",
            icon=ft.Icons.ADD,
            on_click=self._on_open_add_feed_dialog,
            style=ft.ButtonStyle(
                bgcolor=palette.button,
                color=palette.text,
                icon_color=palette.text,
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                shape=ft.RoundedRectangleBorder(radius=10),
            ),
        )
        discover_button = ft.OutlinedButton(
            content="Descobrir fontes",
            icon=ft.Icons.EXPLORE_OUTLINED,
            on_click=self._on_open_suggestions_dialog,
            style=ft.ButtonStyle(
                color=palette.accent,
                icon_color=palette.accent,
                side=ft.BorderSide(1, palette.border),
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                shape=ft.RoundedRectangleBorder(radius=10),
            ),
        )
        section_header_children: list[ft.Control] = [
            ft.Text(
                "FONTES",
                size=11,
                weight=ft.FontWeight.W_700,
                color=palette.muted,
            )
        ]
        if self._feeds:
            all_collapsed = all(
                category in self._collapsed_categories for category in ordered_categories
            )
            section_header_children.append(
                ft.TextButton(
                    content="Expandir tudo" if all_collapsed else "Recolher tudo",
                    data="nav:toggle-all-categories",
                    on_click=self._toggle_all_categories,
                    style=ft.ButtonStyle(
                        color=palette.accent,
                        padding=ft.Padding.symmetric(horizontal=6, vertical=0),
                    ),
                )
            )
        return ft.Container(
            content=ft.Column(
                [
                    ft.Column([add_button, discover_button], spacing=6),
                    ft.Column(nav_rows, spacing=2),
                    ft.Row(
                        section_header_children,
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=4,
                    ),
                    ft.Column(feed_controls, spacing=2, scroll=ft.ScrollMode.AUTO, expand=True),
                ],
                spacing=10,
                expand=True,
            ),
            width=width,
            expand=width is None,
            padding=ft.Padding.all(12),
            bgcolor=palette.sidebar,
            border=ft.Border.only(right=ft.BorderSide(1, palette.border)),
        )

    def _subtitle(self) -> str:
        plural = "s" if self._view_unread != 1 else ""
        return f"{self._view_unread} não lido{plural} · Mais recentes"

    def _build_articles_panel(self) -> ft.Control:
        palette = self._palette
        children: list[ft.Control] = []
        if self._compact:
            children.append(
                ft.TextButton(
                    content="Voltar às fontes",
                    icon=ft.Icons.ARROW_BACK,
                    on_click=self._on_back_to_feeds,
                )
            )
        children.append(
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Text(
                                self._view_title,
                                size=20,
                                weight=ft.FontWeight.BOLD,
                                color=palette.text,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            ft.Text(self._subtitle(), size=11, color=palette.muted),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.DONE_ALL,
                        tooltip="Marcar tudo como lido",
                        icon_color=palette.muted,
                        icon_size=20,
                        on_click=self._on_mark_all_read,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )
        if self._nav in (NAV_STARRED, NAV_FEED):
            self._unread_filter.value = self._unread_only
            children.append(self._unread_filter)
        children.append(self._articles_list)
        return ft.Container(
            content=ft.Column(children, spacing=8, expand=True),
            width=None if self._compact else ARTICLE_LIST_WIDTH,
            expand=self._compact,
            padding=ft.Padding.all(12),
            bgcolor=palette.panel,
            border=ft.Border.only(right=ft.BorderSide(1, palette.border)),
        )

    def _build_reader_panel(self) -> ft.Control:
        palette = self._palette
        if self._compact:
            return ft.Container(
                content=ft.Column(
                    [
                        ft.TextButton(
                            content="Voltar aos artigos",
                            icon=ft.Icons.ARROW_BACK,
                            on_click=self._on_back_to_articles,
                        ),
                        self._detail_box,
                    ],
                    spacing=8,
                    expand=True,
                ),
                padding=ft.Padding.all(12),
                bgcolor=palette.background,
                expand=True,
            )
        reader_column = ft.Container(
            data="reader-content",
            content=self._detail_box,
            width=self._reader_width(),
        )
        return ft.Container(
            content=ft.Row(
                [reader_column],
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                tight=True,
                expand=True,
            ),
            padding=ft.Padding.symmetric(horizontal=24, vertical=16),
            bgcolor=palette.background,
            expand=True,
        )

    def _update_articles_list(self) -> None:
        palette = self._palette
        if not self._articles:
            self._articles_list.controls = [
                ft.Container(
                    alignment=ft.Alignment.CENTER,
                    padding=ft.Padding.symmetric(vertical=28),
                    content=ft.Column(
                        [
                            ft.Icon(ft.Icons.ARTICLE_OUTLINED, size=30, color=palette.muted),
                            ft.Text(
                                "Nenhum artigo encontrado.",
                                size=12,
                                color=palette.muted,
                                text_align=ft.TextAlign.CENTER,
                            ),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=6,
                    ),
                )
            ]
            return
        self._articles_list.controls = [
            self._build_article_card(article) for article in self._articles
        ]

    def _build_article_card(self, article: Article) -> ft.Container:
        palette = self._palette
        selected = article.id == self._selected_article_id
        row_children: list[ft.Control] = [
            ft.Container(
                width=8,
                height=8,
                border_radius=4,
                bgcolor=palette.border if article.read else palette.accent,
            ),
            ft.Column(
                [
                    ft.Text(
                        article.feed_title,
                        size=10,
                        weight=ft.FontWeight.W_700,
                        color=palette.accent,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    ft.Text(
                        article.title,
                        size=13,
                        weight=(
                            ft.FontWeight.NORMAL if article.read else ft.FontWeight.W_600
                        ),
                        color=palette.muted if article.read else palette.text,
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    ft.Text(
                        article.summary or "Sem resumo.",
                        size=11,
                        color=palette.muted,
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    ft.Text(
                        f"{format_date(article.published_at)} · "
                        f"{'Lido' if article.read else 'Não lido'}",
                        size=10,
                        color=palette.muted,
                    ),
                ],
                spacing=3,
                expand=True,
            ),
        ]
        if article.image_url:
            row_children.insert(
                1,
                ft.Image(
                    src=article.image_url,
                    width=56,
                    height=56,
                    fit=ft.BoxFit.COVER,
                    border_radius=8,
                ),
            )
        row_children.append(
            ft.IconButton(
                icon=ft.Icons.STAR if article.starred else ft.Icons.STAR_BORDER,
                tooltip=(
                    "Remover dos favoritos" if article.starred else "Adicionar aos favoritos"
                ),
                icon_size=17,
                icon_color=palette.orange if article.starred else palette.muted,
                data=f"star:{article.id}",
                on_click=lambda event=None, aid=article.id: self._on_toggle_starred(aid),
            )
        )
        return ft.Container(
            data=f"article:{article.id}",
            on_click=lambda event=None, aid=article.id: self._select_article(aid),
            bgcolor=palette.card_selected if selected else palette.card,
            border=ft.Border.all(1, palette.accent if selected else palette.border),
            border_radius=10,
            padding=ft.Padding.symmetric(horizontal=10, vertical=10),
            content=ft.Row(
                row_children,
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    def _update_detail(self) -> None:
        palette = self._palette
        article = self._selected_article()
        if article is None:
            self._detail_box.controls = [
                ft.Container(
                    alignment=ft.Alignment.CENTER,
                    padding=ft.Padding.symmetric(vertical=60),
                    content=ft.Column(
                        [
                            ft.Icon(ft.Icons.MENU_BOOK_OUTLINED, size=38, color=palette.muted),
                            ft.Text(
                                "Selecione um artigo para ler.",
                                size=13,
                                color=palette.muted,
                                text_align=ft.TextAlign.CENTER,
                            ),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=8,
                    ),
                )
            ]
            return
        kicker = (
            " • ".join(article.categories).upper()
            if article.categories
            else article.feed_title.upper()
        )
        actions: list[ft.Control] = [
            ft.IconButton(
                icon=ft.Icons.STAR if article.starred else ft.Icons.STAR_BORDER,
                tooltip=(
                    "Remover dos favoritos" if article.starred else "Adicionar aos favoritos"
                ),
                data="detail-star",
                icon_size=19,
                icon_color=palette.orange if article.starred else palette.muted,
                on_click=lambda event=None, aid=article.id: self._on_toggle_starred(aid),
            ),
            ft.IconButton(
                icon=(
                    ft.Icons.CHECK_CIRCLE if article.read else ft.Icons.CHECK_CIRCLE_OUTLINE
                ),
                tooltip="Marcar como não lido" if article.read else "Marcar como lido",
                data="detail-read",
                icon_size=19,
                icon_color=palette.accent if article.read else palette.muted,
                on_click=lambda event=None, aid=article.id: self._on_toggle_read(aid),
            ),
        ]
        if article.link:
            actions.append(
                ft.IconButton(
                    icon=ft.Icons.OPEN_IN_NEW,
                    tooltip="Abrir link",
                    data="detail-open",
                    icon_size=19,
                    icon_color=palette.muted,
                    on_click=lambda event=None, url=article.link: self._open_link(url),
                )
            )
        status_controls: list[ft.Control] = [
            ft.Text(
                "Lido" if article.read else "Não lido",
                size=11,
                weight=ft.FontWeight.W_600,
                color=palette.muted if article.read else palette.accent,
            )
        ]
        if article.starred:
            status_controls.append(
                ft.Text(
                    "Favorito",
                    size=11,
                    weight=ft.FontWeight.W_600,
                    color=palette.orange,
                )
            )
        controls: list[ft.Control] = [
            ft.Row(actions, spacing=2),
            ft.Text(
                kicker,
                size=10,
                weight=ft.FontWeight.W_700,
                color=palette.accent,
                max_lines=2,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
            ft.Text(
                article.title,
                size=26,
                weight=ft.FontWeight.BOLD,
                color=palette.text,
                selectable=True,
            ),
            ft.Text(
                f"{article.feed_title} • {format_date(article.published_at)} • "
                f"{estimate_reading_minutes(article.summary)} min de leitura",
                size=11,
                color=palette.muted,
            ),
            ft.Row(status_controls, spacing=10),
            ft.Text(
                f"Temas: {', '.join(article.categories)}" if article.categories else "Sem temas",
                size=11,
                color=palette.muted,
            ),
        ]
        if article.image_url:
            controls.append(
                ft.Image(
                    src=article.image_url,
                    data="detail-image",
                    height=260,
                    fit=ft.BoxFit.COVER,
                    border_radius=12,
                )
            )
        controls.append(
            ft.Text(
                article.summary or "Sem resumo.",
                size=14,
                color=palette.text,
                selectable=True,
            )
        )
        self._detail_box.controls = controls

    # ----------------------------------------------------------------- ações

    def _render_suggestions(
        self,
        list_column: ft.Column,
        add: Callable[[SuggestedFeed], None],
    ) -> None:
        palette = self._palette
        available_style = ft.ButtonStyle(
            color=palette.accent,
            icon_color=palette.accent,
            side=ft.BorderSide(1, palette.border),
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            shape=ft.RoundedRectangleBorder(radius=8),
        )
        added_style = ft.ButtonStyle(
            color=palette.muted,
            icon_color=palette.muted,
            side=ft.BorderSide(1, palette.border),
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            shape=ft.RoundedRectangleBorder(radius=8),
        )
        added_urls = {feed.url for feed in self._backend.list_feeds()}
        rows: list[ft.Control] = []
        for category, suggestions in groupby(
            SUGGESTED_FEEDS, key=lambda item: item.category
        ):
            rows.append(
                ft.Text(
                    category.upper(),
                    size=11,
                    weight=ft.FontWeight.W_700,
                    color=palette.accent,
                )
            )
            for suggestion in suggestions:
                if suggestion.url in added_urls:
                    action = ft.OutlinedButton(
                        content="Já adicionada",
                        icon=ft.Icons.CHECK,
                        data=f"suggestion-add:{suggestion.url}",
                        disabled=True,
                        style=added_style,
                    )
                else:
                    action = ft.OutlinedButton(
                        content="Adicionar",
                        icon=ft.Icons.ADD,
                        data=f"suggestion-add:{suggestion.url}",
                        on_click=lambda event=None, item=suggestion: add(item),
                        style=available_style,
                    )
                rows.append(
                    ft.Container(
                        data=f"suggestion:{suggestion.url}",
                        bgcolor=palette.card,
                        border=ft.Border.all(1, palette.border),
                        border_radius=10,
                        padding=ft.Padding.all(10),
                        content=ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Text(
                                            suggestion.title,
                                            size=13,
                                            weight=ft.FontWeight.W_600,
                                            color=palette.text,
                                            expand=True,
                                        ),
                                        action,
                                    ],
                                    spacing=8,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                                ft.Text(
                                    suggestion.description,
                                    size=11,
                                    color=palette.muted,
                                ),
                                ft.Text(
                                    suggestion.url,
                                    size=10,
                                    color=palette.muted,
                                    selectable=True,
                                ),
                            ],
                            spacing=3,
                        ),
                    )
                )
        list_column.controls = rows

    def _on_open_add_feed_dialog(self, event: object = None) -> None:
        palette = self._palette
        field = ft.TextField(
            label="URL do feed",
            hint_text="https://exemplo.com/rss",
            expand=True,
            autofocus=True,
        )
        error = ft.Text("", size=12, color=palette.danger)
        list_column = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO)

        def finish(feed: Feed) -> None:
            self._nav = NAV_FEED
            self._selected_feed_id = feed.id
            self._selected_article_id = None
            self._unread_only = False
            self._status = f"Fonte adicionada: {feed.title}"
            self._close_dialog()
            self._reload()

        def submit(event: object = None) -> None:
            try:
                feed = self._backend.add_feed(field.value or "")
            except RssError as exc:
                error.value = str(exc)
                self._page.update()
                return
            finish(feed)

        def add(suggestion: SuggestedFeed) -> None:
            try:
                feed = self._backend.add_feed(suggestion.url)
            except RssError as exc:
                error.value = str(exc)
                rebuild()
                self._page.update()
                return
            finish(feed)

        def rebuild() -> None:
            self._render_suggestions(list_column, add)

        field.on_submit = submit
        rebuild()
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Adicionar fonte"),
            content=ft.Column(
                [
                    ft.Text("Informe a URL de um feed RSS ou Atom."),
                    field,
                    error,
                    ft.Text(
                        "Fontes sugeridas",
                        size=13,
                        weight=ft.FontWeight.W_600,
                        color=palette.text,
                    ),
                    ft.Text(
                        "Ou escolha uma fonte sugerida e clique em Adicionar.",
                        size=12,
                        color=palette.muted,
                    ),
                    ft.Container(content=list_column, height=300, width=600),
                ],
                tight=True,
                width=620,
            ),
            actions=[
                ft.TextButton(
                    content="Cancelar",
                    on_click=lambda event=None: self._close_dialog(),
                ),
                ft.FilledButton(
                    content="Adicionar", data="add-feed-submit", on_click=submit
                ),
            ],
        )
        self._page.show_dialog(dialog)

    def _on_open_suggestions_dialog(self, event: object = None) -> None:
        palette = self._palette
        feedback = ft.Text("", size=12, color=palette.muted)
        list_column = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO)

        def rebuild() -> None:
            self._render_suggestions(list_column, add)

        def add(suggestion: SuggestedFeed) -> None:
            try:
                feed = self._backend.add_feed(suggestion.url)
            except RssError as exc:
                feedback.value = str(exc)
                feedback.color = palette.danger
                rebuild()
                self._page.update()
                return
            self._status = f"Fonte adicionada: {feed.title}"
            feedback.value = self._status
            feedback.color = palette.accent
            self._reload()
            rebuild()
            self._page.update()

        rebuild()
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Fontes sugeridas"),
            content=ft.Column(
                [
                    ft.Text(
                        "Catálogo opt-in: escolha uma fonte e clique em Adicionar. "
                        "Nada é assinado sem sua confirmação.",
                        size=12,
                        color=palette.muted,
                    ),
                    feedback,
                    ft.Container(content=list_column, height=380, width=600),
                ],
                tight=True,
                width=620,
            ),
            actions=[
                ft.TextButton(
                    content="Fechar",
                    on_click=lambda event=None: self._close_dialog(),
                )
            ],
        )
        self._page.show_dialog(dialog)

    def _on_refresh(self, event: object = None) -> None:
        report = self._backend.refresh()
        self._status = format_refresh_message(report)
        self._reload()

    def _on_mark_all_read(self, event: object = None) -> None:
        try:
            if self._selected_feed_id is None:
                count = self._backend.mark_all_read()
            else:
                count = self._backend.mark_all_read(self._selected_feed_id)
        except RssError as exc:
            self._status = str(exc)
            self._render()
            return
        self._status = format_mark_all_message(count)
        self._reload()

    def _on_remove_feed(self, feed_id: str) -> None:
        try:
            self._backend.remove_feed(feed_id)
        except RssError as exc:
            self._status = str(exc)
            self._render()
            return
        if self._selected_feed_id == feed_id:
            self._selected_feed_id = None
        self._status = "Fonte removida."
        self._reload()

    def _on_toggle_read(self, article_id: str) -> None:
        article = next(a for a in self._articles if a.id == article_id)
        try:
            self._backend.set_read(article_id, not article.read)
        except RssError as exc:
            self._status = str(exc)
            self._render()
            return
        self._status = (
            "Artigo marcado como não lido." if article.read else "Artigo marcado como lido."
        )
        self._reload()

    def _on_toggle_starred(self, article_id: str) -> None:
        article = next(a for a in self._articles if a.id == article_id)
        try:
            self._backend.set_starred(article_id, not article.starred)
        except RssError as exc:
            self._status = str(exc)
            self._render()
            return
        self._status = (
            "Artigo removido dos favoritos."
            if article.starred
            else "Artigo adicionado aos favoritos."
        )
        self._reload()

    def _load_collapsed_categories(self) -> set[str]:
        raw = self._storage.get_setting(COLLAPSED_CATEGORIES_KEY)
        if raw is None:
            return set()
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return set()
        if not isinstance(parsed, list):
            return set()
        return {item for item in parsed if isinstance(item, str)}

    def _persist_collapsed_categories(self) -> None:
        self._storage.set_setting(
            COLLAPSED_CATEGORIES_KEY,
            json.dumps(sorted(self._collapsed_categories), ensure_ascii=False),
        )

    def _toggle_category(self, category: str) -> None:
        if category in self._collapsed_categories:
            self._collapsed_categories.remove(category)
        else:
            self._collapsed_categories.add(category)
        self._persist_collapsed_categories()
        self._render()

    def _toggle_all_categories(self, event: object = None) -> None:
        categories = {categorize_feed(feed.title, feed.url) for feed in self._feeds}
        if categories.issubset(self._collapsed_categories):
            self._collapsed_categories.difference_update(categories)
        else:
            self._collapsed_categories.update(categories)
        self._persist_collapsed_categories()
        self._render()

    def _select_feed(self, feed_id: str) -> None:
        self._nav = NAV_FEED
        self._selected_feed_id = feed_id
        self._selected_article_id = None
        self._unread_only = False
        if self._compact:
            self._compact_view = "articles"
        self._reload()

    def _on_select_nav(self, mode: str) -> None:
        self._nav = mode
        self._selected_feed_id = None
        self._selected_article_id = None
        self._unread_only = False
        if self._compact:
            self._compact_view = "articles"
        self._reload()

    def _select_article(self, article_id: str) -> None:
        self._selected_article_id = article_id
        if self._compact:
            self._compact_view = "detail"
        self._render()

    def _on_search_change(self, event: object = None) -> None:
        self._query = self._search_field.value or ""
        self._reload()

    def _on_unread_change(self, event: object = None) -> None:
        self._unread_only = bool(self._unread_filter.value)
        self._reload()

    def _on_back_to_feeds(self, event: object = None) -> None:
        self._compact_view = "feeds"
        self._render()

    def _on_back_to_articles(self, event: object = None) -> None:
        self._compact_view = "articles"
        self._render()

    def _open_link(self, url: str) -> None:
        if self._open_url_callback is not None:
            self._open_url_callback(url)
        else:
            self._page.run_task(ft.UrlLauncher().launch_url, url)

    def _on_toggle_theme(self, event: object = None) -> None:
        if self._page.theme_mode == ft.ThemeMode.DARK:
            self._page.theme_mode = ft.ThemeMode.LIGHT
            self._storage.set_setting("theme_mode", "light")
        else:
            self._page.theme_mode = ft.ThemeMode.DARK
            self._storage.set_setting("theme_mode", "dark")
        self._palette = palette_for(self._page.theme_mode)
        self._render()
        self._page.update()

    def _on_resize(self, event: object = None) -> None:
        compact = self._is_compact()
        if compact != self._compact:
            self._compact = compact
            if compact:
                self._compact_view = "feeds"
        self._render()

    def _close_dialog(self) -> None:
        self._page.pop_dialog()

    def _on_open_settings_dialog(self, event: object = None) -> None:
        palette = self._palette
        saved_url = self._storage.get_setting("server_url") or ""
        saved_username = self._storage.get_setting("server_username") or ""
        is_dark = self._page.theme_mode == ft.ThemeMode.DARK
        theme_label = ft.Text(
            "Tema atual: escuro" if is_dark else "Tema atual: claro",
            size=12,
            color=palette.muted,
        )
        theme_button = ft.OutlinedButton(
            content="Usar tema claro" if is_dark else "Usar tema escuro",
            icon=ft.Icons.LIGHT_MODE if is_dark else ft.Icons.DARK_MODE,
            style=ft.ButtonStyle(
                color=palette.accent,
                icon_color=palette.accent,
                side=ft.BorderSide(1, palette.border),
            ),
        )

        def toggle_theme(event: object = None) -> None:
            self._on_toggle_theme()
            dark_now = self._page.theme_mode == ft.ThemeMode.DARK
            theme_label.value = (
                "Tema atual: escuro" if dark_now else "Tema atual: claro"
            )
            theme_button.content = (
                "Usar tema claro" if dark_now else "Usar tema escuro"
            )
            theme_button.icon = (
                ft.Icons.LIGHT_MODE if dark_now else ft.Icons.DARK_MODE
            )
            self._page.update()

        theme_button.on_click = toggle_theme
        outline_style = ft.ButtonStyle(
            color=palette.accent,
            icon_color=palette.accent,
            side=ft.BorderSide(1, palette.border),
        )
        opml_path_field = ft.TextField(
            label="Arquivo OPML",
            value=str(Path.home() / "leitor_rss.opml"),
            expand=True,
        )
        opml_feedback = ft.Text("", size=12, color=palette.muted)

        def opml_path() -> Path | None:
            raw = (opml_path_field.value or "").strip()
            if not raw:
                opml_feedback.value = "Informe o caminho do arquivo OPML."
                opml_feedback.color = palette.danger
                self._page.update()
                return None
            return Path(raw).expanduser()

        def export_opml_file(event: object = None) -> None:
            path = opml_path()
            if path is None:
                return
            feeds = self._backend.list_feeds()
            try:
                path.write_text(export_opml(feeds), encoding="utf-8")
            except OSError:
                opml_feedback.value = (
                    "Não foi possível exportar o OPML: verifique o caminho e as permissões."
                )
                opml_feedback.color = palette.danger
                self._page.update()
                return
            message = format_opml_export_message(len(feeds))
            self._status = message
            opml_feedback.value = message
            opml_feedback.color = palette.accent
            self._reload()
            self._page.update()

        def import_opml_file(event: object = None) -> None:
            path = opml_path()
            if path is None:
                return
            try:
                data = path.read_bytes()
            except OSError:
                opml_feedback.value = (
                    "Não foi possível ler o OPML: verifique o caminho e as permissões."
                )
                opml_feedback.color = palette.danger
                self._page.update()
                return
            try:
                entries = parse_opml(data)
            except RssError as exc:
                opml_feedback.value = str(exc)
                opml_feedback.color = palette.danger
                self._page.update()
                return
            imported = 0
            errors: list[str] = []
            for entry in entries:
                try:
                    self._backend.add_feed(entry.url)
                except RssError as exc:
                    errors.append(f"{entry.url}: {exc}")
                else:
                    imported += 1
            message = format_opml_import_message(imported, errors)
            self._status = message
            opml_feedback.value = message
            if errors:
                opml_feedback.color = palette.danger
            elif imported:
                opml_feedback.color = palette.accent
            else:
                opml_feedback.color = palette.muted
            self._reload()
            self._page.update()

        url_field = ft.TextField(
            label="URL do servidor",
            hint_text="https://servidor.exemplo.com",
            value=saved_url,
            expand=True,
        )
        username_field = ft.TextField(label="Usuário", value=saved_username, expand=True)
        password_field = ft.TextField(label="Senha de API", password=True, expand=True)
        error_text = ft.Text("", size=12, color=palette.danger)

        def connect(event: object = None) -> None:
            client: ServerClient | None = None
            try:
                client = self._client_factory(
                    url_field.value or "",
                    username_field.value or "",
                    password_field.value or "",
                )
                backend = FreshRssBackend(client)
                backend.connect()
            except RssError as exc:
                if client is not None:
                    client.close()
                error_text.value = str(exc)
                self._page.update()
                return
            if self._server_client is not None:
                self._server_client.close()
            self._server_client = client
            self._backend = backend
            self._mode = "server"
            self._storage.set_setting("server_url", client.api_url)
            self._storage.set_setting(
                "server_username", (username_field.value or "").strip()
            )
            self._nav = NAV_ALL
            self._selected_feed_id = None
            self._selected_article_id = None
            self._unread_only = False
            self._compact_view = "feeds"
            self._close_dialog()
            report = backend.refresh()
            self._status = format_refresh_message(report)
            self._reload()

        def use_local(event: object = None) -> None:
            self._mode = "local"
            self._backend = self._local_backend
            if self._server_client is not None:
                self._server_client.close()
                self._server_client = None
            self._nav = NAV_ALL
            self._selected_feed_id = None
            self._selected_article_id = None
            self._unread_only = False
            self._compact_view = "feeds"
            self._status = "Modo local ativado."
            self._close_dialog()
            self._reload()

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Configurações"),
            content=ft.Container(
                width=480,
                height=280,
                content=ft.Column(
                    [
                        ft.Text(
                            "Aparência",
                            size=12,
                            weight=ft.FontWeight.W_700,
                            color=palette.muted,
                        ),
                        theme_label,
                        theme_button,
                        ft.Container(height=1, bgcolor=palette.border),
                        ft.Text(
                            "Fontes (OPML)",
                            size=13,
                            weight=ft.FontWeight.W_700,
                            color=palette.text,
                        ),
                        ft.Text(
                            "Importa ou exporta as assinaturas em um arquivo OPML 2.0. "
                            "A importação adiciona as fontes pelo backend ativo.",
                            size=12,
                            color=palette.muted,
                        ),
                        opml_path_field,
                        ft.Row(
                            [
                                ft.OutlinedButton(
                                    content="Importar OPML",
                                    icon=ft.Icons.FILE_OPEN_OUTLINED,
                                    on_click=import_opml_file,
                                    style=outline_style,
                                ),
                                ft.OutlinedButton(
                                    content="Exportar OPML",
                                    icon=ft.Icons.FILE_DOWNLOAD_OUTLINED,
                                    on_click=export_opml_file,
                                    style=outline_style,
                                ),
                            ],
                            spacing=8,
                        ),
                        opml_feedback,
                        ft.Container(height=1, bgcolor=palette.border),
                        ft.Text(
                            "Servidor FreshRSS",
                            size=13,
                            weight=ft.FontWeight.W_700,
                            color=palette.text,
                        ),
                        ft.Text(
                            "Informe a URL do FreshRSS e a senha de API. "
                            "A senha é usada só em memória e não é salva.",
                            size=12,
                            color=palette.muted,
                        ),
                        url_field,
                        username_field,
                        password_field,
                        error_text,
                    ],
                    spacing=8,
                    scroll=ft.ScrollMode.AUTO,
                ),
            ),
            actions=[
                ft.TextButton(content="Usar modo local", on_click=use_local),
                ft.TextButton(content="Cancelar", on_click=lambda event=None: self._close_dialog()),
                ft.FilledButton(content="Conectar", on_click=connect),
            ],
        )
        self._page.show_dialog(dialog)


def build_default_storage() -> Storage:
    """Abre o SQLite padrão (ou o caminho indicado por LEITOR_RSS_DB)."""
    raw = os.environ.get("LEITOR_RSS_DB")
    path = Path(raw) if raw else Path.home() / ".leitor_rss" / "rss.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    return Storage(path)


def main(page: ft.Page) -> None:
    """Entrada Flet: monta o app local-first com SQLite e busca HTTP direta."""
    storage = build_default_storage()
    fetcher = HttpFetcher()
    local_backend = LocalBackend(storage, fetcher)
    RssApp(page, storage, local_backend).mount()


def run() -> None:
    """Inicia o aplicativo Flet no desktop/navegador/mobile."""
    ft.run(main)
