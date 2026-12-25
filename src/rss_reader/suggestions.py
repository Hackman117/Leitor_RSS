"""Catálogo local opt-in de fontes sugeridas, sem qualquer assinatura automática."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SuggestedFeed:
    """Uma fonte candidata do catálogo; só vira assinatura após ação explícita."""

    title: str
    url: str
    category: str
    description: str


SUGGESTED_FEEDS: tuple[SuggestedFeed, ...] = (
    SuggestedFeed(
        title="AERO Magazine",
        url="https://aeromagazine.uol.com.br/feed/",
        category="Aviação",
        description="Notícias de aviação civil, indústria aeronáutica e defesa.",
    ),
    SuggestedFeed(
        title="NASA · Image of the Day",
        url="https://science.nasa.gov/feed/apod-basic/",
        category="Ciência",
        description="Imagem astronômica diária publicada pela NASA.",
    ),
    SuggestedFeed(
        title="NASA JPL · Notícias de engenharia espacial",
        url="https://www.jpl.nasa.gov/feeds/news/",
        category="Engenharia Espacial",
        description="Missões, robótica e ciência do Jet Propulsion Laboratory.",
    ),
    SuggestedFeed(
        title="arXiv · Ciências planetárias (astro-ph.EP)",
        url="https://rss.arxiv.org/rss/astro-ph.EP",
        category="Engenharia Espacial",
        description="Artigos científicos de astrofísica planetária e exoplanetas.",
    ),
    SuggestedFeed(
        title="arXiv · Robótica (cs.RO)",
        url="https://rss.arxiv.org/rss/cs.RO",
        category="Mecatrônica",
        description="Pesquisa recente em robótica e sistemas autônomos.",
    ),
    SuggestedFeed(
        title="arXiv · Segurança da computação (cs.CR)",
        url="https://rss.arxiv.org/rss/cs.CR",
        category="Hacking",
        description="Artigos de criptografia, segurança de sistemas e privacidade.",
    ),
    SuggestedFeed(
        title="arXiv · Sistemas de controle (eess.SY)",
        url="https://rss.arxiv.org/rss/eess.SY",
        category="Engenharia",
        description="Artigos sobre controle, automação e teoria de sistemas.",
    ),
    SuggestedFeed(
        title="CISA · Alertas e avisos",
        url="https://www.cisa.gov/cybersecurity-advisories/all.xml",
        category="Hacking",
        description="Avisos de segurança e vulnerabilidades da agência dos EUA.",
    ),
    SuggestedFeed(
        title="Fedora Magazine",
        url="https://fedoramagazine.org/feed/",
        category="Linux e Open Source",
        description="Notícias e tutoriais do projeto Fedora e do ecossistema open source.",
    ),
    SuggestedFeed(
        title="Agência Brasil · Últimas notícias",
        url="https://agenciabrasil.ebc.com.br/rss/ultimasnoticias/feed.xml",
        category="Atualidades",
        description="Cobertura jornalística diária de política, economia e sociedade.",
    ),
    SuggestedFeed(
        title="Agência Brasil · Educação",
        url="https://agenciabrasil.ebc.com.br/rss/educacao/feed.xml",
        category="ENEM",
        description="Notícias sobre educação básica, universidades e políticas educacionais.",
    ),
    SuggestedFeed(
        title="Radioagência Nacional · Pesquisa e Inovação",
        url="https://agenciabrasil.ebc.com.br/radioagencia-nacional/rss/pesquisa-e-inovacao/feed.xml",
        category="Ciência",
        description="Reportagens em áudio sobre ciência, tecnologia e inovação.",
    ),
    SuggestedFeed(
        title="Revista de História · USP",
        url="https://revistas.usp.br/revhistoria/pt_BR/gateway/plugin/WebFeedGatewayPlugin/rss2",
        category="História",
        description="Artigos acadêmicos e resenhas da revista de História da USP.",
    ),
    SuggestedFeed(
        title="Cadernos de Ética e Filosofia Política · USP",
        url="https://revistas.usp.br/cefp/pt_BR/gateway/plugin/WebFeedGatewayPlugin/rss2",
        category="Filosofia",
        description="Artigos de ética, filosofia política e pensamento contemporâneo.",
    ),
    SuggestedFeed(
        title="Revista do Departamento de Geografia · USP",
        url="https://revistas.usp.br/rdg/pt_BR/gateway/plugin/WebFeedGatewayPlugin/rss2",
        category="Geografia",
        description="Pesquisa geográfica, território e meio ambiente publicados pela USP.",
    ),
    SuggestedFeed(
        title="Caminhos de Geografia · UFU",
        url="https://seer.ufu.br/index.php/caminhosdegeografia/gateway/plugin/WebFeedGatewayPlugin/rss2",
        category="Geografia",
        description="Artigos de geografia urbana, regional e ambiental da UFU.",
    ),
    SuggestedFeed(
        title="Hoje no Mundo Militar",
        url="https://hojenomundomilitar.com.br/feed/",
        category="Geopolítica",
        description="Análises de defesa, conflitos e geopolítica internacional.",
    ),
    SuggestedFeed(
        title="The Verge",
        url="https://www.theverge.com/rss/index.xml",
        category="Tecnologia",
        description="Notícias de tecnologia, produtos e cultura digital.",
    ),
    SuggestedFeed(
        title="TechCrunch",
        url="https://techcrunch.com/feed/",
        category="Tecnologia",
        description="Notícias sobre startups, venture capital e tecnologia.",
    ),
)
