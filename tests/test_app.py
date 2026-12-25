from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import flet as ft
import pytest

from rss_reader.app import RssApp
from rss_reader.errors import AuthError, FetchError, ServerError
from rss_reader.local_backend import LocalBackend
from rss_reader.models import Article, Feed
from rss_reader.storage import Storage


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


def walk(value: Any):
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from walk(item)
        return
    fields = getattr(type(value), "__dataclass_fields__", None)
    if fields is None:
        return
    yield value
    for name in fields:
        if name.startswith("_") or name == "ref":
            continue
        yield from walk(getattr(value, name, None))


def all_texts(value: Any) -> list[str]:
    return [c.value for c in walk(value) if isinstance(c, ft.Text) and isinstance(c.value, str)]


def has_text(value: Any, expected: str) -> bool:
    return any(expected in text for text in all_texts(value))


def root(page: FakePage) -> Any:
    assert len(page.controls) == 1
    return page.controls[0]


def find_field(container: Any, label: str) -> ft.TextField:
    found = [c for c in walk(container) if isinstance(c, ft.TextField) and c.label == label]
    assert len(found) == 1, f"campo {label!r}: encontrados {len(found)}"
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


def find_tile(container: Any, title: str) -> ft.ListTile:
    found = [
        c
        for c in walk(container)
        if isinstance(c, ft.ListTile) and isinstance(c.title, ft.Text) and c.title.value == title
    ]
    assert len(found) == 1, f"tile {title!r}: encontrados {len(found)}"
    return found[0]


def find_icon_button(container: Any, tooltip: str) -> ft.IconButton:
    found = [c for c in walk(container) if isinstance(c, ft.IconButton) and c.tooltip == tooltip]
    assert len(found) == 1, f"ícone {tooltip!r}: encontrados {len(found)}"
    return found[0]


def find_checkbox(container: Any, label: str) -> ft.Checkbox:
    found = [c for c in walk(container) if isinstance(c, ft.Checkbox) and c.label == label]
    assert len(found) == 1
    return found[0]


def click(control: Any) -> None:
    assert control.on_click is not None
    control.on_click()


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


def test_mount_renders_desktop_three_panels_in_local_mode(make_storage) -> None:
    _app, page, _storage, _fetcher, _backend = build_local(make_storage)

    assert page.title == "Leitor RSS"
    assert page.theme_mode == ft.ThemeMode.LIGHT
    assert page.on_resize is not None
    view = root(page)
    assert has_text(view, "Leitor RSS")
    assert has_text(view, "Modo local (sem servidor)")
    assert has_text(view, "Pronto.")
    assert has_text(view, "Fontes")
    assert has_text(view, "Artigos")
    assert has_text(view, "Leitura")
    assert has_text(view, "Todas as fontes")
    assert has_text(view, "Não lidos: 0")
    assert has_text(view, "Nenhuma fonte cadastrada. Adicione um feed acima.")
    assert has_text(view, "Nenhum artigo encontrado.")
    assert has_text(view, "Selecione um artigo para ler.")
    find_button(view, "Atualizar")
    find_button(view, "Marcar tudo como lido")
    find_button(view, "Servidor")
    find_button(view, "Adicionar")
    find_icon_button(view, "Alternar tema")
    assert find_checkbox(view, "Somente favoritos").value is False
    assert has_button(view, "Voltar às fontes") is False


def test_add_feed_shows_articles_and_handles_errors(make_storage) -> None:
    _app, page, _storage, fetcher, _backend = build_local(make_storage)
    view = root(page)
    field = find_field(view, "URL do feed")

    field.value = "ftp://invalido.example.com/rss"
    field.on_submit()
    view = root(page)
    assert has_text(view, "Use uma URL http:// ou https://.")
    assert find_field(view, "URL do feed").value == "ftp://invalido.example.com/rss"

    fetcher.responses["https://a.example.com/rss"] = rss_bytes("Fonte A", [("a1", "Notícias de Robótica", "Braços mecânicos")])
    field = find_field(root(page), "URL do feed")
    field.value = "https://a.example.com/rss"
    click(find_button(root(page), "Adicionar"))

    view = root(page)
    assert has_text(view, "Fonte adicionada: Fonte A")
    assert find_field(view, "URL do feed").value == ""
    assert has_text(view, "Fonte A")
    assert has_text(view, "Não lidos: 1")
    assert has_text(view, "Notícias de Robótica")
    tile = find_tile(view, "Notícias de Robótica")
    assert tile.subtitle.value.endswith("• Não lido")

    field = find_field(root(page), "URL do feed")
    field.value = "https://a.example.com/rss"
    click(find_button(root(page), "Adicionar"))
    assert has_text(root(page), "Esta fonte já está cadastrada.")

    fetcher.responses["https://erro.example.com/rss"] = FetchError("A fonte respondeu com erro HTTP 500.")
    field = find_field(root(page), "URL do feed")
    field.value = "https://erro.example.com/rss"
    click(find_button(root(page), "Adicionar"))
    assert has_text(root(page), "A fonte respondeu com erro HTTP 500.")


def test_select_feed_and_article_shows_detail_and_toggles_read(make_storage, rss_xml: bytes) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    fetcher.responses["https://ciencia.example.com/rss"] = rss_xml
    backend = LocalBackend(storage, fetcher)
    backend.add_feed("https://ciencia.example.com/rss")
    app = RssApp(page, storage, backend)
    app.mount()

    click(find_tile(root(page), "Ciência Hoje"))
    view = root(page)
    assert has_text(view, "Foguete reutilizável testado")
    assert has_text(view, "Robótica na indústria")
    assert find_tile(view, "Ciência Hoje").selected is True

    click(find_tile(view, "Foguete reutilizável testado"))
    view = root(page)
    assert has_text(view, "Foguete reutilizável testado")
    assert has_text(view, "Ciência Hoje • 24/12/2026 12:00 UTC")
    assert has_text(view, "Temas: Espaço, Engenharia")
    assert has_text(view, "Um foguete pousou com sucesso.")
    images = [c for c in walk(view) if isinstance(c, ft.Image)]
    assert [image.src for image in images] == ["https://cdn.example.com/foguete.jpg"]
    find_button(view, "Marcar como lido")
    find_button(view, "Abrir link")

    click(find_button(view, "Marcar como lido"))
    view = root(page)
    assert has_text(view, "Artigo marcado como lido.")
    assert has_text(view, "Lido")
    find_button(view, "Marcar como não lido")
    assert find_tile(view, "Foguete reutilizável testado").subtitle.value.endswith("• Lido")
    assert find_tile(view, "Ciência Hoje").subtitle.value == "Não lidos: 1"
    assert find_tile(view, "Todas as fontes").subtitle.value == "Não lidos: 1"
    assert backend.list_articles(unread_only=True)[0].guid == "artigo-2"

    click(find_button(view, "Marcar como não lido"))
    view = root(page)
    assert has_text(view, "Artigo marcado como não lido.")
    assert find_tile(view, "Foguete reutilizável testado").subtitle.value.endswith("• Não lido")
    assert find_tile(view, "Ciência Hoje").subtitle.value == "Não lidos: 2"

    click(find_tile(view, "Todas as fontes"))
    view = root(page)
    assert find_tile(view, "Todas as fontes").selected is True
    assert has_text(view, "Robótica na indústria")


def test_detail_without_extras_hides_link_and_shows_fallbacks(make_storage) -> None:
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
    backend.add_feed("https://simples.example.com/rss")
    RssApp(page, storage, backend).mount()

    click(find_tile(root(page), "Simples"))
    view = root(page)
    click(find_tile(view, "Sem extras"))
    view = root(page)
    assert has_text(view, "Sem temas")
    assert has_text(view, "Sem resumo.")
    assert has_button(view, "Abrir link") is False
    assert [c for c in walk(view) if isinstance(c, ft.Image)] == []


def test_search_and_unread_filter_filter_articles(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    add_rss(backend, fetcher, "https://a.example.com/rss", "Ciência Hoje", [("a1", "Notícias de Robótica", "Braços mecânicos")])
    add_rss(backend, fetcher, "https://b.example.com/rss", "Esportes", [("b1", "Futebol", "Campeonato")])
    RssApp(page, storage, backend).mount()

    view = root(page)
    search = find_field(view, "Buscar")
    search.value = "noticias robotica"
    search.on_change()
    view = root(page)
    assert has_text(view, "Notícias de Robótica")
    assert has_text(view, "Futebol") is False

    search = find_field(view, "Buscar")
    search.value = "campeonato"
    search.on_change()
    view = root(page)
    assert has_text(view, "Futebol")
    assert has_text(view, "Notícias de Robótica") is False

    search = find_field(view, "Buscar")
    search.value = "inexistente"
    search.on_change()
    assert has_text(root(page), "Nenhum artigo encontrado.")

    search = find_field(root(page), "Buscar")
    search.value = ""
    search.on_change()
    view = root(page)
    first = next(a for a in backend.list_articles() if a.guid == "a1")
    backend.set_read(first.id, True)

    checkbox = find_checkbox(view, "Somente não lidos")
    checkbox.value = True
    checkbox.on_change()
    view = root(page)
    assert has_text(view, "Futebol")
    assert has_text(view, "Notícias de Robótica") is False

    checkbox = find_checkbox(view, "Somente não lidos")
    checkbox.value = False
    checkbox.on_change()
    view = root(page)
    assert has_text(view, "Futebol")
    assert has_text(view, "Notícias de Robótica")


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
        "Fonte A", [("a1", "Item A", "Resumo A"), ("a2", "Item A2", "Resumo A2"), ("a3", "Item A3", "Resumo A3")]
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
    add_rss(backend, fetcher, "https://b.example.com/rss", "Fonte B", [("b1", "Item B", "Resumo B"), ("b2", "Item B2", "Resumo B2")])
    RssApp(page, storage, backend).mount()

    click(find_tile(root(page), "Fonte A"))
    click(find_button(root(page), "Marcar tudo como lido"))
    view = root(page)
    assert has_text(view, "1 artigo marcado como lido.")
    assert find_tile(view, "Fonte A").subtitle.value == "Não lidos: 0"
    assert find_tile(view, "Fonte B").subtitle.value == "Não lidos: 2"
    assert find_tile(view, "Todas as fontes").subtitle.value == "Não lidos: 2"

    click(find_button(view, "Marcar tudo como lido"))
    assert has_text(root(page), "Nenhum artigo para marcar como lido.")

    click(find_tile(root(page), "Todas as fontes"))
    click(find_button(root(page), "Marcar tudo como lido"))
    view = root(page)
    assert has_text(view, "2 artigos marcados como lidos.")
    assert find_tile(view, "Fonte B").subtitle.value == "Não lidos: 0"
    assert backend.unread_counts() == {}
    assert feed_a.id


def test_remove_feed_selected_and_unselected(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    add_rss(backend, fetcher, "https://a.example.com/rss", "Fonte A", [("a1", "Item A", "Resumo A")])
    add_rss(backend, fetcher, "https://b.example.com/rss", "Fonte B", [("b1", "Item B", "Resumo B")])
    RssApp(page, storage, backend).mount()

    click(find_tile(root(page), "Fonte A"))
    view = root(page)
    click(find_icon_button(view, "Remover Fonte B"))
    view = root(page)
    assert has_text(view, "Fonte removida.")
    assert has_text(view, "Fonte A")
    assert has_text(view, "Fonte B") is False
    assert has_text(view, "Item B") is False
    assert find_tile(view, "Fonte A").selected is True

    click(find_icon_button(view, "Remover Fonte A"))
    view = root(page)
    assert has_text(view, "Nenhuma fonte cadastrada. Adicione um feed acima.")
    assert find_tile(view, "Todas as fontes").selected is True
    assert has_text(view, "Nenhum artigo encontrado.")


def test_compact_navigation_flow_and_resize(make_storage, rss_xml: bytes) -> None:
    page = FakePage(width=500)
    storage = make_storage()
    fetcher = FakeFetcher()
    fetcher.responses["https://ciencia.example.com/rss"] = rss_xml
    backend = LocalBackend(storage, fetcher)
    backend.add_feed("https://ciencia.example.com/rss")
    RssApp(page, storage, backend).mount()

    view = root(page)
    assert has_text(view, "Fontes")
    assert has_text(view, "Artigos") is False
    assert has_text(view, "Voltar às fontes") is False

    click(find_tile(view, "Ciência Hoje"))
    view = root(page)
    assert has_text(view, "Artigos")
    assert has_text(view, "Fontes") is False
    assert has_button(view, "Voltar às fontes")
    assert has_text(view, "Foguete reutilizável testado")

    click(find_tile(view, "Foguete reutilizável testado"))
    view = root(page)
    assert has_text(view, "Leitura")
    assert has_text(view, "Foguete reutilizável testado")
    assert has_button(view, "Voltar aos artigos")

    click(find_button(view, "Voltar aos artigos"))
    view = root(page)
    assert has_text(view, "Artigos")
    assert has_button(view, "Voltar às fontes")

    click(find_button(view, "Voltar às fontes"))
    view = root(page)
    assert has_text(view, "Fontes")
    assert has_text(view, "Artigos") is False

    page.resize(500)
    assert has_text(root(page), "Fontes")

    page.resize(1200)
    view = root(page)
    assert has_text(view, "Fontes")
    assert has_text(view, "Artigos")
    assert has_text(view, "Leitura")
    assert has_button(view, "Voltar às fontes") is False

    page.resize(500)
    view = root(page)
    assert has_text(view, "Fontes")
    assert has_text(view, "Artigos") is False


def test_compact_article_view_toggle_unread_filter(make_storage) -> None:
    page = FakePage(width=500)
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    add_rss(backend, fetcher, "https://a.example.com/rss", "Fonte A", [("a1", "Primeiro artigo", "Resumo A"), ("a2", "Segundo artigo", "Resumo A2")])
    first = next(a for a in backend.list_articles() if a.guid == "a1")
    backend.set_read(first.id, True)
    RssApp(page, storage, backend).mount()

    click(find_tile(root(page), "Fonte A"))
    view = root(page)
    assert has_text(view, "Primeiro artigo")
    assert has_text(view, "Segundo artigo")
    checkbox = find_checkbox(view, "Somente não lidos")
    checkbox.value = True
    checkbox.on_change()
    view = root(page)
    assert has_text(view, "Primeiro artigo") is False
    assert has_text(view, "Segundo artigo")


def test_theme_toggle_switches_mode_icon_and_persists_between_sessions(make_storage) -> None:
    app, page, storage, _fetcher, backend = build_local(make_storage)
    view = root(page)
    button = find_icon_button(view, "Alternar tema")
    assert button.icon == ft.Icons.DARK_MODE
    assert storage.get_setting("theme_mode") is None

    click(button)
    assert page.theme_mode == ft.ThemeMode.DARK
    assert find_icon_button(root(page), "Alternar tema").icon == ft.Icons.LIGHT_MODE
    assert storage.get_setting("theme_mode") == "dark"

    click(find_icon_button(root(page), "Alternar tema"))
    assert page.theme_mode == ft.ThemeMode.LIGHT
    assert find_icon_button(root(page), "Alternar tema").icon == ft.Icons.DARK_MODE
    assert storage.get_setting("theme_mode") == "light"

    click(find_icon_button(root(page), "Alternar tema"))
    restored_page = FakePage()
    RssApp(restored_page, storage, backend).mount()
    assert restored_page.theme_mode == ft.ThemeMode.DARK
    assert find_icon_button(root(restored_page), "Alternar tema").icon == ft.Icons.LIGHT_MODE

    storage.set_setting("theme_mode", "valor-invalido")
    invalid_page = FakePage()
    RssApp(invalid_page, storage, backend).mount()
    assert invalid_page.theme_mode == ft.ThemeMode.LIGHT
    assert find_icon_button(root(invalid_page), "Alternar tema").icon == ft.Icons.DARK_MODE
    assert app


def test_toggle_favorite_from_tile_and_detail_updates_ui(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    backend = LocalBackend(storage, fetcher)
    add_rss(backend, fetcher, "https://a.example.com/rss", "Ciência Hoje", [("a1", "Foguete", "Resumo")])
    RssApp(page, storage, backend).mount()

    view = root(page)
    assert find_checkbox(view, "Somente favoritos").value is False
    tile = find_tile(view, "Foguete")
    assert tile.trailing.icon == ft.Icons.STAR_BORDER
    assert tile.trailing.tooltip == "Adicionar aos favoritos"

    click(find_icon_button(view, "Adicionar aos favoritos"))
    view = root(page)
    assert has_text(view, "Artigo adicionado aos favoritos.")
    tile = find_tile(view, "Foguete")
    assert tile.trailing.icon == ft.Icons.STAR
    assert tile.trailing.tooltip == "Remover dos favoritos"
    assert backend.list_articles(starred_only=True)[0].guid == "a1"

    click(find_tile(view, "Foguete"))
    view = root(page)
    assert has_text(view, "Favorito")
    find_button(view, "Remover dos favoritos")
    click(find_button(view, "Remover dos favoritos"))
    view = root(page)
    assert has_text(view, "Artigo removido dos favoritos.")
    assert has_text(view, "Favorito") is False
    find_button(view, "Adicionar aos favoritos")
    tile = find_tile(view, "Foguete")
    assert tile.trailing.icon == ft.Icons.STAR_BORDER
    assert tile.trailing.tooltip == "Adicionar aos favoritos"
    assert backend.list_articles(starred_only=True) == []


def test_starred_only_checkbox_combines_with_unread_filter(make_storage) -> None:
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

    checkbox = find_checkbox(root(page), "Somente favoritos")
    checkbox.value = True
    checkbox.on_change()
    view = root(page)
    assert has_text(view, "Favorito Um")
    assert has_text(view, "Outro Artigo") is False

    click(find_tile(view, "Favorito Um"))
    click(find_button(root(page), "Marcar como lido"))
    view = root(page)
    assert has_text(view, "Favorito Um")
    assert has_text(view, "Lido")

    unread = find_checkbox(view, "Somente não lidos")
    unread.value = True
    unread.on_change()
    view = root(page)
    assert has_text(view, "Nenhum artigo encontrado.")
    assert has_text(view, "Favorito Um") is False

    starred = find_checkbox(view, "Somente favoritos")
    starred.value = False
    starred.on_change()
    view = root(page)
    assert has_text(view, "Outro Artigo")
    assert has_text(view, "Favorito Um") is False

    unread = find_checkbox(view, "Somente não lidos")
    unread.value = False
    unread.on_change()
    view = root(page)
    assert has_text(view, "Favorito Um")
    assert has_text(view, "Outro Artigo")


def test_server_dialog_success_persists_only_url_and_username(make_storage, tmp_path: Path) -> None:
    page = FakePage()
    storage = make_storage()
    fake = FakeServerClient(
        feeds=[feed("feed/1", "Ciência Hoje"), feed("feed/2", "Esportes", "https://esportes.example.com/rss")],
        articles=[article("i1", "feed/1", "Foguete"), article("i2", "feed/2", "Futebol")],
    )
    factory = ClientFactory(fake)
    RssApp(page, storage, LocalBackend(storage, FakeFetcher()), client_factory=factory).mount()

    click(find_button(root(page), "Servidor"))
    dialog = page.dialog
    assert dialog is not None
    assert has_text(dialog, "Conectar ao servidor FreshRSS")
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
    assert storage.get_setting("server_url") == "https://rss.example.com/api/greader.php"
    assert storage.get_setting("server_username") == "luiz"
    assert storage.get_setting("server_password") is None
    db_bytes = (tmp_path / "rss.sqlite").read_bytes()
    assert b"senha-super-secreta" not in db_bytes

    click(find_button(view, "Servidor"))
    dialog = page.dialog
    assert dialog is not None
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

    click(find_button(root(page), "Servidor"))
    dialog = page.dialog
    find_field(dialog, "URL do servidor").value = "ftp://servidor.example.com"
    find_field(dialog, "Usuário").value = "luiz"
    find_field(dialog, "Senha de API").value = "senha"
    click(find_button(dialog, "Conectar"))
    assert page.dialog is not None
    assert has_text(page.dialog, "Use uma URL http:// ou https://.")
    assert has_text(root(page), "Modo local (sem servidor)")
    assert storage.get_setting("server_url") is None

    click(find_button(page.dialog, "Cancelar"))
    fake = FakeServerClient()
    fake.login_error = AuthError("O servidor recusou as credenciais. Verifique usuário e senha de API.")
    factory = ClientFactory(fake)
    app2_page = FakePage()
    storage2 = make_storage("rss2.sqlite")
    RssApp(app2_page, storage2, LocalBackend(storage2, FakeFetcher()), client_factory=factory).mount()
    click(find_button(root(app2_page), "Servidor"))
    dialog = app2_page.dialog
    find_field(dialog, "URL do servidor").value = "https://rss.example.com"
    find_field(dialog, "Usuário").value = "luiz"
    find_field(dialog, "Senha de API").value = "errada"
    click(find_button(dialog, "Conectar"))

    assert app2_page.dialog is not None
    assert has_text(app2_page.dialog, "O servidor recusou as credenciais. Verifique usuário e senha de API.")
    assert fake.closed == 1
    assert has_text(root(app2_page), "Modo local (sem servidor)")
    assert storage2.get_setting("server_url") is None


def test_server_reconnect_use_local_and_operation_errors(make_storage) -> None:
    page = FakePage()
    storage = make_storage()
    fetcher = FakeFetcher()
    local_backend = LocalBackend(storage, fetcher)
    add_rss(local_backend, fetcher, "https://local.example.com/rss", "Fonte Local", [("l1", "Item Local", "Resumo")])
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

    click(find_button(root(page), "Servidor"))
    dialog = page.dialog
    find_field(dialog, "URL do servidor").value = "https://rss.example.com"
    find_field(dialog, "Usuário").value = "luiz"
    find_field(dialog, "Senha de API").value = "senha"
    click(find_button(dialog, "Conectar"))
    assert has_text(root(page), "Foguete")

    fake1.quickadd_error = ServerError("O servidor recusou a assinatura da fonte.")
    field = find_field(root(page), "URL do feed")
    field.value = "https://nova.example.com/rss"
    click(find_button(root(page), "Adicionar"))
    assert has_text(root(page), "O servidor recusou a assinatura da fonte.")

    click(find_tile(root(page), "Foguete"))
    view = root(page)
    fake1.edit_starred_error = ServerError("Falha ao favoritar")
    click(find_button(view, "Adicionar aos favoritos"))
    view = root(page)
    assert has_text(view, "Falha ao favoritar")
    assert has_text(view, "Favorito") is False
    fake1.edit_starred_error = None
    click(find_button(view, "Adicionar aos favoritos"))
    view = root(page)
    assert has_text(view, "Artigo adicionado aos favoritos.")
    assert has_text(view, "Favorito")
    assert find_button(view, "Remover dos favoritos")
    assert fake1.edit_starred_calls == [("i1", True), ("i1", True)]

    fake1.edit_error = ServerError("Falha ao editar tag")
    click(find_button(view, "Marcar como lido"))
    view = root(page)
    assert has_text(view, "Falha ao editar tag")
    assert has_text(view, "Não lido")

    fake1.mark_error = ServerError("Falha ao marcar tudo")
    click(find_button(view, "Marcar tudo como lido"))
    view = root(page)
    assert has_text(view, "Falha ao marcar tudo")
    assert find_tile(view, "Ciência Hoje").subtitle.value == "Não lidos: 1"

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
    fake1.edit_error = None
    fake1.mark_error = None
    fake1.unsubscribe_error = None
    fake1.added_feed = feed("feed/3", "Nova Fonte", "https://nova.example.com/rss")
    fake1.added_articles = [article("i3", "feed/3", "Artigo Novo")]
    app_field = find_field(view, "URL do feed")
    app_field.value = "https://nova.example.com/rss"
    click(find_button(root(page), "Adicionar"))
    view = root(page)
    assert has_text(view, "Fonte adicionada: Nova Fonte")
    assert has_text(view, "Artigo Novo")

    click(find_button(view, "Servidor"))
    dialog = page.dialog
    assert find_field(dialog, "URL do servidor").value == "https://rss.example.com/api/greader.php"
    find_field(dialog, "URL do servidor").value = "https://novo.example.com"
    find_field(dialog, "Usuário").value = "luiz"
    find_field(dialog, "Senha de API").value = "senha2"
    click(find_button(dialog, "Conectar"))
    assert fake1.closed == 1
    view = root(page)
    assert has_text(view, "Outro Artigo")
    assert storage.get_setting("server_url") == "https://novo.example.com/api/greader.php"

    click(find_button(view, "Servidor"))
    dialog = page.dialog
    click(find_button(dialog, "Usar modo local"))
    assert fake2.closed == 1
    view = root(page)
    assert has_text(view, "Modo local (sem servidor)")
    assert has_text(view, "Modo local ativado.")
    assert has_text(view, "Fonte Local")
    assert has_text(view, "Outro Artigo") is False

    click(find_button(view, "Servidor"))
    click(find_button(page.dialog, "Usar modo local"))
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

    click(find_tile(root(page), "Ciência Hoje"))
    click(find_tile(root(page), "Foguete reutilizável testado"))
    click(find_button(root(page), "Abrir link"))
    assert opened == ["https://ciencia.example.com/foguete"]

    page2 = FakePage()
    storage2 = make_storage("rss2.sqlite")
    fetcher2 = FakeFetcher()
    fetcher2.responses["https://ciencia.example.com/rss"] = rss_xml
    backend2 = LocalBackend(storage2, fetcher2)
    backend2.add_feed("https://ciencia.example.com/rss")
    RssApp(page2, storage2, backend2).mount()
    click(find_tile(root(page2), "Ciência Hoje"))
    click(find_tile(root(page2), "Foguete reutilizável testado"))
    click(find_button(root(page2), "Abrir link"))
    assert len(page2.tasks) == 1
    handler, args, kwargs = page2.tasks[0]
    assert handler.__name__ == "launch_url"
    assert args == ("https://ciencia.example.com/foguete",)
    assert kwargs == {}
