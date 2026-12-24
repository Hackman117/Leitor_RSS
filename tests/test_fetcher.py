from __future__ import annotations

import socket
from collections.abc import Callable

import httpx
import pytest

from rss_reader.errors import FetchError, ValidationError
from rss_reader.fetcher import HttpFetcher

AddressInfo = tuple[int, int, int, str, tuple[str, int] | tuple[str, int, int, int]]

PUBLIC = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]


def make_fetcher(
    handler: Callable[[httpx.Request], httpx.Response],
    resolver: Callable[[str, int], list] | None = None,
    **kwargs: object,
) -> HttpFetcher:
    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    return HttpFetcher(
        client=client,
        resolver=resolver or (lambda host, port: PUBLIC),
        **kwargs,  # type: ignore[arg-type]
    )


def test_fetch_returns_body_and_sends_expected_headers() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, headers={"content-type": "application/rss+xml; charset=utf-8"}, content=b"<rss/>")

    fetcher = make_fetcher(handler)
    assert fetcher.fetch("  https://feeds.example.com/rss.xml#frag  ") == b"<rss/>"
    assert len(seen) == 1
    assert str(seen[0].url) == "https://feeds.example.com/rss.xml"
    assert seen[0].headers["user-agent"] == "LeitorRSS/0.1"
    assert "application/rss+xml" in seen[0].headers["accept"]


@pytest.mark.parametrize(
    ("url", "expected_port"),
    [
        ("http://feeds.example.com/rss", 80),
        ("https://feeds.example.com/rss", 443),
        ("https://feeds.example.com:8443/rss", 8443),
    ],
)
def test_fetch_resolves_host_with_effective_port(url: str, expected_port: int) -> None:
    calls: list[tuple[str, int]] = []

    def resolver(host: str, port: int) -> list:
        calls.append((host, port))
        return PUBLIC

    fetcher = make_fetcher(lambda request: httpx.Response(200, content=b"ok"), resolver=resolver)
    fetcher.fetch(url)
    assert calls == [("feeds.example.com", expected_port)]


@pytest.mark.parametrize(
    "content_type",
    [
        "",
        "application/rss+xml; charset=utf-8",
        "application/atom+xml",
        "application/xml",
        "text/xml",
        "application/feed+json",
    ],
)
def test_fetch_accepts_supported_content_types(content_type: str) -> None:
    headers = {"content-type": content_type} if content_type else {}
    fetcher = make_fetcher(lambda request: httpx.Response(200, headers=headers, content=b"corpo"))
    assert fetcher.fetch("https://feeds.example.com/rss") == b"corpo"


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "192.168.0.10",
        "10.0.0.5",
        "169.254.169.254",
        "224.0.0.1",
        "0.0.0.0",
        "240.0.0.1",
        "::1",
        "fe80::1",
        "fc00::1",
    ],
)
def test_fetch_blocks_private_loopback_and_special_addresses(address: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("não deveria chamar a rede")

    def resolver(host: str, port: int) -> list:
        return [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", (address, 443, 0, 0))]

    fetcher = make_fetcher(handler, resolver=resolver)
    with pytest.raises(FetchError, match="endereços locais ou privados"):
        fetcher.fetch("https://feeds.example.com/rss")


def test_fetch_maps_dns_failures_to_fetch_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("não deveria chamar a rede")

    def failing(host: str, port: int) -> list:
        raise OSError("DNS indisponível")

    with pytest.raises(FetchError, match="Não foi possível resolver"):
        make_fetcher(handler, resolver=failing).fetch("https://feeds.example.com/rss")


def test_fetch_maps_empty_dns_answer_to_fetch_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("não deveria chamar a rede")

    with pytest.raises(FetchError, match="Não foi possível resolver"):
        make_fetcher(handler, resolver=lambda host, port: []).fetch("https://feeds.example.com/rss")


def test_fetch_rejects_invalid_url_before_network() -> None:
    def resolver(host: str, port: int) -> list:
        raise AssertionError("não deveria resolver")

    fetcher = make_fetcher(lambda request: httpx.Response(200), resolver=resolver)
    with pytest.raises(ValidationError):
        fetcher.fetch("ftp://feeds.example.com/rss")


def test_fetch_follows_relative_and_absolute_redirects_validating_each_hop() -> None:
    resolved: list[str] = []

    def resolver(host: str, port: int) -> list:
        resolved.append(host)
        return PUBLIC

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/rss.xml":
            return httpx.Response(302, headers={"location": "/v2/feed.xml"})
        if request.url.host == "feeds.example.com":
            return httpx.Response(301, headers={"location": "https://cdn.example.com/final.xml"})
        return httpx.Response(200, content=b"<rss>final</rss>")

    fetcher = make_fetcher(handler, resolver=resolver)
    assert fetcher.fetch("https://feeds.example.com/rss.xml") == b"<rss>final</rss>"
    assert resolved == ["feeds.example.com", "feeds.example.com", "cdn.example.com"]


def test_fetch_redirect_without_location_fails() -> None:
    fetcher = make_fetcher(lambda request: httpx.Response(302))
    with pytest.raises(FetchError, match="redirecionamento inválido"):
        fetcher.fetch("https://feeds.example.com/rss")


def test_fetch_exceeding_redirect_limit_fails() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "/proximo"})

    fetcher = make_fetcher(handler, max_redirects=1)
    with pytest.raises(FetchError, match="redirecionou vezes demais"):
        fetcher.fetch("https://feeds.example.com/rss")


@pytest.mark.parametrize(
    "location",
    ["ftp://feeds.example.com/rss", "javascript:alert(1)", "https://user:pass@feeds.example.com/rss"],
)
def test_fetch_redirect_to_invalid_target_fails(location: str) -> None:
    fetcher = make_fetcher(lambda request: httpx.Response(302, headers={"location": location}))
    with pytest.raises(FetchError, match="redirecionou para um endereço inválido"):
        fetcher.fetch("https://feeds.example.com/rss")


def test_fetch_redirect_to_private_host_fails_before_second_request() -> None:
    calls: list[str] = []

    def resolver(host: str, port: int) -> list:
        if host == "127.0.0.1":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]
        return PUBLIC

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})

    fetcher = make_fetcher(handler, resolver=resolver)
    with pytest.raises(FetchError, match="endereços locais ou privados"):
        fetcher.fetch("https://feeds.example.com/rss")
    assert len(calls) == 1


@pytest.mark.parametrize(
    "content_type",
    ["image/png", "audio/mpeg", "video/mp4", "application/pdf", "application/octet-stream", "application/zip"],
)
def test_fetch_blocks_unsupported_content_types(content_type: str) -> None:
    fetcher = make_fetcher(lambda request: httpx.Response(200, headers={"content-type": content_type}, content=b"x"))
    with pytest.raises(FetchError, match="tipo de conteúdo não suportado"):
        fetcher.fetch("https://feeds.example.com/rss")


def test_fetch_enforces_max_body_size() -> None:
    fetcher = make_fetcher(lambda request: httpx.Response(200, content=b"x" * 11), max_bytes=10)
    with pytest.raises(FetchError, match="excede o tamanho máximo"):
        fetcher.fetch("https://feeds.example.com/rss")

    exact = make_fetcher(lambda request: httpx.Response(200, content=b"x" * 10), max_bytes=10)
    assert exact.fetch("https://feeds.example.com/rss") == b"x" * 10


@pytest.mark.parametrize("status", [201, 204, 304, 404, 500])
def test_fetch_handles_success_and_http_error_statuses(status: int) -> None:
    fetcher = make_fetcher(lambda request: httpx.Response(status, content=b"corpo"))
    if 200 <= status < 300:
        assert fetcher.fetch("https://feeds.example.com/rss") == b"corpo"
    else:
        with pytest.raises(FetchError, match=f"HTTP {status}"):
            fetcher.fetch("https://feeds.example.com/rss")


def test_fetch_maps_timeout_to_fetch_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout")

    fetcher = make_fetcher(handler)
    with pytest.raises(FetchError, match="demorou demais"):
        fetcher.fetch("https://feeds.example.com/rss")


def test_fetch_maps_connection_errors_to_fetch_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede")

    fetcher = make_fetcher(handler)
    with pytest.raises(FetchError, match="Não foi possível conectar"):
        fetcher.fetch("https://feeds.example.com/rss")


def test_default_resolver_uses_socket_getaddrinfo(monkeypatch: pytest.MonkeyPatch) -> None:
    import rss_reader.fetcher as fetcher_module

    calls: list[tuple[str, int, object]] = []

    def fake_getaddrinfo(host: str, port: int, *args: object, **kwargs: object) -> list:
        calls.append((host, port, kwargs.get("type")))
        return PUBLIC

    monkeypatch.setattr(fetcher_module.socket, "getaddrinfo", fake_getaddrinfo)
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"ok")), follow_redirects=False)
    fetcher = HttpFetcher(client=client)
    try:
        assert fetcher.fetch("https://feeds.example.com/rss") == b"ok"
    finally:
        client.close()
    assert calls == [("feeds.example.com", 443, socket.SOCK_STREAM)]


def test_close_only_closes_owned_http_client() -> None:
    owned = HttpFetcher(resolver=lambda host, port: PUBLIC)
    owned.close()
    assert owned._client.is_closed is True

    external_client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200)))
    injected = HttpFetcher(client=external_client, resolver=lambda host, port: PUBLIC)
    injected.close()
    assert external_client.is_closed is False
    external_client.close()
