from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import flet as ft
import pytest

from rss_reader.app import RssApp
from rss_reader.errors import AuthError, FetchError, ServerError
from rss_reader.local_backend import LocalBackend
from rss_reader.models import Article, Feed
from rss_reader.opml import OpmlEntry, parse_opml
from rss_reader.storage import Storage
from rss_reader.suggestions import SUGGESTED_FEEDS
from rss_reader.ui_theme import palette_for

SEARCH_HINT = "Pesquisar artigos, fontes e assuntos..."


class FakePage:
    """Página mínima que registra o que a UI Flet faria, sem host Flutter."""

    def __init__(self, width: int | None = 1200) -> None:
        self.width = width
        self.height = 800
        self.controls: list[Any] = []
        self.dialog: Any = None
        self.updates = 0
        self.on_resize: Any = None
        self.theme_mode: Any = None
        self.theme: Any = None
        self.title: Any = None
        self.padding: Any = None
        self.tasks: list[tuple[Any, tuple[Any, ...], dict[str, Any]]] = []

    def clean(self) -> None:
        self.controls.clear()

    def add(self, *controls: Any) -> None:
        self.controls.extend(controls)

    def update(self, *controls: Any) -> None:
        self.updates += 1

    def show_dialog(self, dialog: Any) -> None:
        dialog.open = True
        self.dialog = dialog

    def pop_dialog(self) -> Any:
        dialog = self.dialog
        self.dialog = None
        return dialog

    def run_task(self, handler: Any, *args: Any, **kwargs: Any) -> None:
        self.tasks.append((handler, args, kwargs))

    def resize(self, width: int) -> None:
        self.width = width
        if self.on_resize is not None:
            self.on_resize(SimpleNamespace(width=width, height=800))


class FakeFetcher:
    def __init__(self) -> None:
        self.responses: dict[str, bytes | Exception] = {}
        self.calls: list[str] = []

    def fetch(self, url: str) -> bytes:
        self.calls.append(url)
        response = self.responses[url]
        if isinstance(response, Exception):
            raise response
        return response


def rss_bytes(title: str, items: list[tuple[str, str, str]]) -> bytes:
    body = "".join(
        f"<item><guid>{guid}</guid><title>{item_title}</title>"
        f"<link>https://example.com/{guid}</link><description>{summary}</description>"
        f"<pubDate>Wed, 24 Dec 2026 12:00:00 GMT</pubDate></item>"
        for guid, item_title, summary in items
    )
    channel = f"<title>{title}</title><link>https://example.com/</link>" if title else ""
    return f'<?xml version="1.0"?><rss version="2.0"><channel>{channel}{body}</channel></rss>'.encode()


def walk(value: Any, _seen: set[int] | None = None):
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from walk(item, _seen)
        return
    fields = getattr(type(value), "__dataclass_fields__", None)
    if fields is None:
        return
    seen = _seen if _seen is not None else set()
    if id(value) in seen:
        return
    seen.add(id(value))
    yield value
    for name in fields:
        if name.startswith("_") or name == "ref" or name.isupper():
            continue
        yield from walk(getattr(value, name, None), seen)


def all_texts(value: Any) -> list[str]:
    return [c.value for c in walk(value) if isinstance(c, ft.Text) and isinstance(c.value, str)]


def has_text(value: Any, expected: str) -> bool:
    return any(expected in text for text in all_texts(value))


def has_exact_text(value: Any, expected: str) -> bool:
    return any(text == expected for text in all_texts(value))


def find_text(container: Any, expected: str) -> ft.Text:
    found = [c for c in walk(container) if isinstance(c, ft.Text) and c.value == expected]
    assert len(found) == 1, f"texto {expected!r}: encontrados {len(found)}"
    return found[0]


def root(page: FakePage) -> Any:
    assert len(page.controls) == 1
    return page.controls[0]


def find_field(container: Any, label: str) -> ft.TextField:
    found = [c for c in walk(container) if isinstance(c, ft.TextField) and c.label == label]
    assert len(found) == 1, f"campo {label!r}: encontrados {len(found)}"
    return found[0]


def find_hint_field(container: Any, hint: str) -> ft.TextField:
    found = [c for c in walk(container) if isinstance(c, ft.TextField) and c.hint_text == hint]
    assert len(found) == 1, f"campo com hint {hint!r}: encontrados {len(found)}"
    return found[0]


def find_button(container: Any, label: str) -> Any:
    found = [
        c
        for c in walk(container)
        if isinstance(c, (ft.FilledButton, ft.OutlinedButton, ft.TextButton)) and c.content == label
    ]
    assert len(found) == 1, f"botão {label!r}: encontrados {len(found)}"
    return found[0]


def has_button(container: Any, label: str) -> bool:
    return any(
        isinstance(c, (ft.FilledButton, ft.OutlinedButton, ft.TextButton)) and c.content == label
        for c in walk(container)
    )


def find_icon_button(container: Any, tooltip: str) -> ft.IconButton:
    found = [c for c in walk(container) if isinstance(c, ft.IconButton) and c.tooltip == tooltip]
    assert len(found) == 1, f"ícone {tooltip!r}: encontrados {len(found)}"
    return found[0]


def find_icon_data(container: Any, data: str) -> ft.IconButton:
    found = [c for c in walk(container) if isinstance(c, ft.IconButton) and c.data == data]
    assert len(found) == 1, f"ícone data={data!r}: encontrados {len(found)}"
    return found[0]


def has_icon_data(container: Any, data: str) -> bool:
    return any(isinstance(c, ft.IconButton) and c.data == data for c in walk(container))


def find_clickable(container: Any, data: str) -> ft.Container:
    found = [c for c in walk(container) if isinstance(c, ft.Container) and c.data == data]
    assert len(found) == 1, f"clicável {data!r}: encontrados {len(found)}"
    return found[0]


def has_clickable(container: Any, data: str) -> bool:
    return any(isinstance(c, ft.Container) and c.data == data for c in walk(container))


def article_cards(container: Any) -> list[ft.Container]:
    return [
        c
        for c in walk(container)
        if isinstance(c, ft.Container) and isinstance(c.data, str) and c.data.startswith("article:")
    ]


def find_article_card(container: Any, title: str) -> ft.Container:
    found = [
        c
        for c in article_cards(container)
        if any(
            isinstance(t, ft.Text) and t.value == title for t in walk(c)
        )
    ]
    assert len(found) == 1, f"cartão {title!r}: encontrados {len(found)}"
    return found[0]


def find_count(container: Any, key: str) -> str:
    found = [
        c
        for c in walk(container)
        if isinstance(c, ft.Text) and c.data == f"count:{key}"
    ]
    assert len(found) == 1, f"contador {key!r}: encontrados {len(found)}"
    assert isinstance(found[0].value, str)
    return found[0].value


def find_checkbox(container: Any, label: str) -> ft.Checkbox:
    found = [c for c in walk(container) if isinstance(c, ft.Checkbox) and c.label == label]
    assert len(found) == 1
    return found[0]


def has_checkbox(container: Any, label: str) -> bool:
    return any(isinstance(c, ft.Checkbox) and c.label == label for c in walk(container))


def click(control: Any) -> None:
    assert control.on_click is not None
    control.on_click()


def open_add_feed(page: FakePage) -> Any:
    click(find_button(root(page), "Adicionar fonte"))
    assert page.dialog is not None
    return page.dialog


def submit_add_feed(dialog: Any) -> None:
    found = [
        c
        for c in walk(dialog)
        if isinstance(c, ft.FilledButton) and c.data == "add-feed-submit"
    ]
    assert len(found) == 1
    click(found[0])


def open_settings(page: FakePage) -> Any:
    click(find_button(root(page), "Configurações"))
    assert page.dialog is not None
    return page.dialog


def open_suggestions(page: FakePage) -> Any:
    click(find_button(root(page), "Descobrir fontes"))
    assert page.dialog is not None
    return page.dialog


def catalog_feed(title: str) -> Any:
    found = [feed for feed in SUGGESTED_FEEDS if feed.title == title]
    assert len(found) == 1, f"sugestão {title!r}: encontradas {len(found)}"
    return found[0]


def suggestion_action(container: Any, url: str) -> Any:
    found = [
        c
        for c in walk(container)
        if isinstance(c, (ft.FilledButton, ft.OutlinedButton, ft.TextButton))
        and c.data == f"suggestion-add:{url}"
    ]
    assert len(found) == 1, f"ação da sugestão {url!r}: encontradas {len(found)}"
    return found[0]


def suggestion_actions(container: Any) -> dict[str, Any]:
    actions: dict[str, Any] = {}
    for c in walk(container):
        if (
            isinstance(c, (ft.FilledButton, ft.OutlinedButton, ft.TextButton))
            and isinstance(c.data, str)
            and c.data.startswith("suggestion-add:")
        ):
            actions[c.data.removeprefix("suggestion-add:")] = c
    return actions


class FakeServerClient:
    def __init__(
        self,
        api_url: str = "https://rss.example.com/api/greader.php",
        feeds: list[Feed] | None = None,
        articles: list[Article] | None = None,
    ) -> None:
        self.api_url = api_url
        self.feeds = list(feeds or [])
        self.articles = list(articles or [])
        self.login_calls = 0
        self.login_error: Exception | None = None
        self.list_error: Exception | None = None
        self.fetch_error: Exception | None = None
        self.quickadd_error: Exception | None = None
        self.quickadd_calls: list[str] = []
        self.added_feed: Feed | None = None
        self.added_articles: list[Article] = []
        self.unsubscribe_error: Exception | None = None
        self.unsubscribe_calls: list[str] = []
        self.edit_error: Exception | None = None
        self.edit_calls: list[tuple[str, bool]] = []
        self.edit_starred_error: Exception | None = None
        self.edit_starred_calls: list[tuple[str, bool]] = []
        self.mark_error: Exception | None = None
        self.mark_calls: list[tuple[str, int]] = []
        self.closed = 0

    def login(self) -> None:
        self.login_calls += 1
        if self.login_error is not None:
            raise self.login_error

    def list_subscriptions(self) -> list[Feed]:
        if self.list_error is not None:
            raise self.list_error
        return list(self.feeds)

    def fetch_articles(self) -> list[Article]:
        if self.fetch_error is not None:
            raise self.fetch_error
        return list(self.articles)

    def quickadd(self, feed_url: str) -> str:
        self.quickadd_calls.append(feed_url)
        if self.quickadd_error is not None:
            raise self.quickadd_error
        if self.added_feed is not None:
            self.feeds.append(self.added_feed)
        self.articles.extend(self.added_articles)
        return self.added_feed.id if self.added_feed is not None else "feed/novo"

    def unsubscribe(self, feed_id: str) -> None:
        self.unsubscribe_calls.append(feed_id)
        if self.unsubscribe_error is not None:
            raise self.unsubscribe_error
        self.feeds = [feed for feed in self.feeds if feed.id != feed_id]

    def edit_tag(self, item_id: str, read: bool) -> None:
        self.edit_calls.append((item_id, read))
        if self.edit_error is not None:
            raise self.edit_error

    def edit_starred(self, item_id: str, starred: bool) -> None:
        self.edit_starred_calls.append((item_id, starred))
        if self.edit_starred_error is not None:
            raise self.edit_starred_error

    def mark_all_read(self, stream_id: str, older_than_ns: int) -> None:
        self.mark_calls.append((stream_id, older_than_ns))
        if self.mark_error is not None:
            raise self.mark_error

    def close(self) -> None:
        self.closed += 1


class ClientFactory:
    def __init__(self, *clients: FakeServerClient) -> None:
        self.clients = list(clients)
        self.calls: list[tuple[str, str, str]] = []

    def __call__(self, url: str, username: str, password: str) -> FakeServerClient:
        self.calls.append((url, username, password))
        if len(self.clients) > 1:
            return self.clients.pop(0)
        return self.clients[0]


def feed(feed_id: str = "feed/1", title: str = "Ciência Hoje", url: str = "https://ciencia.example.com/rss") -> Feed:
    return Feed(id=feed_id, url=url, title=title, site_url="https://ciencia.example.com/", created_at="")


def article(
    article_id: str = "item-1",
    feed_id: str = "feed/1",
    title: str = "Foguete",
    read: bool = False,
    link: str = "https://example.com/a",
    summary: str = "Resumo",
    categories: tuple[str, ...] = ("Espaço",),
    image_url: str | None = None,
    starred: bool = False,
) -> Article:
    return Article(
        id=article_id,
        feed_id=feed_id,
        feed_title="Ciência Hoje",
        guid=article_id,
        title=title,
        link=link,
        summary=summary,
        published_at="2026-12-24T12:00:00+00:00",
        categories=categories,
        image_url=image_url,
        read=read,
        starred=starred,
    )


@pytest.fixture
def make_storage(tmp_path: Path):
    created: list[Storage] = []

    def factory(name: str = "rss.sqlite") -> Storage:
        storage = Storage(tmp_path / name)
        created.append(storage)
        return storage

    yield factory
    for storage in created:
        storage.close()


def build_local(
    make_storage,
    page: FakePage | None = None,
    open_url=None,
    fetcher: FakeFetcher | None = None,
) -> tuple[RssApp, FakePage, Storage, FakeFetcher, LocalBackend]:
    page = page or FakePage()
    storage = make_storage()
    fetcher = fetcher or FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    app = RssApp(page, storage, backend, open_url=open_url)
    app.mount()
    return app, page, storage, fetcher, backend


def add_rss(backend: LocalBackend, fetcher: FakeFetcher, url: str, title: str, items: list[tuple[str, str, str]]) -> Feed:
    fetcher.responses[url] = rss_bytes(title, items)
    return backend.add_feed(url)


def test_mount_renders_desktop_shell_in_dark_local_mode(make_storage) -> None:
    _app, page, storage, _fetcher, _backend = build_local(make_storage)

    assert page.title == "Leitor RSS"
    assert page.theme_mode == ft.ThemeMode.DARK
    assert storage.get_setting("theme_mode") is None
    assert page.on_resize is not None
    view = root(page)
    assert has_text(view, "Leitor RSS")
    assert has_text(view, "Modo local (sem servidor)")
    assert has_text(view, "Pronto.")
    for label in ("Todas as notícias", "Não lidos", "Favoritos", "FONTES"):
        assert has_text(view, label)
    assert has_text(view, "0 não lidos · Mais recentes")
    assert has_text(view, "Nenhuma fonte cadastrada. Adicione um feed.")
    assert has_text(view, "Nenhum artigo encontrado.")
    assert has_text(view, "Selecione um artigo para ler.")
    search = find_hint_field(view, SEARCH_HINT)
    topbar = next(
        c
        for c in walk(view)
        if isinstance(c, ft.Row) and any(child is search for child in c.controls)
    )
    assert has_text(topbar, "Modo local (sem servidor)") is False
    assert isinstance(find_button(view, "Atualizar"), ft.TextButton)
    assert isinstance(find_button(view, "Configurações"), ft.TextButton)
    assert isinstance(find_button(view, "Adicionar fonte"), ft.FilledButton)
    find_icon_button(view, "Marcar tudo como lido")
    assert find_count(view, "all") == "0"
    assert find_count(view, "unread") == "0"
    assert find_count(view, "starred") == "0"
    assert find_clickable(view, "nav:all").bgcolor is not None
    assert find_clickable(view, "nav:unread").bgcolor is None
    assert find_clickable(view, "nav:starred").bgcolor is None
    assert has_button(view, "Voltar às fontes") is False


def test_desktop_layout_uses_logical_width_and_caps_reader(make_storage) -> None:
    page = FakePage(width=1280)
    page.media = SimpleNamespace(device_pixel_ratio=1.25)
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    add_rss(backend, fetcher, "https://a.example.com/rss", "Fonte A", [("a1", "Item A", "Resumo A")])
    RssApp(page, storage, backend).mount()

    view = root(page)
    assert has_text(view, "Item A")
    assert root(page).width == 1024
    reader = find_clickable(view, "reader-content")
    assert reader.width == 426
    assert root(page).content.horizontal_alignment == ft.CrossAxisAlignment.STRETCH
    search = find_hint_field(view, SEARCH_HINT)
    topbar = next(
        c
        for c in walk(view)
        if isinstance(c, ft.Row) and any(child is search for child in c.controls)
    )
    assert topbar.tight is True


def test_compact_breakpoint_uses_logical_pixel_width(make_storage) -> None:
    page = FakePage(width=1000)
    page.media = SimpleNamespace(device_pixel_ratio=1.25)
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    add_rss(backend, fetcher, "https://a.example.com/rss", "Fonte A", [("a1", "Item A", "Resumo A")])
    RssApp(page, storage, backend).mount()

    assert article_cards(root(page)) == []
    assert root(page).width == 800
    assert has_button(root(page), "Voltar às fontes") is False

    page.resize(1200)
    view = root(page)
    assert root(page).width == 960
    assert has_text(view, "Todas as notícias")
    assert find_article_card(view, "Item A")
    assert has_button(view, "Voltar às fontes") is False

    page.resize(1400)
    assert root(page).width == 1120
    assert has_text(root(page), "Todas as notícias")


def test_unknown_width_renders_desktop_with_max_reader_width(make_storage) -> None:
    page = FakePage(width=None)
    storage = make_storage()
    backend = LocalBackend(storage, FakeFetcher())
    RssApp(page, storage, backend).mount()

    view = root(page)
    assert has_text(view, "Todas as notícias")
    assert find_clickable(view, "reader-content").width == 720
    assert has_checkbox(view, "Somente não lidos") is False


def test_add_feed_dialog_validates_adds_duplicate_and_cancels(make_storage) -> None:
    _app, page, _storage, fetcher, backend = build_local(make_storage)
    dialog = open_add_feed(page)
    assert has_text(dialog, "Adicionar fonte")
    find_field(dialog, "URL do feed").value = "ftp://invalido.example.com/rss"
    submit_add_feed(dialog)
    assert page.dialog is dialog
    assert has_text(dialog, "Use uma URL http:// ou https://.")
    assert find_field(dialog, "URL do feed").value == "ftp://invalido.example.com/rss"

    fetcher.responses["https://a.example.com/rss"] = rss_bytes(
        "Fonte A", [("a1", "Notícias de Robótica", "Braços mecânicos")]
    )
    find_field(dialog, "URL do feed").value = "https://a.example.com/rss"
    find_field(dialog, "URL do feed").on_submit()
    assert page.dialog is None
    view = root(page)
    assert has_text(view, "Fonte adicionada: Fonte A")
    assert find_count(view, "all") == "1"
    assert find_count(view, "unread") == "1"
    feed_a = backend.list_feeds()[0]
    assert find_count(view, f"feed:{feed_a.id}") == "1"
    card = find_article_card(view, "Notícias de Robótica")
    assert has_text(card, "Não lido")
    assert find_clickable(view, f"nav:feed:{feed_a.id}").bgcolor is not None

    dialog = open_add_feed(page)
    find_field(dialog, "URL do feed").value = "https://a.example.com/rss"
    submit_add_feed(dialog)
    assert page.dialog is dialog
    assert has_text(dialog, "Esta fonte já está cadastrada.")

    fetcher.responses["https://erro.example.com/rss"] = FetchError(
        "A fonte respondeu com erro HTTP 500."
    )
    find_field(dialog, "URL do feed").value = "https://erro.example.com/rss"
    submit_add_feed(dialog)
    assert page.dialog is dialog
    assert has_text(dialog, "A fonte respondeu com erro HTTP 500.")

    click(find_button(dialog, "Cancelar"))
    assert page.dialog is None


def test_select_feed_article_detail_and_toggle_read(make_storage, rss_xml: bytes) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    fetcher.responses["https://ciencia.example.com/rss"] = rss_xml
    backend = LocalBackend(storage, fetcher)
    feed_ciencia = backend.add_feed("https://ciencia.example.com/rss")
    RssApp(page, storage, backend).mount()

    view = root(page)
    assert has_text(view, "Foguete reutilizável testado")
    click(find_clickable(view, f"nav:feed:{feed_ciencia.id}"))
    view = root(page)
    assert has_text(view, "2 não lidos · Mais recentes")
    assert find_clickable(view, f"nav:feed:{feed_ciencia.id}").bgcolor is not None
    assert len(article_cards(view)) == 2
    card = find_article_card(view, "Foguete reutilizável testado")
    assert has_text(card, "Ciência Hoje")
    assert has_text(card, "Não lido")
    assert [c for c in walk(card) if isinstance(c, ft.Image)]

    click(card)
    view = root(page)
    assert has_text(view, "Ciência Hoje • 24/12/2026 12:00 UTC • 1 min de leitura")
    assert has_text(view, "Temas: Espaço, Engenharia")
    assert has_text(view, "Um foguete pousou com sucesso.")
    detail_images = [
        c
        for c in walk(view)
        if isinstance(c, ft.Image) and getattr(c, "data", None) == "detail-image"
    ]
    assert [image.src for image in detail_images] == ["https://cdn.example.com/foguete.jpg"]
    assert find_article_card(view, "Foguete reutilizável testado").bgcolor is not None
    read_button = find_icon_data(view, "detail-read")
    assert read_button.tooltip == "Marcar como lido"

    click(read_button)
    view = root(page)
    assert has_text(view, "Artigo marcado como lido.")
    assert has_exact_text(view, "Lido")
    assert find_icon_data(view, "detail-read").tooltip == "Marcar como não lido"
    assert find_count(view, "unread") == "1"
    assert find_count(view, f"feed:{feed_ciencia.id}") == "1"
    assert has_text(find_article_card(view, "Foguete reutilizável testado"), "Lido")
    assert backend.list_articles(unread_only=True)[0].guid == "artigo-2"

    click(find_icon_data(view, "detail-read"))
    view = root(page)
    assert has_text(view, "Artigo marcado como não lido.")
    assert find_count(view, "unread") == "2"
    assert find_count(view, f"feed:{feed_ciencia.id}") == "2"
    click(find_clickable(view, "nav:all"))
    view = root(page)
    assert find_clickable(view, "nav:all").bgcolor is not None
    assert has_text(view, "Robótica na indústria")
    assert has_text(view, "Foguete reutilizável testado")


def test_detail_fallbacks_and_singular_unread_subtitle(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    rss = (
        b'<?xml version="1.0"?><rss version="2.0"><channel><title>Simples</title>'
        b"<item><guid>g1</guid><title>Sem extras</title><description></description></item>"
        b"</channel></rss>"
    )
    fetcher.responses["https://simples.example.com/rss"] = rss
    feed_simples = backend.add_feed("https://simples.example.com/rss")
    RssApp(page, storage, backend).mount()

    click(find_clickable(root(page), f"nav:feed:{feed_simples.id}"))
    view = root(page)
    assert has_text(view, "1 não lido · Mais recentes")
    card = find_article_card(view, "Sem extras")
    assert [c for c in walk(card) if isinstance(c, ft.Image)] == []
    click(card)
    view = root(page)
    assert has_text(view, "Sem temas")
    assert has_text(view, "Sem resumo.")
    assert has_text(view, "1 min de leitura")
    assert has_icon_data(view, "detail-open") is False
    assert [
        c
        for c in walk(view)
        if isinstance(c, ft.Image) and getattr(c, "data", None) == "detail-image"
    ] == []


def test_search_and_navigation_filters_update_articles(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    add_rss(
        backend,
        fetcher,
        "https://a.example.com/rss",
        "Ciência Hoje",
        [("a1", "Notícias de Robótica", "Braços mecânicos")],
    )
    add_rss(backend, fetcher, "https://b.example.com/rss", "Esportes", [("b1", "Futebol", "Campeonato")])
    RssApp(page, storage, backend).mount()

    view = root(page)
    search = find_hint_field(view, SEARCH_HINT)
    search.value = "noticias robotica"
    search.on_change()
    view = root(page)
    assert has_text(view, "Notícias de Robótica")
    assert has_text(view, "Futebol") is False

    search = find_hint_field(view, SEARCH_HINT)
    search.value = "campeonato"
    search.on_change()
    view = root(page)
    assert has_text(view, "Futebol")
    assert has_text(view, "Notícias de Robótica") is False

    search = find_hint_field(view, SEARCH_HINT)
    search.value = "inexistente"
    search.on_change()
    assert has_text(root(page), "Nenhum artigo encontrado.")

    search = find_hint_field(root(page), SEARCH_HINT)
    search.value = ""
    search.on_change()
    first = next(a for a in backend.list_articles() if a.guid == "a1")
    backend.set_read(first.id, True)

    click(find_clickable(root(page), "nav:unread"))
    view = root(page)
    assert has_text(view, "Não lidos")
    assert has_text(view, "1 não lido · Mais recentes")
    assert has_text(view, "Futebol")
    assert has_text(view, "Notícias de Robótica") is False
    assert has_checkbox(view, "Somente não lidos") is False

    click(find_article_card(view, "Futebol"))
    view = root(page)
    assert find_icon_data(view, "detail-read").tooltip == "Marcar como lido"
    click(find_icon_data(view, "detail-read"))
    view = root(page)
    assert has_text(view, "Artigo marcado como lido.")
    assert has_text(view, "Nenhum artigo encontrado.")
    assert has_text(view, "Selecione um artigo para ler.")
    assert has_icon_data(view, "detail-read") is False
    assert find_count(view, "unread") == "0"

    click(find_clickable(view, "nav:all"))
    view = root(page)
    assert has_text(view, "Futebol")
    assert has_text(view, "Notícias de Robótica")
    assert has_text(view, "0 não lidos · Mais recentes")


def test_refresh_shows_success_partial_and_failure_messages(make_storage) -> None:
    empty_page = FakePage()
    empty_storage = make_storage("empty.sqlite")
    empty_fetcher = FakeFetcher()
    RssApp(empty_page, empty_storage, LocalBackend(empty_storage, empty_fetcher)).mount()
    click(find_button(root(empty_page), "Atualizar"))
    assert has_text(root(empty_page), "Nenhuma fonte cadastrada para atualizar.")

    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    url_a = "https://a.example.com/rss"
    url_b = "https://b.example.com/rss"
    fetcher.responses[url_a] = rss_bytes("Fonte A", [("a1", "Item A", "Resumo A")])
    fetcher.responses[url_b] = rss_bytes("Fonte B", [("b1", "Item B", "Resumo B")])
    backend.add_feed(url_a)
    backend.add_feed(url_b)
    RssApp(page, storage, backend).mount()

    fetcher.responses[url_a] = rss_bytes("Fonte A", [("a1", "Item A", "Resumo A"), ("a2", "Item A2", "Resumo A2")])
    fetcher.responses[url_b] = rss_bytes("Fonte B", [("b1", "Item B", "Resumo B"), ("b2", "Item B2", "Resumo B2")])
    click(find_button(root(page), "Atualizar"))
    assert has_text(root(page), "Atualizado: 2 novos artigos.")

    click(find_button(root(page), "Atualizar"))
    assert has_text(root(page), "Atualizado: nenhum artigo novo.")

    fetcher.responses[url_a] = rss_bytes(
        "Fonte A",
        [("a1", "Item A", "Resumo A"), ("a2", "Item A2", "Resumo A2"), ("a3", "Item A3", "Resumo A3")],
    )
    click(find_button(root(page), "Atualizar"))
    assert has_text(root(page), "Atualizado: 1 novo artigo.")

    fetcher.responses[url_a] = FetchError("A fonte respondeu com erro HTTP 503.")
    fetcher.responses[url_b] = rss_bytes(
        "Fonte B",
        [("b1", "Item B", "Resumo B"), ("b2", "Item B2", "Resumo B2"), ("b3", "Item B3", "Resumo B3")],
    )
    click(find_button(root(page), "Atualizar"))
    view = root(page)
    assert has_text(
        view,
        "Atualização parcial: 1 novo(s) artigo(s) em 1 fonte(s). Erros: Fonte A: A fonte respondeu com erro HTTP 503.",
    )

    fetcher.responses[url_a] = FetchError("A fonte respondeu com erro HTTP 503.")
    fetcher.responses[url_b] = FetchError("A fonte respondeu com erro HTTP 503.")
    click(find_button(root(page), "Atualizar"))
    view = root(page)
    assert has_text(
        view,
        "Falha ao atualizar: Fonte A: A fonte respondeu com erro HTTP 503.; Fonte B: A fonte respondeu com erro HTTP 503.",
    )


def test_mark_all_read_respects_selected_feed_and_updates_counts(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    feed_a = add_rss(backend, fetcher, "https://a.example.com/rss", "Fonte A", [("a1", "Item A", "Resumo A")])
    feed_b = add_rss(
        backend,
        fetcher,
        "https://b.example.com/rss",
        "Fonte B",
        [("b1", "Item B", "Resumo B"), ("b2", "Item B2", "Resumo B2")],
    )
    RssApp(page, storage, backend).mount()

    click(find_clickable(root(page), f"nav:feed:{feed_a.id}"))
    click(find_icon_button(root(page), "Marcar tudo como lido"))
    view = root(page)
    assert has_text(view, "1 artigo marcado como lido.")
    assert find_count(view, f"feed:{feed_a.id}") == "0"
    assert find_count(view, f"feed:{feed_b.id}") == "2"
    assert find_count(view, "unread") == "2"

    click(find_icon_button(view, "Marcar tudo como lido"))
    assert has_text(root(page), "Nenhum artigo para marcar como lido.")

    click(find_clickable(root(page), "nav:all"))
    click(find_icon_button(root(page), "Marcar tudo como lido"))
    view = root(page)
    assert has_text(view, "2 artigos marcados como lidos.")
    assert find_count(view, f"feed:{feed_b.id}") == "0"
    assert find_count(view, "unread") == "0"
    assert backend.unread_counts() == {}


def test_remove_feed_selected_and_unselected(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    feed_a = add_rss(backend, fetcher, "https://a.example.com/rss", "Fonte A", [("a1", "Item A", "Resumo A")])
    feed_b = add_rss(backend, fetcher, "https://b.example.com/rss", "Fonte B", [("b1", "Item B", "Resumo B")])
    RssApp(page, storage, backend).mount()

    click(find_clickable(root(page), f"nav:feed:{feed_a.id}"))
    view = root(page)
    click(find_icon_button(view, "Remover Fonte B"))
    view = root(page)
    assert has_text(view, "Fonte removida.")
    assert has_text(view, "Fonte A")
    assert has_text(view, "Item B") is False
    assert find_clickable(view, f"nav:feed:{feed_a.id}").bgcolor is not None
    assert find_count(view, "all") == "1"

    click(find_icon_button(view, "Remover Fonte A"))
    view = root(page)
    assert has_text(view, "Nenhuma fonte cadastrada. Adicione um feed.")
    assert find_clickable(view, "nav:all").bgcolor is not None
    assert has_text(view, "Nenhum artigo encontrado.")
    assert find_count(view, "all") == "0"
    assert has_clickable(view, f"nav:feed:{feed_b.id}") is False


def test_sidebar_groups_feeds_automatically_by_topic_and_collapses_with_click(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    feed_aero = add_rss(
        backend,
        fetcher,
        catalog_feed("AERO Magazine").url,
        "AERO Magazine",
        [("aero-1", "Nota de aviação", "Resumo")],
    )
    feed_nasa = add_rss(
        backend,
        fetcher,
        catalog_feed("NASA · Image of the Day").url,
        "NASA · Image of the Day",
        [("nasa-1", "Imagem do dia", "Resumo")],
    )
    feed_economia = add_rss(
        backend,
        fetcher,
        "https://meu-blog.example/rss",
        "Boletim de Economia",
        [("eco-1", "PIB cresce", "Resumo")],
    )
    feed_outras = add_rss(
        backend,
        fetcher,
        "https://bairro.example/rss",
        "Diário do bairro",
        [("bairro-1", "Nota do bairro", "Resumo")],
    )
    RssApp(page, storage, backend).mount()
    view = root(page)

    for category in ("AVIAÇÃO", "CIÊNCIA", "ECONOMIA", "OUTRAS FONTES"):
        assert sum(text == category for text in all_texts(view)) == 1
    for feed in (feed_aero, feed_nasa, feed_economia, feed_outras):
        assert has_clickable(view, f"nav:feed:{feed.id}")
    for category in ("Aviação", "Ciência", "Economia", "Outras fontes"):
        assert has_clickable(view, f"nav:category:{category}")

    click(find_clickable(view, "nav:category:Aviação"))
    view = root(page)
    assert has_clickable(view, "nav:category:Aviação")
    assert has_clickable(view, f"nav:feed:{feed_aero.id}") is False
    assert has_clickable(view, f"nav:feed:{feed_nasa.id}")
    assert has_clickable(view, f"nav:feed:{feed_economia.id}")

    click(find_clickable(view, "nav:category:Aviação"))
    view = root(page)
    assert has_clickable(view, f"nav:feed:{feed_aero.id}")


def test_sidebar_collapsed_categories_persist_and_show_group_unread_totals(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    feed_aero = add_rss(
        backend,
        fetcher,
        catalog_feed("AERO Magazine").url,
        "AERO Magazine",
        [
            ("aero-1", "Nota 1 de aviação", "Resumo"),
            ("aero-2", "Nota 2 de aviação", "Resumo"),
        ],
    )
    feed_economia = add_rss(
        backend,
        fetcher,
        "https://meu-blog.example/rss",
        "Boletim de Economia",
        [("eco-1", "PIB cresce", "Resumo")],
    )
    feed_outras = add_rss(
        backend,
        fetcher,
        "https://bairro.example/rss",
        "Diário do bairro",
        [("bairro-1", "Nota do bairro", "Resumo")],
    )
    RssApp(page, storage, backend).mount()
    view = root(page)
    assert storage.get_setting("collapsed_categories") is None
    assert find_count(view, "category:Aviação") == "2"
    assert find_count(view, "category:Economia") == "1"
    assert find_count(view, "category:Outras fontes") == "1"

    click(find_clickable(view, "nav:category:Aviação"))
    assert json.loads(storage.get_setting("collapsed_categories") or "null") == ["Aviação"]

    second_page = FakePage()
    RssApp(second_page, storage, backend).mount()
    second_view = root(second_page)
    assert has_clickable(second_view, f"nav:feed:{feed_aero.id}") is False
    assert has_clickable(second_view, f"nav:feed:{feed_economia.id}")
    assert has_clickable(second_view, f"nav:feed:{feed_outras.id}")
    assert find_count(second_view, "category:Aviação") == "2"

    click(find_clickable(second_view, "nav:category:Aviação"))
    assert json.loads(storage.get_setting("collapsed_categories") or "null") == []


def test_sidebar_collapsed_categories_ignores_invalid_saved_settings(make_storage) -> None:
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    feed = add_rss(
        backend,
        fetcher,
        catalog_feed("AERO Magazine").url,
        "AERO Magazine",
        [("aero-1", "Nota de aviação", "Resumo")],
    )
    for saved in ("not-json", '{"Aviação": true}', '["Aviação", 42]'):
        storage.set_setting("collapsed_categories", saved)
        page = FakePage()
        RssApp(page, storage, backend).mount()
        view = root(page)
        expected_collapsed = saved == '["Aviação", 42]'
        assert has_clickable(view, f"nav:feed:{feed.id}") is not expected_collapsed


def test_sidebar_collapse_all_and_expand_all_categories(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    feed_aero = add_rss(
        backend,
        fetcher,
        catalog_feed("AERO Magazine").url,
        "AERO Magazine",
        [("aero-1", "Nota de aviação", "Resumo")],
    )
    feed_economia = add_rss(
        backend,
        fetcher,
        "https://meu-blog.example/rss",
        "Boletim de Economia",
        [("eco-1", "PIB cresce", "Resumo")],
    )
    feed_outras = add_rss(
        backend,
        fetcher,
        "https://bairro.example/rss",
        "Diário do bairro",
        [("bairro-1", "Nota do bairro", "Resumo")],
    )
    RssApp(page, storage, backend).mount()
    view = root(page)

    click(find_button(view, "Recolher tudo"))
    view = root(page)
    for feed in (feed_aero, feed_economia, feed_outras):
        assert has_clickable(view, f"nav:feed:{feed.id}") is False
    assert has_clickable(view, "nav:category:Economia")
    saved = json.loads(storage.get_setting("collapsed_categories") or "null")
    assert saved == ["Aviação", "Economia", "Outras fontes"]
    assert has_button(view, "Expandir tudo")
    assert has_button(view, "Recolher tudo") is False

    click(find_button(view, "Expandir tudo"))
    view = root(page)
    for feed in (feed_aero, feed_economia, feed_outras):
        assert has_clickable(view, f"nav:feed:{feed.id}")
    assert has_button(view, "Recolher tudo")
    assert has_button(view, "Expandir tudo") is False
    assert json.loads(storage.get_setting("collapsed_categories") or "null") == []

    empty_page = FakePage()
    empty_storage = make_storage("empty.sqlite")
    RssApp(empty_page, empty_storage, LocalBackend(empty_storage, FakeFetcher())).mount()
    assert has_button(root(empty_page), "Recolher tudo") is False
    assert has_button(root(empty_page), "Expandir tudo") is False


def test_compact_navigation_flow_and_resize(make_storage, rss_xml: bytes) -> None:
    page = FakePage(width=500)
    storage = make_storage()
    fetcher = FakeFetcher()
    fetcher.responses["https://ciencia.example.com/rss"] = rss_xml
    backend = LocalBackend(storage, fetcher)
    feed_ciencia = backend.add_feed("https://ciencia.example.com/rss")
    RssApp(page, storage, backend).mount()

    view = root(page)
    assert has_text(view, "FONTES")
    assert has_clickable(view, "nav:all")
    assert has_button(view, "Voltar às fontes") is False
    assert article_cards(view) == []
    find_hint_field(view, SEARCH_HINT)
    find_icon_button(view, "Atualizar")
    find_icon_button(view, "Configurações")
    assert isinstance(find_button(view, "Adicionar fonte"), ft.FilledButton)

    click(find_clickable(view, f"nav:feed:{feed_ciencia.id}"))
    view = root(page)
    assert has_text(view, "Ciência Hoje")
    assert has_button(view, "Voltar às fontes")
    assert has_clickable(view, "nav:all") is False
    assert has_text(view, "Foguete reutilizável testado")

    click(find_article_card(view, "Foguete reutilizável testado"))
    view = root(page)
    assert has_button(view, "Voltar aos artigos")
    assert has_icon_data(view, "detail-read")
    assert has_button(view, "Voltar às fontes") is False

    click(find_button(view, "Voltar aos artigos"))
    view = root(page)
    assert has_button(view, "Voltar às fontes")
    assert has_text(view, "Foguete reutilizável testado")
    assert has_icon_data(view, "detail-read") is False

    click(find_button(view, "Voltar às fontes"))
    view = root(page)
    assert has_text(view, "FONTES")
    assert has_clickable(view, "nav:all")
    assert has_button(view, "Voltar às fontes") is False

    page.resize(500)
    assert has_clickable(root(page), "nav:all")

    page.resize(1200)
    view = root(page)
    assert has_clickable(view, "nav:all")
    assert has_text(view, "Foguete reutilizável testado")
    assert has_icon_data(view, "detail-read")
    assert has_button(view, "Voltar às fontes") is False

    page.resize(500)
    view = root(page)
    assert has_clickable(view, "nav:all")
    assert has_button(view, "Voltar às fontes") is False


def test_compact_navigation_unread_filter(make_storage) -> None:
    page = FakePage(width=500)
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    add_rss(
        backend,
        fetcher,
        "https://a.example.com/rss",
        "Fonte A",
        [("a1", "Primeiro artigo", "Resumo A"), ("a2", "Segundo artigo", "Resumo A2")],
    )
    first = next(a for a in backend.list_articles() if a.guid == "a1")
    backend.set_read(first.id, True)
    RssApp(page, storage, backend).mount()

    click(find_clickable(root(page), "nav:unread"))
    view = root(page)
    assert has_button(view, "Voltar às fontes")
    assert has_text(view, "Não lidos")
    assert has_text(view, "1 não lido · Mais recentes")
    assert has_text(view, "Primeiro artigo") is False
    assert has_text(view, "Segundo artigo")


def test_theme_in_settings_persists_and_restores_between_sessions(make_storage) -> None:
    _app, page, storage, _fetcher, backend = build_local(make_storage)
    assert page.theme_mode == ft.ThemeMode.DARK
    dark_background = root(page).bgcolor

    dialog = open_settings(page)
    assert has_text(dialog, "Configurações")
    assert has_text(dialog, "Tema atual: escuro")
    click(find_button(dialog, "Usar tema claro"))
    assert page.theme_mode == ft.ThemeMode.LIGHT
    assert storage.get_setting("theme_mode") == "light"
    assert root(page).bgcolor != dark_background
    assert has_text(page.dialog, "Tema atual: claro")
    find_button(page.dialog, "Usar tema escuro")

    click(find_button(page.dialog, "Usar tema escuro"))
    assert page.theme_mode == ft.ThemeMode.DARK
    assert storage.get_setting("theme_mode") == "dark"
    assert root(page).bgcolor == dark_background
    assert has_text(page.dialog, "Tema atual: escuro")
    click(find_button(page.dialog, "Cancelar"))
    assert page.dialog is None

    dark_page = FakePage()
    RssApp(dark_page, storage, backend).mount()
    assert dark_page.theme_mode == ft.ThemeMode.DARK

    storage.set_setting("theme_mode", "light")
    light_page = FakePage()
    RssApp(light_page, storage, backend).mount()
    assert light_page.theme_mode == ft.ThemeMode.LIGHT
    assert root(light_page).bgcolor != dark_background
    light_dialog = open_settings(light_page)
    assert has_text(light_dialog, "Tema atual: claro")
    find_button(light_dialog, "Usar tema escuro")
    click(find_button(light_dialog, "Cancelar"))

    storage.set_setting("theme_mode", "valor-invalido")
    invalid_page = FakePage()
    RssApp(invalid_page, storage, backend).mount()
    assert invalid_page.theme_mode == ft.ThemeMode.DARK


def test_settings_opml_export_writes_file_and_reports_status(
    tmp_path: Path, make_storage
) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    feed_aero = add_rss(
        backend,
        fetcher,
        "https://meu-aero.example/feed",
        "AERO Magazine",
        [("aero-1", "Nota de aviação", "Resumo")],
    )
    RssApp(page, storage, backend).mount()
    dialog = open_settings(page)
    path_field = find_field(dialog, "Arquivo OPML")
    assert path_field.value == str(Path.home() / "leitor_rss.opml")
    output = tmp_path / "feeds.opml"
    path_field.value = str(output)

    click(find_button(dialog, "Exportar OPML"))
    assert page.dialog is dialog
    assert has_text(dialog, "OPML exportado: 1 fonte.")
    assert has_text(root(page), "OPML exportado: 1 fonte.")
    assert parse_opml(output.read_bytes()) == (
        OpmlEntry(title="AERO Magazine", url=feed_aero.url),
    )
    assert page.updates >= 1

    path_field.value = "   "
    click(find_button(dialog, "Exportar OPML"))
    assert has_text(dialog, "Informe o caminho do arquivo OPML.")
    assert page.dialog is dialog

    missing = tmp_path / "pasta-inexistente" / "feeds.opml"
    path_field.value = str(missing)
    click(find_button(dialog, "Exportar OPML"))
    assert has_text(
        dialog,
        "Não foi possível exportar o OPML: verifique o caminho e as permissões.",
    )
    assert not missing.exists()
    assert page.dialog is dialog


def test_settings_opml_import_adds_feeds_and_reports_partial_errors(
    tmp_path: Path, make_storage
) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    url_um = "https://um.example/feed"
    url_dois = "https://dois.example/feed"
    url_falha = "https://falha.example/feed"
    url_tres = "https://tres.example/feed"
    fetcher.responses[url_um] = rss_bytes("Feed Um", [("u1", "Artigo Um", "Resumo")])
    fetcher.responses[url_dois] = rss_bytes(
        "Feed Dois", [("d1", "Artigo Dois", "Resumo")]
    )
    fetcher.responses[url_falha] = FetchError("Falha simulada.")
    fetcher.responses[url_tres] = rss_bytes(
        "Feed Três", [("t1", "Artigo Três", "Resumo")]
    )
    backend = LocalBackend(storage, fetcher)
    RssApp(page, storage, backend).mount()
    import_file = tmp_path / "import.opml"
    import_file.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0"><body>
  <outline text="Feed Um" xmlUrl="{url_um}" />
  <outline text="Feed Um repetido" xmlUrl="{url_um}" />
  <outline text="Feed Falha" xmlUrl="{url_falha}" />
  <outline text="Pasta">
    <outline text="Feed Dois" xmlUrl="{url_dois}" />
  </outline>
</body></opml>""",
        encoding="utf-8",
    )
    dialog = open_settings(page)
    path_field = find_field(dialog, "Arquivo OPML")
    path_field.value = str(import_file)

    click(find_button(dialog, "Importar OPML"))
    assert page.dialog is dialog
    assert [feed.title for feed in backend.list_feeds()] == ["Feed Dois", "Feed Um"]
    assert fetcher.calls == [url_um, url_falha, url_dois]
    message = (
        f"OPML importado: 2 fontes adicionadas. Erros: {url_falha}: Falha simulada."
    )
    assert find_text(dialog, message).color == palette_for(page.theme_mode).danger
    assert has_text(root(page), message)
    assert has_text(root(page), "Feed Um")
    assert has_text(root(page), "Feed Dois")
    assert page.updates >= 1

    success_file = tmp_path / "ok.opml"
    success_file.write_text(
        f'<opml version="2.0"><body><outline xmlUrl="{url_tres}" /></body></opml>',
        encoding="utf-8",
    )
    path_field.value = str(success_file)
    click(find_button(dialog, "Importar OPML"))
    assert page.dialog is dialog
    assert find_text(dialog, "OPML importado: 1 fonte adicionada.").color == (
        palette_for(page.theme_mode).accent
    )
    assert [feed.title for feed in backend.list_feeds()] == [
        "Feed Dois",
        "Feed Três",
        "Feed Um",
    ]
    assert has_text(root(page), "Feed Três")


def test_settings_opml_import_reports_empty_invalid_and_unreadable_files(
    tmp_path: Path, make_storage
) -> None:
    page = FakePage()
    storage = make_storage()
    backend = LocalBackend(storage, FakeFetcher())
    RssApp(page, storage, backend).mount()
    dialog = open_settings(page)
    path_field = find_field(dialog, "Arquivo OPML")

    path_field.value = "  "
    click(find_button(dialog, "Importar OPML"))
    assert has_text(dialog, "Informe o caminho do arquivo OPML.")

    missing = tmp_path / "nao-existe.opml"
    path_field.value = str(missing)
    click(find_button(dialog, "Importar OPML"))
    assert has_text(
        dialog,
        "Não foi possível ler o OPML: verifique o caminho e as permissões.",
    )

    malformed = tmp_path / "malformado.opml"
    malformed.write_bytes(b"<opml><body>")
    path_field.value = str(malformed)
    click(find_button(dialog, "Importar OPML"))
    assert has_text(dialog, "Arquivo OPML inválido.")

    empty = tmp_path / "vazio.opml"
    empty.write_text('<opml version="2.0"><body /></opml>', encoding="utf-8")
    path_field.value = str(empty)
    click(find_button(dialog, "Importar OPML"))
    assert find_text(dialog, "Nenhuma fonte encontrada no OPML.").color == (
        palette_for(page.theme_mode).muted
    )
    assert page.dialog is dialog
    assert backend.list_feeds() == []
    assert backend.list_articles() == []


def test_settings_opml_uses_active_server_backend(
    tmp_path: Path, make_storage
) -> None:
    page = FakePage()
    storage = make_storage()
    fake = FakeServerClient(
        feeds=[feed("feed/1", "Ciência Hoje")],
        articles=[article("i1", "feed/1", "Foguete")],
    )
    factory = ClientFactory(fake)
    RssApp(
        page,
        storage,
        LocalBackend(storage, FakeFetcher()),
        client_factory=factory,
    ).mount()
    dialog = open_settings(page)
    find_field(dialog, "URL do servidor").value = "https://rss.example.com"
    find_field(dialog, "Usuário").value = "luiz"
    find_field(dialog, "Senha de API").value = "senha-teste"
    click(find_button(dialog, "Conectar"))
    assert page.dialog is None

    output = tmp_path / "servidor.opml"
    dialog = open_settings(page)
    find_field(dialog, "Arquivo OPML").value = str(output)
    click(find_button(dialog, "Exportar OPML"))
    assert parse_opml(output.read_bytes()) == (
        OpmlEntry(title="Ciência Hoje", url="https://ciencia.example.com/rss"),
    )

    fake.added_feed = feed("feed/2", "Nova Fonte", "https://nova.example/rss")
    import_file = tmp_path / "servidor-import.opml"
    import_file.write_text(
        '<opml version="2.0"><body>'
        '<outline xmlUrl="https://nova.example/rss" />'
        "</body></opml>",
        encoding="utf-8",
    )
    find_field(dialog, "Arquivo OPML").value = str(import_file)
    click(find_button(dialog, "Importar OPML"))
    assert fake.quickadd_calls == ["https://nova.example/rss"]
    assert has_text(dialog, "OPML importado: 1 fonte adicionada.")
    assert has_text(root(page), "Nova Fonte")
    assert page.dialog is dialog


def test_toggle_favorite_from_card_and_detail_updates_ui(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    add_rss(backend, fetcher, "https://a.example.com/rss", "Ciência Hoje", [("a1", "Foguete", "Resumo")])
    target = backend.list_articles()[0]
    RssApp(page, storage, backend).mount()

    view = root(page)
    star = find_icon_data(view, f"star:{target.id}")
    assert star.icon == ft.Icons.STAR_BORDER
    assert star.tooltip == "Adicionar aos favoritos"

    click(star)
    view = root(page)
    assert has_text(view, "Artigo adicionado aos favoritos.")
    star = find_icon_data(view, f"star:{target.id}")
    assert star.icon == ft.Icons.STAR
    assert star.tooltip == "Remover dos favoritos"
    assert find_count(view, "starred") == "1"
    assert backend.list_articles(starred_only=True)[0].guid == "a1"

    click(find_article_card(view, "Foguete"))
    view = root(page)
    assert has_exact_text(view, "Favorito")
    detail_star = find_icon_data(view, "detail-star")
    assert detail_star.tooltip == "Remover dos favoritos"

    click(detail_star)
    view = root(page)
    assert has_text(view, "Artigo removido dos favoritos.")
    assert has_exact_text(view, "Favorito") is False
    assert find_icon_data(view, "detail-star").tooltip == "Adicionar aos favoritos"
    assert find_icon_data(view, f"star:{target.id}").icon == ft.Icons.STAR_BORDER
    assert find_count(view, "starred") == "0"
    assert backend.list_articles(starred_only=True) == []


def test_favorites_view_and_contextual_unread_refinement(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    add_rss(
        backend,
        fetcher,
        "https://a.example.com/rss",
        "Ciência Hoje",
        [("a1", "Favorito Um", "Resumo"), ("a2", "Outro Artigo", "Resumo")],
    )
    favorite = next(a for a in backend.list_articles() if a.guid == "a1")
    assert backend.set_starred(favorite.id, True) is True
    RssApp(page, storage, backend).mount()

    click(find_clickable(root(page), "nav:starred"))
    view = root(page)
    assert has_text(view, "Favoritos")
    assert has_text(view, "1 não lido · Mais recentes")
    assert has_text(view, "Favorito Um")
    assert has_text(view, "Outro Artigo") is False
    checkbox = find_checkbox(view, "Somente não lidos")
    assert checkbox.value is False

    click(find_article_card(view, "Favorito Um"))
    view = root(page)
    click(find_icon_data(view, "detail-read"))
    view = root(page)
    assert has_text(view, "Artigo marcado como lido.")
    assert has_exact_text(view, "Lido")
    assert has_text(view, "0 não lidos · Mais recentes")
    assert has_text(view, "Favorito Um")

    checkbox = find_checkbox(view, "Somente não lidos")
    checkbox.value = True
    checkbox.on_change()
    view = root(page)
    assert has_text(view, "Nenhum artigo encontrado.")
    assert has_text(view, "Selecione um artigo para ler.")

    checkbox = find_checkbox(view, "Somente não lidos")
    checkbox.value = False
    checkbox.on_change()
    view = root(page)
    assert has_text(view, "Favorito Um")

    click(find_clickable(view, "nav:all"))
    view = root(page)
    assert has_text(view, "Favorito Um")
    assert has_text(view, "Outro Artigo")
    assert has_checkbox(view, "Somente não lidos") is False


def test_feed_view_contextual_unread_filter(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    feed_a = add_rss(
        backend,
        fetcher,
        "https://a.example.com/rss",
        "Fonte A",
        [("a1", "Lido", "Resumo"), ("a2", "Pendente", "Resumo")],
    )
    first = next(a for a in backend.list_articles() if a.guid == "a1")
    backend.set_read(first.id, True)
    RssApp(page, storage, backend).mount()

    click(find_clickable(root(page), f"nav:feed:{feed_a.id}"))
    view = root(page)
    assert has_text(view, "Lido")
    assert has_text(view, "Pendente")
    checkbox = find_checkbox(view, "Somente não lidos")
    checkbox.value = True
    checkbox.on_change()
    view = root(page)
    assert has_text(view, "Pendente")
    assert has_text(view, "Lido") is False
    assert has_text(view, "1 não lido · Mais recentes")


def test_server_dialog_success_persists_only_url_and_username(make_storage, tmp_path: Path) -> None:
    page = FakePage()
    storage = make_storage()
    fake = FakeServerClient(
        feeds=[feed("feed/1", "Ciência Hoje"), feed("feed/2", "Esportes", "https://esportes.example.com/rss")],
        articles=[article("i1", "feed/1", "Foguete"), article("i2", "feed/2", "Futebol")],
    )
    factory = ClientFactory(fake)
    RssApp(page, storage, LocalBackend(storage, FakeFetcher()), client_factory=factory).mount()

    dialog = open_settings(page)
    assert has_text(dialog, "Configurações")
    assert has_text(dialog, "Servidor FreshRSS")
    password_field = find_field(dialog, "Senha de API")
    assert password_field.password is True
    assert password_field.value == ""
    find_field(dialog, "URL do servidor").value = "https://rss.example.com"
    find_field(dialog, "Usuário").value = "luiz"
    password_field.value = "senha-super-secreta"
    click(find_button(dialog, "Conectar"))

    assert page.dialog is None
    assert factory.calls == [("https://rss.example.com", "luiz", "senha-super-secreta")]
    assert fake.login_calls == 1
    assert fake.closed == 0
    view = root(page)
    assert has_text(view, "Servidor FreshRSS")
    assert has_text(view, "Atualizado: 2 novos artigos.")
    assert has_text(view, "Ciência Hoje")
    assert has_text(view, "Esportes")
    assert has_text(view, "Foguete")
    assert has_text(view, "Futebol")
    assert find_count(view, "all") == "2"
    assert storage.get_setting("server_url") == "https://rss.example.com/api/greader.php"
    assert storage.get_setting("server_username") == "luiz"
    assert storage.get_setting("server_password") is None
    db_bytes = (tmp_path / "rss.sqlite").read_bytes()
    assert b"senha-super-secreta" not in db_bytes

    dialog = open_settings(page)
    assert find_field(dialog, "URL do servidor").value == "https://rss.example.com/api/greader.php"
    assert find_field(dialog, "Usuário").value == "luiz"
    reopened_password = find_field(dialog, "Senha de API")
    assert reopened_password.value == ""
    assert reopened_password.password is True
    click(find_button(dialog, "Cancelar"))
    assert page.dialog is None
    assert has_text(root(page), "Servidor FreshRSS")


def test_server_dialog_validation_and_auth_errors_keep_local_mode(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    RssApp(page, storage, LocalBackend(storage, FakeFetcher())).mount()

    dialog = open_settings(page)
    find_field(dialog, "URL do servidor").value = "ftp://servidor.example.com"
    find_field(dialog, "Usuário").value = "luiz"
    find_field(dialog, "Senha de API").value = "senha"
    click(find_button(dialog, "Conectar"))
    assert page.dialog is dialog
    assert has_text(page.dialog, "Use uma URL http:// ou https://.")
    assert has_text(root(page), "Modo local (sem servidor)")
    assert storage.get_setting("server_url") is None

    click(find_button(page.dialog, "Cancelar"))
    fake = FakeServerClient()
    fake.login_error = AuthError(
        "O servidor recusou as credenciais. Verifique usuário e senha de API."
    )
    factory = ClientFactory(fake)
    app2_page = FakePage()
    storage2 = make_storage("rss2.sqlite")
    RssApp(app2_page, storage2, LocalBackend(storage2, FakeFetcher()), client_factory=factory).mount()
    dialog = open_settings(app2_page)
    find_field(dialog, "URL do servidor").value = "https://rss.example.com"
    find_field(dialog, "Usuário").value = "luiz"
    find_field(dialog, "Senha de API").value = "errada"
    click(find_button(dialog, "Conectar"))

    assert app2_page.dialog is dialog
    assert has_text(
        app2_page.dialog,
        "O servidor recusou as credenciais. Verifique usuário e senha de API.",
    )
    assert fake.closed == 1
    assert has_text(root(app2_page), "Modo local (sem servidor)")
    assert storage2.get_setting("server_url") is None


def test_server_reconnect_use_local_and_operation_errors(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    local_backend = LocalBackend(storage, fetcher)
    add_rss(
        local_backend,
        fetcher,
        "https://local.example.com/rss",
        "Fonte Local",
        [("l1", "Item Local", "Resumo")],
    )
    fake1 = FakeServerClient(
        feeds=[feed("feed/1", "Ciência Hoje"), feed("feed/2", "Esportes", "https://esportes.example.com/rss")],
        articles=[article("i1", "feed/1", "Foguete"), article("i2", "feed/2", "Futebol")],
    )
    fake2 = FakeServerClient(
        api_url="https://novo.example.com/api/greader.php",
        feeds=[feed("feed/9", "Outra Fonte")],
        articles=[article("i9", "feed/9", "Outro Artigo")],
    )
    factory = ClientFactory(fake1, fake2)
    RssApp(page, storage, local_backend, client_factory=factory).mount()

    dialog = open_settings(page)
    find_field(dialog, "URL do servidor").value = "https://rss.example.com"
    find_field(dialog, "Usuário").value = "luiz"
    find_field(dialog, "Senha de API").value = "senha"
    click(find_button(dialog, "Conectar"))
    assert has_text(root(page), "Foguete")

    fake1.quickadd_error = ServerError("O servidor recusou a assinatura da fonte.")
    dialog = open_add_feed(page)
    find_field(dialog, "URL do feed").value = "https://nova.example.com/rss"
    submit_add_feed(dialog)
    assert page.dialog is dialog
    assert has_text(dialog, "O servidor recusou a assinatura da fonte.")
    click(find_button(dialog, "Cancelar"))

    click(find_article_card(root(page), "Foguete"))
    view = root(page)
    fake1.edit_starred_error = ServerError("Falha ao favoritar")
    click(find_icon_data(view, "detail-star"))
    view = root(page)
    assert has_text(view, "Falha ao favoritar")
    assert has_exact_text(view, "Favorito") is False
    fake1.edit_starred_error = None
    click(find_icon_data(view, "detail-star"))
    view = root(page)
    assert has_text(view, "Artigo adicionado aos favoritos.")
    assert has_exact_text(view, "Favorito")
    assert find_icon_data(view, "detail-star").tooltip == "Remover dos favoritos"
    assert fake1.edit_starred_calls == [("i1", True), ("i1", True)]

    fake1.edit_error = ServerError("Falha ao editar tag")
    click(find_icon_data(view, "detail-read"))
    view = root(page)
    assert has_text(view, "Falha ao editar tag")
    assert has_exact_text(view, "Não lido")

    fake1.mark_error = ServerError("Falha ao marcar tudo")
    click(find_icon_button(view, "Marcar tudo como lido"))
    view = root(page)
    assert has_text(view, "Falha ao marcar tudo")
    assert find_count(view, "feed:feed/1") == "1"

    fake1.edit_error = None
    click(find_icon_data(view, "detail-read"))
    view = root(page)
    assert has_text(view, "Artigo marcado como lido.")
    assert has_exact_text(view, "Lido")
    assert find_count(view, "feed:feed/1") == "0"

    fake1.unsubscribe_error = ServerError("Falha ao desassinar")
    click(find_icon_button(view, "Remover Ciência Hoje"))
    view = root(page)
    assert has_text(view, "Falha ao desassinar")
    assert has_text(view, "Ciência Hoje")

    fake1.list_error = ServerError("Servidor fora do ar")
    click(find_button(view, "Atualizar"))
    view = root(page)
    assert has_text(view, "Falha ao atualizar: Servidor fora do ar")
    assert has_text(view, "Ciência Hoje")

    fake1.list_error = None
    fake1.quickadd_error = None
    fake1.mark_error = None
    fake1.unsubscribe_error = None
    fake1.added_feed = feed("feed/3", "Nova Fonte", "https://nova.example.com/rss")
    fake1.added_articles = [article("i3", "feed/3", "Artigo Novo")]
    dialog = open_add_feed(page)
    find_field(dialog, "URL do feed").value = "https://nova.example.com/rss"
    submit_add_feed(dialog)
    assert page.dialog is None
    view = root(page)
    assert has_text(view, "Fonte adicionada: Nova Fonte")
    assert has_text(view, "Artigo Novo")

    dialog = open_settings(page)
    assert find_field(dialog, "URL do servidor").value == "https://rss.example.com/api/greader.php"
    find_field(dialog, "URL do servidor").value = "https://novo.example.com"
    find_field(dialog, "Usuário").value = "luiz"
    find_field(dialog, "Senha de API").value = "senha2"
    click(find_button(dialog, "Conectar"))
    assert fake1.closed == 1
    view = root(page)
    assert has_text(view, "Outro Artigo")
    assert storage.get_setting("server_url") == "https://novo.example.com/api/greader.php"

    dialog = open_settings(page)
    click(find_button(dialog, "Usar modo local"))
    assert fake2.closed == 1
    view = root(page)
    assert has_text(view, "Modo local (sem servidor)")
    assert has_text(view, "Modo local ativado.")
    assert has_text(view, "Fonte Local")
    assert has_text(view, "Outro Artigo") is False

    dialog = open_settings(page)
    click(find_button(dialog, "Usar modo local"))
    assert has_text(root(page), "Modo local ativado.")
    assert fake2.closed == 1


def test_open_link_callback_and_default_flet_launcher(make_storage, rss_xml: bytes) -> None:
    opened: list[str] = []
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    fetcher.responses["https://ciencia.example.com/rss"] = rss_xml
    backend = LocalBackend(storage, fetcher)
    backend.add_feed("https://ciencia.example.com/rss")
    RssApp(page, storage, backend, open_url=opened.append).mount()

    click(find_article_card(root(page), "Foguete reutilizável testado"))
    click(find_icon_data(root(page), "detail-open"))
    assert opened == ["https://ciencia.example.com/foguete"]

    page2 = FakePage()
    storage2 = make_storage("rss2.sqlite")
    fetcher2 = FakeFetcher()
    fetcher2.responses["https://ciencia.example.com/rss"] = rss_xml
    backend2 = LocalBackend(storage2, fetcher2)
    backend2.add_feed("https://ciencia.example.com/rss")
    RssApp(page2, storage2, backend2).mount()
    click(find_article_card(root(page2), "Foguete reutilizável testado"))
    click(find_icon_data(root(page2), "detail-open"))
    assert len(page2.tasks) == 1
    handler, args, kwargs = page2.tasks[0]
    assert handler.__name__ == "launch_url"
    assert args == ("https://ciencia.example.com/foguete",)
    assert kwargs == {}


def test_add_feed_dialog_lists_suggestions_without_adding_before_click(make_storage) -> None:
    _app, page, _storage, fetcher, backend = build_local(make_storage)
    existing = catalog_feed("CISA · Alertas e avisos")
    add_rss(backend, fetcher, existing.url, "CISA", [("cisa-0", "Alerta", "Resumo")])
    fetcher.calls.clear()

    dialog = open_add_feed(page)
    assert has_text(dialog, "Fontes sugeridas")
    assert has_text(dialog, "Ou escolha uma fonte sugerida")
    texts = all_texts(dialog)
    text_set = set(texts)
    actions = suggestion_actions(dialog)
    for suggestion in SUGGESTED_FEEDS:
        assert suggestion.category.upper() in text_set
        assert suggestion.title in text_set
        assert suggestion.description in text_set
        assert suggestion.url in text_set
        button = actions[suggestion.url]
        if suggestion.url == existing.url:
            assert button.content == "Já adicionada"
            assert button.disabled is True
            assert button.on_click is None
        else:
            assert button.content == "Adicionar"
            assert not button.disabled
            assert button.on_click is not None
    for category in sorted({item.category for item in SUGGESTED_FEEDS}):
        assert sum(text == category.upper() for text in texts) == 1
    assert fetcher.calls == []
    assert [feed.url for feed in backend.list_feeds()] == [existing.url]


def test_add_feed_dialog_adds_suggestion_after_click(make_storage) -> None:
    _app, page, _storage, fetcher, backend = build_local(make_storage)
    target = catalog_feed("NASA · Image of the Day")
    fetcher.responses[target.url] = rss_bytes(
        "NASA APOD", [("apod-1", "Galáxia distante", "Resumo")]
    )

    dialog = open_add_feed(page)
    assert fetcher.calls == []
    click(suggestion_action(dialog, target.url))

    assert fetcher.calls == [target.url]
    assert page.dialog is None
    feeds = backend.list_feeds()
    assert [(feed.title, feed.url) for feed in feeds] == [("NASA APOD", target.url)]
    view = root(page)
    assert has_text(view, "Fonte adicionada: NASA APOD")
    assert has_text(view, "NASA APOD")
    assert has_text(view, "Galáxia distante")
    assert find_count(view, "all") == "1"
    assert find_count(view, "unread") == "1"
    assert find_count(view, f"feed:{feeds[0].id}") == "1"
    assert find_clickable(view, f"nav:feed:{feeds[0].id}").bgcolor is not None


def test_add_feed_dialog_shows_suggestion_error_and_already_added(make_storage) -> None:
    _app, page, _storage, fetcher, backend = build_local(make_storage)
    dialog = open_add_feed(page)

    failing = catalog_feed("NASA JPL · Notícias de engenharia espacial")
    fetcher.responses[failing.url] = FetchError("A fonte respondeu com erro HTTP 500.")
    click(suggestion_action(dialog, failing.url))
    assert page.dialog is dialog
    assert has_text(dialog, "A fonte respondeu com erro HTTP 500.")
    assert backend.list_feeds() == []
    assert suggestion_action(dialog, failing.url).content == "Adicionar"

    duplicate = catalog_feed("arXiv · Ciências planetárias (astro-ph.EP)")
    fetcher.responses[duplicate.url] = rss_bytes(
        "NASA", [("nasa-1", "Notícia espacial", "Resumo")]
    )
    backend.add_feed(duplicate.url)
    click(suggestion_action(dialog, duplicate.url))
    assert page.dialog is dialog
    assert has_text(dialog, "Esta fonte já está cadastrada.")
    assert suggestion_action(dialog, duplicate.url).content == "Já adicionada"
    assert [feed.url for feed in backend.list_feeds()] == [duplicate.url]


def test_suggestions_dialog_lists_catalog_without_adding_before_click(make_storage) -> None:
    _app, page, _storage, fetcher, backend = build_local(make_storage)

    dialog = open_suggestions(page)
    assert has_text(dialog, "Fontes sugeridas")
    assert has_text(dialog, "Catálogo opt-in")
    assert has_text(dialog, "Nada é assinado sem sua confirmação.")
    texts = all_texts(dialog)
    text_set = set(texts)
    actions = suggestion_actions(dialog)
    for suggestion in SUGGESTED_FEEDS:
        assert suggestion.category.upper() in text_set
        assert suggestion.title in text_set
        assert suggestion.description in text_set
        assert suggestion.url in text_set
        button = actions[suggestion.url]
        assert button.content == "Adicionar"
        assert not button.disabled
        assert button.on_click is not None
    for category in sorted({item.category for item in SUGGESTED_FEEDS}):
        assert sum(text == category.upper() for text in texts) == 1
    assert fetcher.calls == []
    assert backend.list_feeds() == []
    assert page.dialog is dialog
    assert has_text(root(page), "Nenhuma fonte cadastrada. Adicione um feed.")


def test_suggestions_add_after_click_updates_dialog_sidebar_and_status(make_storage) -> None:
    _app, page, _storage, fetcher, backend = build_local(make_storage)
    target = catalog_feed("AERO Magazine")
    fetcher.responses[target.url] = rss_bytes(
        "AERO Magazine", [("aero-1", "Avião elétrico", "Resumo da aviação")]
    )

    dialog = open_suggestions(page)
    assert fetcher.calls == []
    click(suggestion_action(dialog, target.url))

    assert fetcher.calls == [target.url]
    feeds = backend.list_feeds()
    assert [(feed.title, feed.url) for feed in feeds] == [("AERO Magazine", target.url)]
    assert page.dialog is dialog
    assert has_text(dialog, "Fonte adicionada: AERO Magazine")
    actions = suggestion_actions(dialog)
    added_button = actions[target.url]
    assert added_button.content == "Já adicionada"
    assert added_button.disabled is True
    assert added_button.on_click is None
    for other in SUGGESTED_FEEDS:
        if other.url == target.url:
            continue
        other_button = actions[other.url]
        assert other_button.content == "Adicionar"
        assert not other_button.disabled
        assert other_button.on_click is not None

    view = root(page)
    assert has_text(view, "Fonte adicionada: AERO Magazine")
    assert has_text(view, "AERO Magazine")
    assert has_text(view, "Avião elétrico")
    assert find_count(view, "all") == "1"
    assert find_count(view, "unread") == "1"
    assert find_count(view, f"feed:{feeds[0].id}") == "1"


def test_suggestions_mark_existing_feed_as_already_added(make_storage) -> None:
    _app, page, _storage, fetcher, backend = build_local(make_storage)
    existing = catalog_feed("arXiv · Robótica (cs.RO)")
    add_rss(backend, fetcher, existing.url, "arXiv Robótica", [("ro-1", "Robô", "Resumo")])
    fetcher.calls.clear()

    dialog = open_suggestions(page)
    assert fetcher.calls == []
    existing_button = suggestion_action(dialog, existing.url)
    assert existing_button.content == "Já adicionada"
    assert existing_button.disabled is True
    assert existing_button.on_click is None
    assert len(backend.list_feeds()) == 1

    other = catalog_feed("arXiv · Segurança da computação (cs.CR)")
    fetcher.responses[other.url] = rss_bytes(
        "CISA", [("cisa-1", "Alerta de segurança", "Resumo do alerta")]
    )
    click(suggestion_action(dialog, other.url))
    assert fetcher.calls == [other.url]
    assert len(backend.list_feeds()) == 2
    assert suggestion_action(dialog, other.url).content == "Já adicionada"
    assert suggestion_action(dialog, existing.url).content == "Já adicionada"


def test_suggestions_show_network_error_and_duplicate_in_dialog(make_storage) -> None:
    _app, page, _storage, fetcher, backend = build_local(make_storage)
    dialog = open_suggestions(page)

    failing = catalog_feed("NASA JPL · Notícias de engenharia espacial")
    fetcher.responses[failing.url] = FetchError("A fonte respondeu com erro HTTP 500.")
    click(suggestion_action(dialog, failing.url))
    assert page.dialog is dialog
    assert has_text(dialog, "A fonte respondeu com erro HTTP 500.")
    assert backend.list_feeds() == []
    still_available = suggestion_action(dialog, failing.url)
    assert still_available.content == "Adicionar"
    assert not still_available.disabled

    duplicate = catalog_feed("arXiv · Ciências planetárias (astro-ph.EP)")
    fetcher.responses[duplicate.url] = rss_bytes(
        "NASA", [("nasa-1", "Notícia espacial", "Resumo")]
    )
    backend.add_feed(duplicate.url)
    click(suggestion_action(dialog, duplicate.url))
    assert page.dialog is dialog
    assert has_text(dialog, "Esta fonte já está cadastrada.")
    assert suggestion_action(dialog, duplicate.url).content == "Já adicionada"
    assert [feed.url for feed in backend.list_feeds()] == [duplicate.url]


def test_suggestions_close_without_adding_and_work_in_compact(make_storage) -> None:
    _app, page, _storage, fetcher, backend = build_local(make_storage)
    dialog = open_suggestions(page)
    click(find_button(dialog, "Fechar"))
    assert page.dialog is None
    assert fetcher.calls == []
    assert backend.list_feeds() == []

    compact_page = FakePage(width=480)
    compact_storage = make_storage("compact.sqlite")
    compact_fetcher = FakeFetcher()
    compact_backend = LocalBackend(compact_storage, compact_fetcher)
    RssApp(compact_page, compact_storage, compact_backend).mount()
    compact_dialog = open_suggestions(compact_page)
    assert has_text(compact_dialog, "Fontes sugeridas")
    target = catalog_feed("NASA · Image of the Day")
    compact_fetcher.responses[target.url] = rss_bytes(
        "NASA APOD", [("apod-1", "Galáxia distante", "Resumo")]
    )
    click(suggestion_action(compact_dialog, target.url))
    assert compact_fetcher.calls == [target.url]
    assert suggestion_action(compact_dialog, target.url).content == "Já adicionada"
    view = root(compact_page)
    assert has_text(view, "Fonte adicionada: NASA APOD")
    assert has_text(view, "NASA APOD")
    assert has_button(view, "Voltar às fontes") is False


def test_suggestions_use_server_quickadd_and_show_error(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fake = FakeServerClient(
        feeds=[feed("feed/1", "Ciência Hoje")],
        articles=[article("i1", "feed/1", "Foguete")],
    )
    factory = ClientFactory(fake)
    RssApp(page, storage, LocalBackend(storage, FakeFetcher()), client_factory=factory).mount()
    dialog = open_settings(page)
    find_field(dialog, "URL do servidor").value = "https://rss.example.com"
    find_field(dialog, "Usuário").value = "luiz"
    find_field(dialog, "Senha de API").value = "senha-exemplo"
    click(find_button(dialog, "Conectar"))
    assert has_text(root(page), "Servidor FreshRSS")

    target = catalog_feed("AERO Magazine")
    dialog = open_suggestions(page)
    fake.quickadd_error = ServerError("O servidor recusou a assinatura da fonte.")
    click(suggestion_action(dialog, target.url))
    assert fake.quickadd_calls == [target.url]
    assert page.dialog is dialog
    assert has_text(dialog, "O servidor recusou a assinatura da fonte.")
    assert suggestion_action(dialog, target.url).content == "Adicionar"

    fake.quickadd_error = None
    fake.added_feed = feed("feed/novo", "AERO Magazine", target.url)
    fake.added_articles = [article("aero-1", "feed/novo", "Avião elétrico")]
    click(suggestion_action(dialog, target.url))
    assert fake.quickadd_calls == [target.url, target.url]
    assert page.dialog is dialog
    assert has_text(dialog, "Fonte adicionada: AERO Magazine")
    assert suggestion_action(dialog, target.url).content == "Já adicionada"
    view = root(page)
    assert has_text(view, "Servidor FreshRSS")
    assert has_text(view, "AERO Magazine")
    assert has_text(view, "Avião elétrico")
    assert find_count(view, "all") == "2"
