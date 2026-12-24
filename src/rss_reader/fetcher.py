"""Busca HTTP segura de feeds, com limites, timeout e bloqueio de rede privada."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Iterable
from urllib.parse import urljoin, urlsplit

import httpx

from .errors import FetchError, ValidationError
from .models import normalize_feed_url

MAX_REDIRECTS = 3
MAX_BYTES = 4 * 1024 * 1024
TIMEOUT_SECONDS = 10.0
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
_BLOCKED_CONTENT_TYPES = {"application/pdf", "application/octet-stream", "application/zip"}
_BLOCKED_CONTENT_PREFIXES = ("image/", "audio/", "video/")
_REQUEST_HEADERS = {
    "User-Agent": "LeitorRSS/0.1",
    "Accept": (
        "application/rss+xml, application/atom+xml, application/xml, "
        "text/xml;q=0.9, application/feed+json;q=0.8, */*;q=0.1"
    ),
}

AddressInfo = tuple[int, int, int, str, tuple]
Resolver = Callable[[str, int], Iterable[AddressInfo]]


def _default_resolver(host: str, port: int) -> list[AddressInfo]:
    return socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)


def _ensure_public_host(url: str, resolver: Resolver) -> None:
    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        infos = list(resolver(host, port))
    except OSError as exc:
        raise FetchError(f"Não foi possível resolver o endereço “{host}”.") from exc
    if not infos:
        raise FetchError(f"Não foi possível resolver o endereço “{host}”.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise FetchError("Por segurança, fontes em endereços locais ou privados não são permitidas.")


def _redirect_target(current_url: str, location: str) -> str:
    target = urljoin(current_url, location)
    try:
        return normalize_feed_url(target)
    except ValidationError as exc:
        raise FetchError("A fonte redirecionou para um endereço inválido.") from exc


def _ensure_supported_type(content_type: str) -> None:
    mime = content_type.split(";", 1)[0].strip().lower()
    if mime in _BLOCKED_CONTENT_TYPES or mime.startswith(_BLOCKED_CONTENT_PREFIXES):
        raise FetchError(f"O endereço retornou um tipo de conteúdo não suportado ({mime}).")


class HttpFetcher:
    """Cliente HTTP síncrono com validação por salto de redirecionamento."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        resolver: Resolver | None = None,
        max_bytes: int = MAX_BYTES,
        max_redirects: int = MAX_REDIRECTS,
    ) -> None:
        self._owns_client = client is None
        self._client = (
            client
            if client is not None
            else httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=False)
        )
        self._resolver: Resolver = resolver or _default_resolver
        self._max_bytes = max_bytes
        self._max_redirects = max_redirects

    def fetch(self, raw_url: str) -> bytes:
        url = normalize_feed_url(raw_url)
        redirects = 0
        while True:
            _ensure_public_host(url, self._resolver)
            try:
                with self._client.stream("GET", url, headers=_REQUEST_HEADERS) as response:
                    status = response.status_code
                    if status in _REDIRECT_STATUSES:
                        location = response.headers.get("location")
                        if not location:
                            raise FetchError("A fonte enviou um redirecionamento inválido.")
                        redirects += 1
                        if redirects > self._max_redirects:
                            raise FetchError("A fonte redirecionou vezes demais.")
                        url = _redirect_target(url, location)
                        continue
                    if not 200 <= status < 300:
                        raise FetchError(f"A fonte respondeu com erro HTTP {status}.")
                    _ensure_supported_type(response.headers.get("content-type", ""))
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > self._max_bytes:
                            raise FetchError("A resposta da fonte excede o tamanho máximo permitido.")
                    return bytes(body)
            except FetchError:
                raise
            except httpx.InvalidURL as exc:
                raise FetchError("A fonte redirecionou para um endereço inválido.") from exc
            except httpx.TimeoutException as exc:
                raise FetchError("A fonte demorou demais para responder.") from exc
            except httpx.HTTPError as exc:
                raise FetchError("Não foi possível conectar à fonte.") from exc

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
