from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from urllib.parse import parse_qs

import httpx
import pytest

from rss_reader.errors import AuthError, FetchError, RssError, ServerError, ValidationError
from rss_reader.freshrss_client import (
    FreshRssClient,
    timestamp_to_iso,
    validate_server_url,
)

API = "https://rss.example.com/api/greader.php"
LOGIN_PATH = "/api/greader.php/accounts/ClientLogin"
LIST_PATH = "/api/greader.php/reader/api/0/subscription/list"
TOKEN_PATH = "/api/greader.php/reader/api/0/token"
STREAM_PATH = "/api/greader.php/reader/api/0/stream/contents/reading-list"
EDIT_TAG_PATH = "/api/greader.php/reader/api/0/edit-tag"
QUICKADD_PATH = "/api/greader.php/reader/api/0/subscription/quickadd"
SUB_EDIT_PATH = "/api/greader.php/reader/api/0/subscription/edit"
MARK_ALL_PATH = "/api/greader.php/reader/api/0/mark-all-as-read"

LOGIN_OK = "SID=luiz/abc\nLSID=null\nAuth=luiz/token123\n"


class FakeServer:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.routes: dict[tuple[str, str], Callable[[httpx.Request], httpx.Response]] = {}

    def route(self, method: str, path: str, handler: Callable[[httpx.Request], httpx.Response]) -> None:
        self.routes[(method, path)] = handler

    def default_api(self) -> None:
        self.route("POST", LOGIN_PATH, lambda request: httpx.Response(200, text=LOGIN_OK))
        self.route("GET", TOKEN_PATH, lambda request: httpx.Response(200, text="tok123\n"))

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        handler = self.routes.get((request.method, request.url.path))
        if handler is None:
            return httpx.Response(500, text=f"rota não mockada: {request.method} {request.url.path}")
        return handler(request)

    def calls(self, method: str, path: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.method == method and r.url.path == path]


def make_client(server: FakeServer, url: str = "https://rss.example.com", username: str = "luiz", password: str = "senha-api") -> FreshRssClient:
    http_client = httpx.Client(transport=httpx.MockTransport(server.handle), follow_redirects=False)
    return FreshRssClient(url, username, password, client=http_client)


def form(request: httpx.Request) -> dict[str, list[str]]:
    return parse_qs(request.content.decode("utf-8"))


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://rss.example.com", API),
        ("https://rss.example.com/", API),
        ("https://rss.example.com/freshrss/", "https://rss.example.com/freshrss/api/greader.php"),
        ("https://rss.example.com/api/greader.php", API),
        ("https://rss.example.com/api/greader.php/", API),
        ("http://localhost:8080", "http://localhost:8080/api/greader.php"),
        ("http://127.0.0.1:8080/", "http://127.0.0.1:8080/api/greader.php"),
        ("http://[::1]:8080", "http://[::1]:8080/api/greader.php"),
    ],
)
def test_validate_server_url_builds_greader_endpoint(raw: str, expected: str) -> None:
    assert validate_server_url(raw) == expected


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("", "Informe a URL do servidor."),
        ("   ", "Informe a URL do servidor."),
        ("ftp://rss.example.com", "Use uma URL http:// ou https://."),
        ("https://user:pass@rss.example.com", "A URL não pode conter usuário ou senha."),
        ("https:///sem-host", "A URL precisa conter um endereço válido."),
        ("https://rss.example.com:abc", "A porta da URL é inválida."),
        ("https://rss.example.com/a\nb", "A URL contém caracteres inválidos."),
        ("http://rss.example.com", "Use HTTPS para conectar ao servidor"),
        ("http://203.0.113.10", "Use HTTPS para conectar ao servidor"),
    ],
)
def test_validate_server_url_rejects_unsafe_input(raw: str, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        validate_server_url(raw)


def test_client_validates_credentials_before_network() -> None:
    with pytest.raises(ValidationError, match="Informe o usuário do FreshRSS."):
        FreshRssClient("https://rss.example.com", "   ", "senha", client=httpx.Client())
    with pytest.raises(ValidationError, match="Informe a senha de API do FreshRSS."):
        FreshRssClient("https://rss.example.com", "luiz", "", client=httpx.Client())


def test_login_posts_credentials_in_form_body_and_extracts_auth_token() -> None:
    server = FakeServer()
    server.route("POST", LOGIN_PATH, lambda request: httpx.Response(200, text=LOGIN_OK))
    client = make_client(server)

    client.login()

    assert client._auth_token == "luiz/token123"
    [request] = server.calls("POST", LOGIN_PATH)
    assert request.url.path == LOGIN_PATH
    assert form(request) == {"Email": ["luiz"], "Passwd": ["senha-api"]}
    assert "senha-api" not in str(request.url)


def test_login_without_auth_line_raises_auth_error() -> None:
    server = FakeServer()
    server.route("POST", LOGIN_PATH, lambda request: httpx.Response(200, text="SID=apenas\nLSID=null\n"))
    with pytest.raises(AuthError, match="Não foi possível autenticar no servidor FreshRSS."):
        make_client(server).login()


def test_api_requests_login_lazily_once_and_send_authorization_header() -> None:
    server = FakeServer()
    server.default_api()
    payload = {
        "subscriptions": [
            {
                "id": "feed/1",
                "title": "Ciência Hoje",
                "url": "https://ciencia.example.com/rss",
                "htmlUrl": "https://ciencia.example.com/",
            },
            {
                "id": "feed/2",
                "url": "https://sem-titulo.example.com/rss",
                "htmlUrl": "javascript:alert(1)",
            },
            {"id": "feed/3", "url": "https://terceiro.example.com/rss", "title": "   "},
        ]
    }
    server.route("GET", LIST_PATH, lambda request: httpx.Response(200, json=payload))
    client = make_client(server)

    feeds = client.list_subscriptions()
    again = client.list_subscriptions()

    assert len(server.calls("POST", LOGIN_PATH)) == 1
    assert len(server.calls("GET", LIST_PATH)) == 2
    list_request = server.calls("GET", LIST_PATH)[0]
    assert list_request.headers["authorization"] == "GoogleLogin auth=luiz/token123"
    assert dict(list_request.url.params) == {"output": "json"}
    assert again == feeds
    assert [feed.id for feed in feeds] == ["feed/1", "feed/2", "feed/3"]
    assert feeds[0].url == "https://ciencia.example.com/rss"
    assert feeds[0].title == "Ciência Hoje"
    assert feeds[0].site_url == "https://ciencia.example.com/"
    assert feeds[0].created_at == ""
    assert feeds[1].title == "https://sem-titulo.example.com/rss"
    assert feeds[1].site_url == ""
    assert feeds[2].title == "https://terceiro.example.com/rss"


@pytest.mark.parametrize(
    "body",
    [
        "isto não é json",
        "[]",
        "{}",
        '{"subscriptions": "nao-e-lista"}',
        '{"subscriptions": ["texto"]}',
        '{"subscriptions": [{"url": "https://sem-id.example.com/rss"}]}',
        '{"subscriptions": [{"id": "feed/1"}]}',
    ],
)
def test_list_subscriptions_rejects_invalid_payloads(body: str) -> None:
    server = FakeServer()
    server.default_api()
    server.route(
        "GET",
        LIST_PATH,
        lambda request: httpx.Response(200, text=body, headers={"content-type": "application/json"}),
    )
    with pytest.raises(ServerError, match="Resposta inválida do servidor FreshRSS"):
        make_client(server).list_subscriptions()


@pytest.mark.parametrize(
    ("status", "headers", "error_type", "message"),
    [
        (401, {}, AuthError, "O servidor recusou as credenciais"),
        (403, {}, AuthError, "O servidor recusou as credenciais"),
        (302, {"location": "https://rss.example.com/login"}, ServerError, "redirecionamento inesperado"),
        (404, {}, ServerError, "erro HTTP 404"),
        (500, {}, ServerError, "erro HTTP 500"),
    ],
)
def test_http_statuses_are_mapped_to_domain_errors(
    status: int, headers: dict[str, str], error_type: type[RssError], message: str
) -> None:
    server = FakeServer()
    server.route("POST", LOGIN_PATH, lambda request: httpx.Response(status, headers=headers, text="erro"))
    with pytest.raises(error_type, match=message):
        make_client(server).login()


def test_timeout_and_connection_errors_are_mapped_to_fetch_error() -> None:
    timeout_server = FakeServer()

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("demorou")

    timeout_server.route("POST", LOGIN_PATH, timeout)
    with pytest.raises(FetchError, match="demorou demais para responder"):
        make_client(timeout_server).login()

    conn_server = FakeServer()

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("recusado")

    conn_server.route("POST", LOGIN_PATH, refused)
    with pytest.raises(FetchError, match="Não foi possível conectar ao servidor FreshRSS"):
        make_client(conn_server).login()


def test_write_token_is_fetched_once_and_used_in_edit_tag_and_starred() -> None:
    server = FakeServer()
    server.default_api()
    server.route("POST", EDIT_TAG_PATH, lambda request: httpx.Response(200, text="OK"))
    client = make_client(server)

    client.edit_tag("item-1", True)
    client.edit_tag("item-1", False)
    client.edit_starred("item-1", True)
    client.edit_starred("item-2", False)

    assert len(server.calls("GET", TOKEN_PATH)) == 1
    token_request = server.calls("GET", TOKEN_PATH)[0]
    assert token_request.headers["authorization"] == "GoogleLogin auth=luiz/token123"
    mark_read, mark_unread, add_star, remove_star = server.calls("POST", EDIT_TAG_PATH)
    assert form(mark_read) == {
        "i": ["item-1"],
        "T": ["tok123"],
        "a": ["user/-/state/com.google/read"],
    }
    assert form(mark_unread) == {
        "i": ["item-1"],
        "T": ["tok123"],
        "r": ["user/-/state/com.google/read"],
    }
    assert form(add_star) == {
        "i": ["item-1"],
        "T": ["tok123"],
        "a": ["user/-/state/com.google/starred"],
    }
    assert form(remove_star) == {
        "i": ["item-2"],
        "T": ["tok123"],
        "r": ["user/-/state/com.google/starred"],
    }
    assert mark_read.headers["authorization"] == "GoogleLogin auth=luiz/token123"
    assert add_star.headers["authorization"] == "GoogleLogin auth=luiz/token123"


def test_empty_write_token_raises_server_error() -> None:
    server = FakeServer()
    server.default_api()
    server.route("GET", TOKEN_PATH, lambda request: httpx.Response(200, text="   \n"))
    with pytest.raises(ServerError, match="não forneceu o token de escrita"):
        make_client(server).edit_tag("item-1", True)


def test_quickadd_returns_stream_id_and_sends_normalized_url() -> None:
    server = FakeServer()
    server.default_api()
    server.route(
        "POST",
        QUICKADD_PATH,
        lambda request: httpx.Response(200, json={"numResults": 1, "streamId": "feed/42", "streamName": "Exemplo"}),
    )
    client = make_client(server)

    stream_id = client.quickadd("https://exemplo.example.com/feed.xml")

    assert stream_id == "feed/42"
    [request] = server.calls("POST", QUICKADD_PATH)
    assert dict(request.url.params) == {"quickadd": "https://exemplo.example.com/feed.xml"}
    assert request.headers["authorization"] == "GoogleLogin auth=luiz/token123"


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"numResults": 0, "error": "Feed URL inválida"}, "O servidor recusou a assinatura da fonte: Feed URL inválida"),
        ({"numResults": 0}, "O servidor recusou a assinatura da fonte.$"),
        ({"numResults": 2, "streamId": "feed/1"}, "O servidor recusou a assinatura da fonte.$"),
        ({"numResults": 1, "streamId": 123}, "O servidor recusou a assinatura da fonte.$"),
    ],
)
def test_quickadd_refusals_raise_server_error(payload: dict, message: str) -> None:
    server = FakeServer()
    server.default_api()
    server.route("POST", QUICKADD_PATH, lambda request: httpx.Response(200, json=payload))
    with pytest.raises(ServerError, match=message):
        make_client(server).quickadd("https://exemplo.example.com/feed.xml")


def test_quickadd_invalid_json_raises_server_error() -> None:
    server = FakeServer()
    server.default_api()
    server.route("POST", QUICKADD_PATH, lambda request: httpx.Response(200, text="<html>erro</html>"))
    with pytest.raises(ServerError, match="assinatura"):
        make_client(server).quickadd("https://exemplo.example.com/feed.xml")


def test_unsubscribe_and_mark_all_read_post_expected_forms() -> None:
    server = FakeServer()
    server.default_api()
    server.route("POST", SUB_EDIT_PATH, lambda request: httpx.Response(200, text="OK"))
    server.route("POST", MARK_ALL_PATH, lambda request: httpx.Response(200, text="OK"))
    client = make_client(server)

    client.unsubscribe("feed/42")
    client.mark_all_read("feed/42", 1766577600000000000)
    client.mark_all_read("user/-/state/com.google/reading-list", 42)

    unsubscribe_request = server.calls("POST", SUB_EDIT_PATH)[0]
    assert form(unsubscribe_request) == {"ac": ["unsubscribe"], "s": ["feed/42"], "T": ["tok123"]}
    feed_read, all_read = server.calls("POST", MARK_ALL_PATH)
    assert form(feed_read) == {"s": ["feed/42"], "ts": ["1766577600000000000"], "T": ["tok123"]}
    assert form(all_read) == {
        "s": ["user/-/state/com.google/reading-list"],
        "ts": ["42"],
        "T": ["tok123"],
    }


def test_fetch_articles_parses_items_links_summaries_dates_labels_and_images() -> None:
    server = FakeServer()
    server.default_api()
    items = [
        {
            "id": "tag:google.com,2005:reader/item/1",
            "title": "Foguete &amp; <b>ciência</b>",
            "published": 1766577600,
            "summary": {"content": "<p>Resumo <b>com HTML</b></p>"},
            "canonical": [{"href": "https://example.com/foguete"}],
            "origin": {"streamId": "feed/1", "title": "Ciência Hoje"},
            "categories": [
                "user/-/state/com.google/read",
                "user/-/label/Espaço",
                "Tecnologia",
                "user/-/label/Espaço",
                "user/-/state/com.google/starred",
                "",
                123,
            ],
            "enclosure": [
                {"href": "http://inseguro.example.com/a.jpg", "type": "image/jpeg"},
                {"href": "https://cdn.example.com/foguete.jpg", "type": "image/jpeg"},
                {"href": "https://cdn.example.com/audio.mp3", "type": "audio/mpeg"},
            ],
        },
        {
            "id": "tag:google.com,2005:reader/item/2",
            "title": "Sem canonical",
            "canonical": ["texto"],
            "alternate": [{"href": "https://example.com/alt"}],
            "content": {"content": "Resumo direto"},
            "timestampUsec": "1766491200000000",
            "origin": {"streamId": "feed/1"},
            "categories": [],
            "enclosure": ["texto", {"href": "https://cdn.example.com/a.mp3", "type": "audio/mpeg"}],
        },
        {
            "id": "item-3",
            "title": "",
            "published": 1766404800,
            "origin": {"streamId": "feed/2", "title": "Outra"},
        },
        {"id": "item-sem-origin", "title": "Ignorar"},
        {"id": "item-sem-stream", "title": "Ignorar", "origin": {"title": "Sem stream"}},
        {"title": "Sem id", "origin": {"streamId": "feed/1"}},
        "texto solto",
    ]
    server.route(
        "GET",
        STREAM_PATH,
        lambda request: httpx.Response(200, json={"items": items}),
    )
    client = make_client(server)

    articles = client.fetch_articles()

    [request] = server.calls("GET", STREAM_PATH)
    assert dict(request.url.params) == {"n": "100", "output": "json"}
    assert request.headers["authorization"] == "GoogleLogin auth=luiz/token123"
    assert len(articles) == 3

    first, second, third = articles
    assert first.id == "tag:google.com,2005:reader/item/1"
    assert first.guid == first.id
    assert first.feed_id == "feed/1"
    assert first.feed_title == "Ciência Hoje"
    assert first.title == "Foguete & ciência"
    assert first.link == "https://example.com/foguete"
    assert first.summary == "Resumo com HTML"
    assert first.published_at == datetime.fromtimestamp(1766577600, timezone.utc).isoformat()
    assert first.categories == ("Espaço", "Tecnologia")
    assert first.image_url == "https://cdn.example.com/foguete.jpg"
    assert first.read is True
    assert first.starred is True

    assert second.id == "tag:google.com,2005:reader/item/2"
    assert second.link == "https://example.com/alt"
    assert second.summary == "Resumo direto"
    assert second.published_at == datetime.fromtimestamp(1766491200, timezone.utc).isoformat()
    assert second.categories == ()
    assert second.image_url is None
    assert second.read is False
    assert second.starred is False

    assert third.title == "(Sem título)"
    assert third.link == ""
    assert third.summary == ""
    assert third.published_at == datetime.fromtimestamp(1766404800, timezone.utc).isoformat()
    assert third.read is False
    assert third.starred is False


def test_fetch_articles_rejects_invalid_stream_payloads() -> None:
    for body in ("não é json", "[]", '{"items": "nao-e-lista"}'):
        server = FakeServer()
        server.default_api()
        server.route(
            "GET",
            STREAM_PATH,
            lambda request, body=body: httpx.Response(200, text=body, headers={"content-type": "application/json"}),
        )
        with pytest.raises(ServerError, match="Resposta inválida do servidor FreshRSS"):
            make_client(server).fetch_articles()


def test_fetch_articles_accepts_missing_items_as_empty_list() -> None:
    server = FakeServer()
    server.default_api()
    server.route("GET", STREAM_PATH, lambda request: httpx.Response(200, json={}))
    assert make_client(server).fetch_articles() == []


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        ({"published": 1766577600}, "2025-12-24T12:00:00+00:00"),
        ({"published": "1766577600"}, "2025-12-24T12:00:00+00:00"),
        ({"timestampUsec": "1766577600000000"}, "2025-12-24T12:00:00+00:00"),
        ({"published": "inválido"}, ""),
        ({"timestampUsec": "inválido"}, ""),
        ({"published": True}, ""),
        ({}, ""),
    ],
)
def test_timestamp_to_iso_covers_supported_and_invalid_values(item: dict, expected: str) -> None:
    assert timestamp_to_iso(item) == expected


def test_parse_more_article_edge_cases() -> None:
    server = FakeServer()
    server.default_api()
    items = [
        {
            "id": "item-canonical-invalido",
            "title": "Usa alternativo válido",
            "canonical": [{"href": "javascript:alert(1)"}],
            "alternate": [{"href": "https://example.com/alternativo"}],
            "origin": {"streamId": "feed/1", "title": 123},
        },
        {
            "id": "item-sem-links",
            "title": "Sem links",
            "canonical": "nao-e-lista",
            "origin": {"streamId": "feed/1", "title": "Fonte"},
        },
        {
            "id": "item-com-canonical-invalido-sem-alternate",
            "title": "Nenhum link seguro",
            "canonical": [{"href": "https://user:pass@example.com/x"}],
            "origin": {"streamId": "feed/1", "title": "Fonte"},
        },
    ]
    server.route("GET", STREAM_PATH, lambda request: httpx.Response(200, json={"items": items}))
    articles = make_client(server).fetch_articles()

    assert articles[0].link == "https://example.com/alternativo"
    assert articles[0].feed_title == ""
    assert articles[1].link == ""
    assert articles[2].link == ""


def test_invalid_base_url_is_rejected_by_client_constructor() -> None:
    with pytest.raises(ValidationError, match="Use HTTPS"):
        FreshRssClient("http://remoto.example.com", "luiz", "senha")


def test_close_only_closes_owned_http_client() -> None:
    owned = FreshRssClient("https://rss.example.com", "luiz", "senha")
    owned.close()
    assert owned._client.is_closed is True

    external = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200)))
    injected = FreshRssClient("https://rss.example.com", "luiz", "senha", client=external)
    injected.close()
    assert external.is_closed is False
    external.close()
