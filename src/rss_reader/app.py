"""Aplicativo Flet do Leitor RSS: layout desktop/compacto e modos local/servidor."""

from __future__ import annotations

import os
from collections.abc import Callable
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
from .storage import Storage

TITLE = "Leitor RSS"
COMPACT_BREAKPOINT = 760
LOCAL_MODE_LABEL = "Modo local (sem servidor)"
SERVER_MODE_LABEL = "Servidor FreshRSS"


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
        self._compact = page.width is not None and page.width < COMPACT_BREAKPOINT
        self._compact_view = "feeds"
        self._selected_feed_id: str | None = None
        self._selected_article_id: str | None = None
        self._query = ""
        self._unread_only = False
        self._starred_only = False
        self._status = "Pronto."
        self._feeds: list[Feed] = []
        self._articles: list[Article] = []
        self._counts: dict[str, int] = {}

    def mount(self) -> None:
        """Configura a página e monta os controles persistentes."""
        self._page.title = TITLE
        saved_theme = self._storage.get_setting("theme_mode")
        self._page.theme_mode = (
            ft.ThemeMode.DARK if saved_theme == "dark" else ft.ThemeMode.LIGHT
        )
        self._page.theme = ft.Theme(color_scheme_seed=ft.Colors.INDIGO)
        self._page.padding = 0
        self._page.on_resize = self._on_resize

        self._mode_badge_text = ft.Text(LOCAL_MODE_LABEL, size=12, weight=ft.FontWeight.W_600)
        self._mode_badge = ft.Container(
            content=self._mode_badge_text,
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            border_radius=12,
            bgcolor=ft.Colors.SECONDARY_CONTAINER,
        )
        self._status_text = ft.Text(self._status)
        self._add_feed_field = ft.TextField(
            label="URL do feed",
            hint_text="https://exemplo.com/rss",
            expand=True,
            on_submit=self._on_add_feed,
        )
        self._add_feed_button = ft.FilledButton(
            content="Adicionar",
            on_click=self._on_add_feed,
        )
        self._search_field = ft.TextField(
            label="Buscar",
            hint_text="Título, resumo ou tema",
            prefix_icon=ft.Icons.SEARCH,
            expand=True,
            on_change=self._on_search_change,
        )
        self._unread_checkbox = ft.Checkbox(
            label="Somente não lidos",
            value=False,
            on_change=self._on_unread_change,
        )
        self._starred_checkbox = ft.Checkbox(
            label="Somente favoritos",
            value=False,
            on_change=self._on_starred_change,
        )
        self._feeds_list = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO, expand=True)
        self._articles_list = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO, expand=True)
        self._detail_box = ft.Column(spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)
        self._refresh_button = ft.OutlinedButton(
            content="Atualizar",
            icon=ft.Icons.REFRESH,
            on_click=self._on_refresh,
        )
        self._mark_all_button = ft.OutlinedButton(
            content="Marcar tudo como lido",
            icon=ft.Icons.DONE_ALL,
            on_click=self._on_mark_all_read,
        )
        self._server_button = ft.FilledButton(
            content="Servidor",
            icon=ft.Icons.CLOUD,
            on_click=self._on_open_server_dialog,
        )
        self._theme_button = ft.IconButton(
            icon=(
                ft.Icons.LIGHT_MODE
                if self._page.theme_mode == ft.ThemeMode.DARK
                else ft.Icons.DARK_MODE
            ),
            tooltip="Alternar tema",
            on_click=self._on_toggle_theme,
        )
        self._reload()

    # ------------------------------------------------------------------ dados

    def _reload(self) -> None:
        self._feeds = self._backend.list_feeds()
        feed_ids = {feed.id for feed in self._feeds}
        if self._selected_feed_id not in feed_ids:
            self._selected_feed_id = None
        self._articles = self._backend.list_articles(
            feed_id=self._selected_feed_id,
            unread_only=self._unread_only,
            query=self._query,
            starred_only=self._starred_only,
        )
        article_ids = {article.id for article in self._articles}
        if self._selected_article_id not in article_ids:
            self._selected_article_id = None
        self._counts = self._backend.unread_counts()
        self._render()

    def _selected_article(self) -> Article | None:
        return next(
            (article for article in self._articles if article.id == self._selected_article_id),
            None,
        )

    # ---------------------------------------------------------------- desenho

    def _render(self) -> None:
        server = self._mode == "server"
        self._mode_badge_text.value = SERVER_MODE_LABEL if server else LOCAL_MODE_LABEL
        self._mode_badge.bgcolor = (
            ft.Colors.PRIMARY_CONTAINER if server else ft.Colors.SECONDARY_CONTAINER
        )
        self._status_text.value = self._status
        self._update_feeds_list()
        self._update_articles_list()
        self._update_detail()
        self._page.clean()
        self._page.add(self._build_root())

    def _build_root(self) -> ft.Control:
        header = ft.Column(
            [
                ft.Row(
                    [
                        ft.Row(
                            [
                                ft.Icon(ft.Icons.RSS_FEED, color=ft.Colors.PRIMARY),
                                ft.Text(TITLE, size=22, weight=ft.FontWeight.BOLD),
                            ],
                            spacing=8,
                        ),
                        self._mode_badge,
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                ),
                ft.Row(
                    [
                        self._refresh_button,
                        self._mark_all_button,
                        self._server_button,
                        self._theme_button,
                    ],
                    spacing=8,
                    wrap=True,
                ),
            ],
            spacing=8,
        )
        status = ft.Container(
            content=self._status_text,
            padding=10,
            border_radius=8,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
        )
        if self._compact:
            content: ft.Control = self._build_compact_view()
        else:
            content = ft.Row(
                [
                    self._build_feeds_panel(300),
                    self._build_articles_panel(),
                    self._build_detail_panel(),
                ],
                spacing=12,
                expand=True,
            )
        return ft.Container(
            content=ft.Column([header, status, content], spacing=10, expand=True),
            padding=16,
            expand=True,
        )

    def _build_compact_view(self) -> ft.Control:
        if self._compact_view == "articles":
            return self._build_articles_panel()
        if self._compact_view == "detail":
            return self._build_detail_panel()
        return self._build_feeds_panel(None)

    def _build_feeds_panel(self, width: int | None) -> ft.Control:
        return ft.Container(
            content=ft.Column(
                [
                    ft.Text("Fontes", size=16, weight=ft.FontWeight.BOLD),
                    ft.Row([self._add_feed_field, self._add_feed_button], spacing=8),
                    self._feeds_list,
                ],
                spacing=8,
                expand=True,
            ),
            width=width,
            expand=width is None,
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
        )

    def _build_articles_panel(self) -> ft.Control:
        children: list[ft.Control] = []
        if self._compact:
            children.append(
                ft.TextButton(
                    content="Voltar às fontes",
                    icon=ft.Icons.ARROW_BACK,
                    on_click=self._on_back_to_feeds,
                )
            )
        children.extend(
            [
                ft.Text("Artigos", size=16, weight=ft.FontWeight.BOLD),
                self._search_field,
                self._unread_checkbox,
                self._starred_checkbox,
                self._articles_list,
            ]
        )
        return ft.Container(
            content=ft.Column(children, spacing=8, expand=True),
            expand=True,
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
        )

    def _build_detail_panel(self) -> ft.Control:
        children: list[ft.Control] = []
        if self._compact:
            children.append(
                ft.TextButton(
                    content="Voltar aos artigos",
                    icon=ft.Icons.ARROW_BACK,
                    on_click=self._on_back_to_articles,
                )
            )
        children.extend(
            [
                ft.Text("Leitura", size=16, weight=ft.FontWeight.BOLD),
                self._detail_box,
            ]
        )
        return ft.Container(
            content=ft.Column(children, spacing=8, expand=True),
            expand=True,
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
        )

    def _update_feeds_list(self) -> None:
        total_unread = sum(self._counts.values())
        tiles: list[ft.Control] = [
            ft.ListTile(
                leading=ft.Icon(ft.Icons.FOLDER_OPEN),
                title=ft.Text("Todas as fontes"),
                subtitle=ft.Text(f"Não lidos: {total_unread}"),
                selected=self._selected_feed_id is None,
                on_click=lambda e=None: self._select_feed(None),
            )
        ]
        for feed in self._feeds:
            count = self._counts.get(feed.id, 0)
            tiles.append(
                ft.ListTile(
                    leading=ft.Icon(ft.Icons.RSS_FEED, size=18),
                    title=ft.Text(feed.title),
                    subtitle=ft.Text(f"Não lidos: {count}"),
                    selected=feed.id == self._selected_feed_id,
                    on_click=lambda e=None, fid=feed.id: self._select_feed(fid),
                    trailing=ft.IconButton(
                        icon=ft.Icons.DELETE_OUTLINE,
                        tooltip=f"Remover {feed.title}",
                        on_click=lambda e=None, fid=feed.id: self._on_remove_feed(fid),
                    ),
                )
            )
        if not self._feeds:
            tiles.append(
                ft.Text(
                    "Nenhuma fonte cadastrada. Adicione um feed acima.",
                    size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            )
        self._feeds_list.controls = tiles

    def _update_articles_list(self) -> None:
        if not self._articles:
            self._articles_list.controls = [
                ft.Text(
                    "Nenhum artigo encontrado.",
                    size=13,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            ]
            return
        tiles: list[ft.Control] = []
        for article in self._articles:
            tiles.append(
                ft.ListTile(
                    leading=ft.Icon(
                        ft.Icons.CHECK_CIRCLE_OUTLINE if article.read else ft.Icons.CIRCLE,
                        size=16,
                        color=ft.Colors.ON_SURFACE_VARIANT if article.read else ft.Colors.PRIMARY,
                    ),
                    title=ft.Text(
                        article.title,
                        weight=ft.FontWeight.NORMAL if article.read else ft.FontWeight.BOLD,
                    ),
                    subtitle=ft.Text(
                        f"{article.feed_title} • {format_date(article.published_at)} • "
                        f"{'Lido' if article.read else 'Não lido'}"
                    ),
                    selected=article.id == self._selected_article_id,
                    on_click=lambda e=None, aid=article.id: self._select_article(aid),
                    trailing=ft.IconButton(
                        icon=(
                            ft.Icons.STAR if article.starred else ft.Icons.STAR_BORDER
                        ),
                        tooltip=(
                            "Remover dos favoritos"
                            if article.starred
                            else "Adicionar aos favoritos"
                        ),
                        on_click=lambda e=None, aid=article.id: self._on_toggle_starred(aid),
                    ),
                )
            )
        self._articles_list.controls = tiles

    def _update_detail(self) -> None:
        article = self._selected_article()
        if article is None:
            self._detail_box.controls = [
                ft.Text("Selecione um artigo para ler.", color=ft.Colors.ON_SURFACE_VARIANT)
            ]
            return
        controls: list[ft.Control] = [
            ft.Text(article.title, size=20, weight=ft.FontWeight.BOLD),
            ft.Text(
                f"{article.feed_title} • {format_date(article.published_at)}",
                size=12,
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
            ft.Text(
                "Lido" if article.read else "Não lido",
                size=12,
                weight=ft.FontWeight.W_600,
            ),
        ]
        if article.starred:
            controls.append(
                ft.Text("Favorito", size=12, weight=ft.FontWeight.W_600)
            )
        controls.append(
            ft.Text(
                f"Temas: {', '.join(article.categories)}" if article.categories else "Sem temas",
                size=12,
            )
        )
        if article.image_url:
            controls.append(
                ft.Image(
                    src=article.image_url,
                    height=180,
                    border_radius=8,
                    fit=ft.BoxFit.COVER,
                )
            )
        controls.append(ft.Text(article.summary or "Sem resumo.", selectable=True))
        actions: list[ft.Control] = [
            ft.FilledButton(
                content="Marcar como não lido" if article.read else "Marcar como lido",
                on_click=lambda e=None, aid=article.id: self._on_toggle_read(aid),
            ),
            ft.OutlinedButton(
                content=(
                    "Remover dos favoritos"
                    if article.starred
                    else "Adicionar aos favoritos"
                ),
                icon=ft.Icons.STAR if article.starred else ft.Icons.STAR_BORDER,
                on_click=lambda e=None, aid=article.id: self._on_toggle_starred(aid),
            ),
        ]
        if article.link:
            actions.append(
                ft.OutlinedButton(
                    content="Abrir link",
                    icon=ft.Icons.OPEN_IN_NEW,
                    on_click=lambda e=None, url=article.link: self._open_link(url),
                )
            )
        controls.append(ft.Row(actions, spacing=8, wrap=True))
        self._detail_box.controls = controls

    # ----------------------------------------------------------------- ações

    def _on_add_feed(self, event: object = None) -> None:
        raw_url = self._add_feed_field.value or ""
        try:
            feed = self._backend.add_feed(raw_url)
        except RssError as exc:
            self._status = str(exc)
            self._render()
            return
        self._add_feed_field.value = ""
        self._selected_feed_id = feed.id
        self._selected_article_id = None
        self._status = f"Fonte adicionada: {feed.title}"
        self._reload()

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

    def _select_feed(self, feed_id: str | None) -> None:
        self._selected_feed_id = feed_id
        self._selected_article_id = None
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
        self._unread_only = bool(self._unread_checkbox.value)
        self._reload()

    def _on_starred_change(self, event: object = None) -> None:
        self._starred_only = bool(self._starred_checkbox.value)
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
            self._theme_button.icon = ft.Icons.DARK_MODE
            self._storage.set_setting("theme_mode", "light")
        else:
            self._page.theme_mode = ft.ThemeMode.DARK
            self._theme_button.icon = ft.Icons.LIGHT_MODE
            self._storage.set_setting("theme_mode", "dark")
        self._page.update()

    def _on_resize(self, event: object = None) -> None:
        event_width = getattr(event, "width", None)
        width = event_width if event_width is not None else self._page.width
        compact = width is not None and width < COMPACT_BREAKPOINT
        if compact == self._compact:
            return
        self._compact = compact
        if compact:
            self._compact_view = "feeds"
        self._render()

    def _close_dialog(self) -> None:
        self._page.pop_dialog()

    def _on_open_server_dialog(self, event: object = None) -> None:
        saved_url = self._storage.get_setting("server_url") or ""
        saved_username = self._storage.get_setting("server_username") or ""
        url_field = ft.TextField(
            label="URL do servidor",
            hint_text="https://servidor.exemplo.com",
            value=saved_url,
            expand=True,
        )
        username_field = ft.TextField(label="Usuário", value=saved_username, expand=True)
        password_field = ft.TextField(label="Senha de API", password=True, expand=True)
        error_text = ft.Text("", color=ft.Colors.ERROR)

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
            self._selected_feed_id = None
            self._selected_article_id = None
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
            self._selected_feed_id = None
            self._selected_article_id = None
            self._compact_view = "feeds"
            self._status = "Modo local ativado."
            self._close_dialog()
            self._reload()

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Conectar ao servidor FreshRSS"),
            content=ft.Column(
                [
                    ft.Text(
                        "Informe a URL do FreshRSS e a senha de API. "
                        "A senha é usada só em memória e não é salva."
                    ),
                    url_field,
                    username_field,
                    password_field,
                    error_text,
                ],
                tight=True,
                width=420,
            ),
            actions=[
                ft.TextButton(content="Usar modo local", on_click=use_local),
                ft.TextButton(content="Cancelar", on_click=lambda e=None: self._close_dialog()),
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
