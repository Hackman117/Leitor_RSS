"""Importação e exportação de assinaturas no formato OPML 2.0."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from xml.etree import ElementTree as ET

from .errors import ValidationError
from .models import Feed, normalize_feed_url, safe_link
from .suggestions import FALLBACK_CATEGORY, categorize_feed

OPML_MAX_BYTES = 1_000_000
_XML_HEADER = '<?xml version="1.0" encoding="UTF-8"?>\n'


@dataclass(frozen=True)
class OpmlEntry:
    """Fonte lida de um arquivo OPML."""

    title: str
    url: str


def _tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1].lower()


def export_opml(feeds: Sequence[Feed]) -> str:
    """Gera um OPML 2.0 agrupado por tema com as assinaturas informadas."""
    root = ET.Element("opml", {"version": "2.0"})
    head = ET.SubElement(root, "head")
    ET.SubElement(head, "title").text = "Leitor RSS"
    body = ET.SubElement(root, "body")
    grouped: dict[str, list[Feed]] = {}
    for feed in feeds:
        category = categorize_feed(feed.title, feed.url)
        grouped.setdefault(category, []).append(feed)
    ordered_categories = sorted(
        grouped, key=lambda category: (category == FALLBACK_CATEGORY, category)
    )
    for category in ordered_categories:
        folder = ET.SubElement(
            body,
            "outline",
            {"text": category, "title": category},
        )
        for feed in grouped[category]:
            attributes = {
                "type": "rss",
                "text": feed.title,
                "title": feed.title,
                "xmlUrl": feed.url,
            }
            site_url = safe_link(feed.site_url)
            if site_url:
                attributes["htmlUrl"] = site_url
            ET.SubElement(folder, "outline", attributes)
    ET.indent(root, space="  ")
    return _XML_HEADER + ET.tostring(root, encoding="unicode")


def parse_opml(data: bytes) -> tuple[OpmlEntry, ...]:
    """Lê um OPML 2.0 e devolve fontes válidas e únicas na ordem do arquivo."""
    if len(data) > OPML_MAX_BYTES:
        raise ValidationError("Arquivo OPML grande demais.")
    upper = data.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise ValidationError("Arquivo OPML contém declarações XML não permitidas.")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValidationError("Arquivo OPML inválido.") from exc
    if _tag(root) != "opml":
        raise ValidationError("Arquivo OPML inválido: elemento raiz opml ausente.")
    body = next((child for child in root if _tag(child) == "body"), None)
    if body is None:
        raise ValidationError("Arquivo OPML inválido: elemento body ausente.")
    entries: list[OpmlEntry] = []
    seen: set[str] = set()
    for outline in body.iter():
        if _tag(outline) != "outline":
            continue
        raw_url = next(
            (
                value
                for key, value in outline.attrib.items()
                if key.lower() == "xmlurl"
            ),
            None,
        )
        if raw_url is None:
            continue
        try:
            url = normalize_feed_url(raw_url)
        except ValidationError as exc:
            raise ValidationError(f"URL inválida no OPML: {raw_url}") from exc
        if url in seen:
            continue
        seen.add(url)
        title = outline.attrib.get("title") or outline.attrib.get("text") or ""
        entries.append(OpmlEntry(title=title.strip() or url, url=url))
    return tuple(entries)


def format_opml_export_message(count: int) -> str:
    """Mensagem de status para a exportação de OPML."""
    if count == 0:
        return "OPML exportado: nenhuma fonte cadastrada."
    if count == 1:
        return "OPML exportado: 1 fonte."
    return f"OPML exportado: {count} fontes."


def format_opml_import_message(imported: int, errors: Sequence[str]) -> str:
    """Mensagem de status para a importação de OPML, incluindo falhas por fonte."""
    if not errors:
        if imported == 0:
            return "Nenhuma fonte encontrada no OPML."
        if imported == 1:
            return "OPML importado: 1 fonte adicionada."
        return f"OPML importado: {imported} fontes adicionadas."
    detail = "; ".join(errors)
    if imported == 0:
        return f"Falha ao importar OPML: {detail}"
    noun = "1 fonte adicionada" if imported == 1 else f"{imported} fontes adicionadas"
    return f"OPML importado: {noun}. Erros: {detail}"
