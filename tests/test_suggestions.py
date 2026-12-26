from __future__ import annotations

from collections import Counter
from urllib.parse import urlsplit

from rss_reader.models import normalize_feed_url
from rss_reader.suggestions import (
    FALLBACK_CATEGORY,
    SUGGESTED_FEEDS,
    SuggestedFeed,
    categorize_feed,
)


SERVER_SUBSCRIPTION_URLS = (
    "https://github.com/FreshRSS/FreshRSS/releases.atom",
    "https://www.aeroflap.com.br/feed/",
    "https://aeromagazine.uol.com.br/feed/",
    "https://www.cavok.com.br/feed",
    "https://www.airandspaceforces.com/feed/",
    "https://hojenomundomilitar.com.br/feed/",
    "https://speedrun.substack.com/feed",
    "https://finance.yahoo.com/rss/",
    "https://www.infomoney.com.br/feed/",
    "https://pox.globo.com/rss/valor",
    "https://www.a16z.news/feed",
    "https://braziljournal.com/feed",
    "https://news.crunchbase.com/feed/",
    "https://review.firstround.com/glossary/rss/",
    "https://www.sourcery.vc/feed",
    "https://techcrunch.com/category/startups/feed/",
    "https://www.estadao.com.br/arc/outboundfeeds/feeds/rss/sections/economia/?body=%7B%22layout%22:%22google-news%22%7D",
    "https://feeds.arstechnica.com/arstechnica/index",
    "https://gizbr.uol.com.br/feed/",
    "https://olhardigital.com.br/feed/",
    "https://techcrunch.com/feed/",
    "https://www.theverge.com/rss/index.xml",
    "https://a16zfrontier.substack.com/feed",
)


def test_suggested_feed_catalog_is_complete_normalized_and_unique() -> None:
    assert len(SUGGESTED_FEEDS) == 260
    urls = [feed.url for feed in SUGGESTED_FEEDS]
    titles = [feed.title for feed in SUGGESTED_FEEDS]
    assert len(set(urls)) == len(urls)
    assert len(set(titles)) == len(titles)
    for feed in SUGGESTED_FEEDS:
        assert isinstance(feed, SuggestedFeed)
        assert feed.title and feed.title == feed.title.strip()
        assert feed.category and feed.category == feed.category.strip()
        assert len(feed.description) >= 20
        assert feed.description == feed.description.strip()
        assert feed.url.startswith("https://")
        assert normalize_feed_url(feed.url) == feed.url


def test_suggested_feed_catalog_covers_curated_areas() -> None:
    by_title = {feed.title: feed for feed in SUGGESTED_FEEDS}
    assert {feed.category for feed in SUGGESTED_FEEDS} == {
        "Atualidades",
        "Aviação",
        "Ciência",
        "Criptomoedas",
        "Cultura",
        "Direito",
        "Economia",
        "Empresas",
        "Empreendedorismo",
        "ENEM",
        "Engenharia",
        "Engenharia Espacial",
        "Esportes",
        "Filosofia",
        "Finanças",
        "Geografia",
        "Geopolítica",
        "Hacking",
        "História",
        "Internacional",
        "Linux e Open Source",
        "Mecatrônica",
        "Meio Ambiente",
        "Saúde",
        "Startups e Venture Capital",
        "Tecnologia",
    }
    assert by_title["NASA · Image of the Day"].url == "https://science.nasa.gov/feed/apod-basic/"
    assert by_title["Agência Brasil · Educação"].category == "ENEM"
    assert by_title["Revista de História · USP"].category == "História"
    assert by_title["Caminhos de Geografia · UFU"].url == (
        "https://seer.ufu.br/index.php/caminhosdegeografia/gateway/plugin/WebFeedGatewayPlugin/rss2"
    )
    assert by_title["CISA · Alertas e avisos"].category == "Hacking"
    assert by_title["The Verge"].category == "Tecnologia"
    assert by_title["TechCrunch"].url == "https://techcrunch.com/feed/"


def test_suggested_feed_catalog_includes_server_subscriptions() -> None:
    by_url = {feed.url: feed for feed in SUGGESTED_FEEDS}
    assert set(SERVER_SUBSCRIPTION_URLS) <= set(by_url)
    assert by_url["https://pox.globo.com/rss/valor"].title == "Valor Econômico"
    assert by_url["https://pox.globo.com/rss/valor"].category == "Finanças"
    assert by_url["https://a16zfrontier.substack.com/feed"].title == "a16z crypto"
    assert by_url["https://a16zfrontier.substack.com/feed"].category == "Criptomoedas"
    assert by_url["https://speedrun.substack.com/feed"].category == "Empreendedorismo"
    assert by_url["https://techcrunch.com/category/startups/feed/"].category == (
        "Startups e Venture Capital"
    )
    assert by_url["https://github.com/FreshRSS/FreshRSS/releases.atom"].category == (
        "Linux e Open Source"
    )
    assert by_url["https://www.airandspaceforces.com/feed/"].category == "Geopolítica"
    categories = [feed.category for feed in SUGGESTED_FEEDS]
    assert categories == sorted(categories)


def test_suggested_feed_catalog_has_several_distinct_sources_per_category() -> None:
    counts = Counter(feed.category for feed in SUGGESTED_FEEDS)
    assert len(counts) == 26
    assert min(counts.values()) >= 10
    by_category: dict[str, list[SuggestedFeed]] = {}
    for feed in SUGGESTED_FEEDS:
        by_category.setdefault(feed.category, []).append(feed)
    for category, feeds in by_category.items():
        hosts = [urlsplit(feed.url).hostname for feed in feeds]
        assert len(set(hosts)) == len(hosts), f"host repetido em {category}: {hosts}"
    by_title = {feed.title: feed for feed in SUGGESTED_FEEDS}
    assert by_title["BBC News Brasil"].category == "Atualidades"
    assert by_title["G1 · Brasil"].url == "https://g1.globo.com/rss/g1/brasil/"
    assert by_title["Revista Pesquisa FAPESP"].category == "Ciência"
    assert by_title["Cointelegraph Brasil"].category == "Criptomoedas"
    assert by_title["Portal do Bitcoin"].category == "Criptomoedas"
    assert by_title["Canal do Ensino"].category == "ENEM"
    assert by_title["Guia do Estudante"].category == "ENEM"
    assert by_title["Startupi"].category == "Empreendedorismo"
    assert by_title["Startups.com.br"].category == "Empreendedorismo"
    assert by_title["IEEE Spectrum"].category == "Engenharia"
    assert by_title["MIT News · Engenharia"].category == "Engenharia"
    assert by_title["SpaceNews"].category == "Engenharia Espacial"
    assert by_title["Revista Cult"].category == "Filosofia"
    assert by_title["Revista de Filosofia Aurora"].category == "Filosofia"
    assert by_title["Revista Mercator · UFC"].category == "Geografia"
    assert by_title["Tecnologia & Defesa"].category == "Geopolítica"
    assert by_title["Krebs on Security"].category == "Hacking"
    assert by_title["Café História"].category == "História"
    assert by_title["Revista Brasileira de História"].category == "História"
    assert by_title["Diolinux"].category == "Linux e Open Source"
    assert by_title["Robohub"].category == "Mecatrônica"
    assert by_title["Robotics & Automation News"].category == "Mecatrônica"
    assert by_title["G1 · Economia"].category == "Economia"
    assert by_title["Exame"].category == "Empresas"
    assert by_title["Conjur"].category == "Direito"
    assert by_title["GE"].category == "Esportes"
    assert by_title["BBC World"].category == "Internacional"
    assert by_title["((o))eco"].category == "Meio Ambiente"
    assert by_title["Drauzio Varella"].category == "Saúde"
    assert by_title["Rolling Stone Brasil"].category == "Cultura"


def test_categorize_feed_uses_catalog_then_keywords_and_fallback() -> None:
    assert categorize_feed("Título alterado", "https://WWW.CONJUR.COM.BR/feed/") == "Direito"
    assert categorize_feed("Boletim de Economia", "https://exemplo.com/rss") == "Economia"
    assert (
        categorize_feed("Novidades", "https://meublog.example/criptomoedas/feed")
        == "Criptomoedas"
    )
    assert categorize_feed("Café da manhã", "https://meublog.example/rss") == FALLBACK_CATEGORY
    assert categorize_feed("Feed sem URL normal", "ftp://invalido.example/rss") == FALLBACK_CATEGORY
    assert categorize_feed("Curso para o ENEM", "ftp://invalido.example/rss") == "ENEM"
