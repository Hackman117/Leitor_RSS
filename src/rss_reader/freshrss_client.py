"""Cliente da API Google Reader compatível do FreshRSS (somente stdlib + httpx)."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

import httpx

from .errors import AuthError, FetchError, ServerError, ValidationError
from .models import (
    Article,
    Feed,
    clean_summary,
    safe_link,
    validate_image_url,
)

READ_TAG = "user/-/state/com.google/read"
STARRED_TAG = "user/-/state/com.google/starred"
TIMEOUT_SECONDS = 10.0
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def validate_server_url(raw: str) -> str:
    """Valida a URL do servidor e devolve o endpoint base `.../api/greader.php`."""
    value = raw.strip()
    if not value:
        raise ValidationError("Informe a URL do servidor.")
    if _CONTROL_RE.search(value):
        raise ValidationError("A URL contém caracteres inválidos.")
    parts = urlsplit(value)
    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"}:
        raise ValidationError("Use uma URL http:// ou https://.")
    if parts.username is not None or parts.password is not None:
        raise ValidationError("A URL não pode conter usuário ou senha.")
    if not parts.hostname:
        raise ValidationError("A URL precisa conter um endereço válido.")
    try:
        port = parts.port
    except ValueError as exc:
        raise ValidationError("A porta da URL é inválida.") from exc
    host = parts.hostname.lower()
    if scheme == "http" and host not in _LOOPBACK_HOSTS:
        raise ValidationError("Use HTTPS para conectar ao servidor (HTTP só é permitido em localhost).")
    netloc = f"[{host}]" if ":" in host else host
    if port is not None:
        netloc = f"{netloc}:{port}"
    path = parts.path.rstrip("/")
    if not path.endswith("/api/greader.php"):
        path = f"{path}/api/greader.php"
    return urlunsplit((scheme, netloc, path, "", ""))


def _invalid_response(context: str) -> ServerError:
    return ServerError(f"Resposta inválida do servidor FreshRSS ({context}).")


def _json_object(response: httpx.Response, context: str) -> dict:
    try:
        data = response.json()
    except ValueError as exc:
        raise _invalid_response(context) from exc
    if not isinstance(data, dict):
        raise _invalid_response(context)
    return data


def _content_text(item: dict, key: str) -> str:
    block = item.get(key)
    if not isinstance(block, dict):
        return ""
    return str(block.get("content") or "")


def _item_link(item: dict) -> str:
    for key in ("canonical", "alternate"):
        entries = item.get(key)
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            link = safe_link(entry.get("href"))
            if link:
                return link
    return ""


def _parse_categories(raw: object) -> tuple[tuple[str, ...], bool, bool]:
    if not isinstance(raw, list):
        return (), False, False
    read = READ_TAG in raw
    starred = STARRED_TAG in raw
    categories: list[str] = []
    for value in raw:
        if not isinstance(value, str):
            continue
        if value == READ_TAG:
            continue
        if value.startswith("user/"):
            if "/label/" not in value:
                continue
            value = value.split("/label/", 1)[1]
        value = value.strip()
        if value and value not in categories:
            categories.append(value)
    return tuple(categories), read, starred


def _parse_image(raw: object) -> str | None:
    if not isinstance(raw, list):
        return None
    for enclosure in raw:
        if not isinstance(enclosure, dict):
            continue
        mime = str(enclosure.get("type") or "").lower()
        if not mime.startswith("image/"):
            continue
        url = validate_image_url(enclosure.get("href"))
        if url:
            return url
    return None


def timestamp_to_iso(item: dict) -> str:
    """Converte `published` (segundos) ou `timestampUsec` (microssegundos) em ISO UTC."""
    published = item.get("published")
    usec = item.get("timestampUsec")
    if isinstance(published, bool) or isinstance(usec, bool):
        return ""
    try:
        if published is not None:
            seconds = float(published)
        elif usec is not None:
            seconds = float(usec) / 1_000_000
        else:
            return ""
    except (TypeError, ValueError):
        return ""
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def parse_server_item(item: object) -> Article | None:
    """Converte um item do stream FreshRSS em Article; itens inválidos retornam None."""
    if not isinstance(item, dict):
        return None
    item_id = item.get("id")
    origin = item.get("origin")
    if not isinstance(item_id, str) or not item_id:
        return None
    if not isinstance(origin, dict):
        return None
    feed_id = origin.get("streamId")
    if not isinstance(feed_id, str) or not feed_id:
        return None
    raw_feed_title = origin.get("title")
    feed_title = raw_feed_title.strip() if isinstance(raw_feed_title, str) else ""
    categories, read, starred = _parse_categories(item.get("categories"))
    summary = clean_summary(_content_text(item, "summary") or _content_text(item, "content"))
    return Article(
        id=item_id,
        feed_id=feed_id,
        feed_title=feed_title,
        guid=item_id,
        title=clean_summary(item.get("title"), limit=200) or "(Sem título)",
        link=_item_link(item),
        summary=summary,
        published_at=timestamp_to_iso(item),
        categories=categories,
        image_url=_parse_image(item.get("enclosure")),
        read=read,
        starred=starred,
    )


class FreshRssClient:
    """Cliente síncrono do FreshRSS com login lazy e token de escrita em cache."""

    def __init__(
        self,
        server_url: str,
        username: str,
        password: str,
        client: httpx.Client | None = None,
    ) -> None:
        self.api_url = validate_server_url(server_url)
        self._username = username.strip()
        self._password = password
        if not self._username:
            raise ValidationError("Informe o usuário do FreshRSS.")
        if not password.strip():
            raise ValidationError("Informe a senha de API do FreshRSS.")
        self._owns_client = client is None
        self._client = (
            client
            if client is not None
            else httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=False)
        )
        self._auth_token: str | None = None
        self._write_token: str | None = None

    def _send(self, method: str, path: str, **kwargs: object) -> httpx.Response:
        try:
            response = self._client.request(
                method, f"{self.api_url}{path}", follow_redirects=False, **kwargs  # type: ignore[arg-type]
            )
        except httpx.TimeoutException as exc:
            raise FetchError("O servidor FreshRSS demorou demais para responder.") from exc
        except httpx.HTTPError as exc:
            raise FetchError("Não foi possível conectar ao servidor FreshRSS.") from exc
        status = response.status_code
        if status in (401, 403):
            raise AuthError("O servidor recusou as credenciais. Verifique usuário e senha de API.")
        if 300 <= status < 400:
            raise ServerError(
                "O servidor respondeu com um redirecionamento inesperado. Verifique a URL do servidor."
            )
        if not 200 <= status < 300:
            raise ServerError(f"O servidor respondeu com erro HTTP {status}.")
        return response

    def login(self) -> None:
        response = self._send(
            "POST",
            "/accounts/ClientLogin",
            data={"Email": self._username, "Passwd": self._password},
        )
        token = ""
        for line in response.text.splitlines():
            if line.startswith("Auth="):
                token = line.removeprefix("Auth=").strip()
        if not token:
            raise AuthError("Não foi possível autenticar no servidor FreshRSS.")
        self._auth_token = token

    def _auth_headers(self) -> dict[str, str]:
        if self._auth_token is None:
            self.login()
        return {"Authorization": f"GoogleLogin auth={self._auth_token}"}

    def _get_write_token(self) -> str:
        if self._write_token is None:
            response = self._send(
                "GET",
                "/reader/api/0/token",
                headers=self._auth_headers(),
            )
            token = response.text.strip()
            if not token:
                raise ServerError("O servidor não forneceu o token de escrita.")
            self._write_token = token
        return self._write_token

    def list_subscriptions(self) -> list[Feed]:
        response = self._send(
            "GET",
            "/reader/api/0/subscription/list",
            params={"output": "json"},
            headers=self._auth_headers(),
        )
        data = _json_object(response, "assinaturas")
        raw = data.get("subscriptions")
        if not isinstance(raw, list):
            raise _invalid_response("assinaturas")
        feeds: list[Feed] = []
        for item in raw:
            if not isinstance(item, dict):
                raise _invalid_response("assinaturas")
            feed_id = item.get("id")
            url = item.get("url")
            if not isinstance(feed_id, str) or not feed_id.strip():
                raise _invalid_response("assinaturas")
            if not isinstance(url, str) or not url.strip():
                raise _invalid_response("assinaturas")
            url = url.strip()
            title = str(item.get("title") or "").strip() or url
            feeds.append(
                Feed(
                    id=feed_id.strip(),
                    url=url,
                    title=title,
                    site_url=safe_link(item.get("htmlUrl")),
                    created_at="",
                )
            )
        return feeds

    def fetch_articles(self, max_items: int = 100) -> list[Article]:
        response = self._send(
            "GET",
            "/reader/api/0/stream/contents/reading-list",
            params={"n": str(max_items), "output": "json"},
            headers=self._auth_headers(),
        )
        data = _json_object(response, "artigos")
        raw = data.get("items", [])
        if not isinstance(raw, list):
            raise _invalid_response("artigos")
        articles: list[Article] = []
        for entry in raw:
            article = parse_server_item(entry)
            if article is not None:
                articles.append(article)
        return articles

    def quickadd(self, feed_url: str) -> str:
        response = self._send(
            "POST",
            "/reader/api/0/subscription/quickadd",
            params={"quickadd": feed_url},
            headers=self._auth_headers(),
        )
        payload = _json_object(response, "assinatura")
        stream_id = payload.get("streamId")
        if (
            payload.get("numResults") != 1
            or not isinstance(stream_id, str)
            or not stream_id
        ):
            error = payload.get("error")
            suffix = f": {error}" if isinstance(error, str) and error else "."
            raise ServerError(f"O servidor recusou a assinatura da fonte{suffix}")
        return stream_id

    def unsubscribe(self, feed_id: str) -> None:
        token = self._get_write_token()
        self._send(
            "POST",
            "/reader/api/0/subscription/edit",
            data={"ac": "unsubscribe", "s": feed_id, "T": token},
            headers=self._auth_headers(),
        )

    def _edit_tag(self, item_id: str, tag: str, enabled: bool) -> None:
        token = self._get_write_token()
        data = {"i": item_id, "T": token}
        data["a" if enabled else "r"] = tag
        self._send(
            "POST",
            "/reader/api/0/edit-tag",
            data=data,
            headers=self._auth_headers(),
        )

    def edit_tag(self, item_id: str, read: bool) -> None:
        self._edit_tag(item_id, READ_TAG, read)

    def edit_starred(self, item_id: str, starred: bool) -> None:
        self._edit_tag(item_id, STARRED_TAG, starred)

    def mark_all_read(self, stream_id: str, older_than_ns: int) -> None:
        token = self._get_write_token()
        self._send(
            "POST",
            "/reader/api/0/mark-all-as-read",
            data={"s": stream_id, "ts": str(older_than_ns), "T": token},
            headers=self._auth_headers(),
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
