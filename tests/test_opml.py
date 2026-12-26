from __future__ import annotations

from xml.etree import ElementTree as ET

import pytest

from rss_reader.errors import ValidationError
from rss_reader.models import Feed
from rss_reader.opml import (
    OPML_MAX_BYTES,
    OpmlEntry,
    export_opml,
    format_opml_export_message,
    format_opml_import_message,
    parse_opml,
)
from rss_reader.suggestions import SUGGESTED_FEEDS


def catalog_url(title: str) -> str:
    found = [feed.url for feed in SUGGESTED_FEEDS if feed.title == title]
    assert len(found) == 1
    return found[0]


def make_feed(
    feed_id: str,
    title: str,
    url: str,
    site_url: str = "",
) -> Feed:
    return Feed(
        id=feed_id,
        url=url,
        title=title,
        site_url=site_url,
        created_at="2026-12-25T12:00:00+00:00",
    )


def test_export_opml_groups_by_topic_and_escapes_values() -> None:
    feeds = [
        make_feed("1", "Meu blog", "https://blog.example/rss"),
        make_feed(
            "2",
            "AERO Magazine",
            catalog_url("AERO Magazine"),
            "https://aeromagazine.uol.com.br/",
        ),
        make_feed(
            "3",
            "Ciência Hoje",
            catalog_url("Ciência Hoje"),
            "https://cienciahoje.org.br/?x=1&y=2",
        ),
        make_feed(
            "4",
            "Aviação & <Título>",
            "https://outro.example/feed?a=1&b=2",
            "javascript:alert(1)",
        ),
    ]

    exported = export_opml(feeds)
    assert exported.startswith('<?xml version="1.0" encoding="UTF-8"?>\n')
    assert "Aviação &amp; &lt;Título&gt;" in exported
    assert "a=1&amp;b=2" in exported
    assert "javascript:" not in exported

    root = ET.fromstring(exported)
    assert root.tag == "opml"
    assert root.attrib == {"version": "2.0"}
    assert root.findtext("head/title") == "Leitor RSS"
    body = root.find("body")
    assert body is not None
    folders = list(body)
    assert [folder.attrib["text"] for folder in folders] == [
        "Aviação",
        "Ciência",
        "Outras fontes",
    ]
    assert [folder.attrib["title"] for folder in folders] == [
        "Aviação",
        "Ciência",
        "Outras fontes",
    ]
    aviation = list(folders[0])
    assert [item.attrib["xmlUrl"] for item in aviation] == [
        catalog_url("AERO Magazine"),
        "https://outro.example/feed?a=1&b=2",
    ]
    assert aviation[0].attrib["text"] == "AERO Magazine"
    assert aviation[0].attrib["title"] == "AERO Magazine"
    assert aviation[0].attrib["type"] == "rss"
    assert aviation[0].attrib["htmlUrl"] == "https://aeromagazine.uol.com.br/"
    assert "htmlUrl" not in aviation[1].attrib
    science = list(folders[1])
    assert science[0].attrib["htmlUrl"] == "https://cienciahoje.org.br/?x=1&y=2"
    other = list(folders[2])
    assert "htmlUrl" not in other[0].attrib

    entries = parse_opml(exported.encode("utf-8"))
    assert entries == (
        OpmlEntry(title="AERO Magazine", url=catalog_url("AERO Magazine")),
        OpmlEntry(
            title="Aviação & <Título>",
            url="https://outro.example/feed?a=1&b=2",
        ),
        OpmlEntry(title="Ciência Hoje", url=catalog_url("Ciência Hoje")),
        OpmlEntry(title="Meu blog", url="https://blog.example/rss"),
    )


def test_export_opml_without_feeds_is_valid_and_parses_empty() -> None:
    exported = export_opml([])
    root = ET.fromstring(exported)
    body = root.find("body")
    assert body is not None
    assert list(body) == []
    assert parse_opml(exported.encode("utf-8")) == ()


def test_parse_opml_handles_nested_outlines_case_and_duplicates() -> None:
    data = b"""<?xml version="1.0" encoding="UTF-8"?>
    <opml version="1.0">
      <body>
        <outline text="Pasta">
          <outline type="rss" text="Somente text" xmlUrl="https://um.example/feed" />
          <outline type="rss" title="Titulo" xmlurl="https://dois.example/feed#frag" />
          <outline type="rss" text="   " xmlUrl="https://tres.example/feed" />
          <outline type="rss" xmlUrl="https://quatro.example/feed" />
          <outline text="Pasta vazia" />
        </outline>
        <outline type="rss" title="Duplicado" xmlUrl="HTTPS://UM.EXAMPLE/feed" />
      </body>
    </opml>"""
    assert parse_opml(data) == (
        OpmlEntry(title="Somente text", url="https://um.example/feed"),
        OpmlEntry(title="Titulo", url="https://dois.example/feed"),
        OpmlEntry(title="https://tres.example/feed", url="https://tres.example/feed"),
        OpmlEntry(title="https://quatro.example/feed", url="https://quatro.example/feed"),
    )


def test_parse_opml_accepts_namespaced_document() -> None:
    data = b"""<opml xmlns="http://example.com/opml" version="2.0">
      <body><outline title="Feed" xmlUrl="https://ns.example/feed" /></body>
    </opml>"""
    assert parse_opml(data) == (
        OpmlEntry(title="Feed", url="https://ns.example/feed"),
    )


def test_parse_opml_rejects_invalid_documents_and_unsafe_xml() -> None:
    with pytest.raises(ValidationError, match="Arquivo OPML inválido\\."):
        parse_opml(b"<opml><body>")
    with pytest.raises(ValidationError, match="raiz opml ausente"):
        parse_opml(b"<rss></rss>")
    with pytest.raises(ValidationError, match="elemento body ausente"):
        parse_opml(b'<opml version="2.0"></opml>')
    with pytest.raises(ValidationError, match="grande demais"):
        parse_opml(b" " * (OPML_MAX_BYTES + 1))
    with pytest.raises(ValidationError, match="declarações XML não permitidas"):
        parse_opml(b'<!DOCTYPE opml SYSTEM "http://example.com/opml.dtd"><opml/>')
    with pytest.raises(ValidationError, match="declarações XML não permitidas"):
        parse_opml(b"<!ENTITY xxe SYSTEM 'file:///etc/passwd'><opml/>")


def test_parse_opml_rejects_invalid_feed_url() -> None:
    with pytest.raises(ValidationError, match="URL inválida no OPML: ftp://x/feed"):
        parse_opml(b'<opml><body><outline xmlUrl="ftp://x/feed" /></body></opml>')
    with pytest.raises(ValidationError, match="URL inválida no OPML: "):
        parse_opml(b'<opml><body><outline xmlUrl="  " /></body></opml>')


def test_opml_messages_cover_counts_and_errors() -> None:
    assert format_opml_export_message(0) == "OPML exportado: nenhuma fonte cadastrada."
    assert format_opml_export_message(1) == "OPML exportado: 1 fonte."
    assert format_opml_export_message(3) == "OPML exportado: 3 fontes."
    assert (
        format_opml_import_message(0, [])
        == "Nenhuma fonte encontrada no OPML."
    )
    assert (
        format_opml_import_message(1, [])
        == "OPML importado: 1 fonte adicionada."
    )
    assert (
        format_opml_import_message(3, [])
        == "OPML importado: 3 fontes adicionadas."
    )
    assert (
        format_opml_import_message(0, ["https://x.example/feed: Falha."])
        == "Falha ao importar OPML: https://x.example/feed: Falha."
    )
    assert (
        format_opml_import_message(
            1,
            [
                "https://a.example/feed: Já cadastrada.",
                "https://b.example/feed: Erro de rede.",
            ],
        )
        == "OPML importado: 1 fonte adicionada. Erros: "
        "https://a.example/feed: Já cadastrada.; https://b.example/feed: Erro de rede."
    )
    assert (
        format_opml_import_message(2, ["https://x.example/feed: Falha."])
        == "OPML importado: 2 fontes adicionadas. Erros: https://x.example/feed: Falha."
    )
