from __future__ import annotations

import pytest

RSS_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">
  <channel>
    <title>Ci\xc3\xaancia Hoje</title>
    <link>https://ciencia.example.com/</link>
    <item>
      <guid>artigo-1</guid>
      <title>Foguete reutiliz\xc3\xa1vel testado</title>
      <link>https://ciencia.example.com/foguete</link>
      <description>&lt;p&gt;Um &lt;b&gt;foguete&lt;/b&gt; pousou com sucesso.&lt;/p&gt;</description>
      <pubDate>Wed, 24 Dec 2026 12:00:00 GMT</pubDate>
      <category>Espa\xc3\xa7o</category>
      <category>Engenharia</category>
      <category>Espa\xc3\xa7o</category>
      <enclosure url="https://cdn.example.com/foguete.jpg" type="image/jpeg" length="1234"/>
    </item>
    <item>
      <guid>artigo-2</guid>
      <title>Rob\xc3\xb3tica na ind\xc3\xbastria</title>
      <link>http://ciencia.example.com/robotica</link>
      <description>Bra\xc3\xa7os rob\xc3\xb3ticos.</description>
      <pubDate>Thu, 23 Dec 2026 09:30:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""

ATOM_XML = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Canal Atom</title>
  <link href="https://atom.example.com/"/>
  <id>urn:uuid:feed-atom</id>
  <updated>2026-12-24T10:00:00Z</updated>
  <entry>
    <id>urn:uuid:entrada-1</id>
    <title>Entrada Atom</title>
    <link rel="alternate" href="https://atom.example.com/entrada-1"/>
    <updated>2026-12-24T10:00:00Z</updated>
    <summary>Resumo da entrada Atom.</summary>
    <category term="Ci\xc3\xaancia"/>
  </entry>
</feed>
"""

MEDIA_RSS_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">
  <channel>
    <title>Midias</title>
    <link>https://midias.example.com/</link>
    <item>
      <guid>media-1</guid>
      <title>Item com media</title>
      <link>https://midias.example.com/1</link>
      <media:content url="http://inseguro.example.com/a.jpg" type="image/jpeg"/>
      <media:thumbnail url="https://cdn.example.com/thumb.jpg"/>
    </item>
  </channel>
</rss>
"""

INVALID_HTML = b"<html><body>Isto n\xc3\xa3o \xc3\xa9 um feed</body></html>"


@pytest.fixture
def rss_xml() -> bytes:
    return RSS_XML


@pytest.fixture
def atom_xml() -> bytes:
    return ATOM_XML


@pytest.fixture
def media_rss_xml() -> bytes:
    return MEDIA_RSS_XML


@pytest.fixture
def invalid_html() -> bytes:
    return INVALID_HTML
