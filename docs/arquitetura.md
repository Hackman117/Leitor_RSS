# Arquitetura

## Visão geral

O Leitor RSS é um app local-first em Python 3.13 com UI Flet 1.1.5. A UI conversa apenas com o contrato `ReaderBackend`, que tem duas implementações intercambiáveis:

```
RssApp (Flet)
   │  ReaderBackend
   ├── LocalBackend ── Storage (SQLite) + HttpFetcher (httpx) + parser (feedparser)
   └── FreshRssBackend ── FreshRssClient (httpx) ── API Google Reader (/api/greader.php)
```

O app sempre inicia em modo local. O modo servidor só é ativado por ação explícita no diálogo **Configurações**.

## Módulos (`src/rss_reader/`)

| Módulo | Responsabilidade | Dependências externas |
|---|---|---|
| `errors.py` | Hierarquia `RssError` com mensagens pt-BR: `ValidationError`, `DuplicateFeedError`, `FetchError`, `InvalidFeedError`, `AuthError`, `ServerError`. | — |
| `models.py` | Dataclasses `Feed`, `Article`, `ParsedFeed`, `ParsedArticle`, `RefreshReport`; funções puras de normalização de URL, links/imagens seguros, limpeza de resumo, formatação de data ISO UTC e filtro sem acentos. | stdlib |
| `suggestions.py` | Catálogo local opt-in: `SuggestedFeed` (`title`, `url`, `category`, `description`) e `SUGGESTED_FEEDS` (260 fontes em 26 temas, 10 por tema, hosts distintos dentro de cada tema); `categorize_feed(title, url)` classifica uma fonte assinada (URL normalizada no catálogo → palavras-chave sem acento em título+URL → `Outras fontes`). Dados estáticos, sem rede, estado ou persistência. | - |
| `opml.py` | `OpmlEntry(title, url)`, `OPML_MAX_BYTES = 1_000_000`, `export_opml(feeds)` (OPML 2.0 em UTF-8, agrupado por `categorize_feed` com `Outras fontes` por último, `htmlUrl` só via `safe_link`), `parse_opml(data)` (tags/atributos case-insensitive, namespaces, outlines aninhados, `normalize_feed_url` + deduplicação, recusa tamanho/DOCTYPE/ENTITY/XML malformado/raiz sem `opml`/sem `body`/`xmlUrl` inválido) e mensagens `format_opml_export_message`/`format_opml_import_message`. Sem estado, rede ou persistência. | `xml.etree.ElementTree` stdlib |
| `parser.py` | `parse_feed(bytes)` com `feedparser`: valida versão do feed, extrai GUID (id/link/título), título, link, resumo limpo, data (published/updated), categorias sem duplicatas e primeira imagem HTTPS (enclosure, `media:content`, `media:thumbnail`). | `feedparser` |
| `fetcher.py` | `HttpFetcher.fetch(url)`: resolução DNS com bloqueio de IPs privados/loopback/link-local/reservados/multicast/unspecified; GET em streaming; redirects manuais (301/302/303/307/308) com máximo 3 e revalidação por salto; timeout 10 s; limite 4 MiB; recusa content-types binários; mapeia erros `httpx` para `FetchError`. | `httpx`, `ipaddress`, `socket` |
| `storage.py` | `Storage`: SQLite com `PRAGMA foreign_keys=ON`, lock `RLock`, migrações aditivas versionadas por `PRAGMA user_version` (v1: feeds/articles/app_settings; v2: categories/image_url; v3: starred), CRUD de fontes e artigos, `upsert_article` (insere novo retornando `True`, atualiza existente retornando `False` sem mexer em `read`/`starred`), `set_starred`, filtros de não lidos/favoritos, contadores de não lidos e `app_settings`. | `sqlite3` stdlib |
| `local_backend.py` | Protocolos `FeedFetcher` e `ReaderBackend`; `LocalBackend` (inclui `set_starred` e `list_articles(..., starred_only=...)`); funções puras `format_refresh_message` e `format_mark_all_message` para mensagens de status. | — |
| `freshrss_client.py` | `validate_server_url` (HTTPS obrigatório fora de loopback, canonicaliza `.../api/greader.php`), `FreshRssClient` com login lazy via `ClientLogin`, token de escrita em cache, `_send` com mapeamento de erros (401/403→`AuthError`, 3xx e outros status→`ServerError`, timeout/HTTPError→`FetchError`), parsing de itens do servidor (`parse_server_item`, categorias, tags `read`/`starred`, imagem HTTPS, links, timestamps) e operações `list_subscriptions`, `fetch_articles`, `quickadd`, `unsubscribe`, `edit_tag`, `edit_starred`, `mark_all_read`, `close`. | `httpx` |
| `freshrss_backend.py` | Protocolo `FreshRssApi`; `FreshRssBackend` implementa `ReaderBackend` com cache em memória; `refresh` preserva o cache se a chamada falhar; `add_feed` normaliza URL, recusa duplicata, chama `quickadd`, atualiza e exige a fonte na lista; `remove_feed`, `set_read`, `set_starred` (via `dataclasses.replace`), `list_articles` com filtros de não lidos/favoritos e `mark_all_read` (stream `feed/<id>` ou `user/-/state/com.google/reading-list`, timestamp em nanossegundos com clock injetável). | — |
| `ui_theme.py` | Tokens e paletas Material 3: `Palette` (inclui `button`), `DARK_PALETTE`, `LIGHT_PALETTE`, `palette_for(theme_mode)`, medidas `SIDEBAR_WIDTH = 230`, `ARTICLE_LIST_WIDTH = 320` e `READING_MAX_WIDTH = 720`. | `flet` |
| `app.py` | `RssApp`: monta a página Flet, mantém estado de modo (`_mode`), seleção, busca (`_query`), filtro contextual (`_unread_only`), categorias recolhidas (`_collapsed_categories`, restauradas de `app_settings`/`collapsed_categories` e persistidas a cada alteração), status, layout compacto e paleta ativa. Renderiza shell escuro por padrão com topbar (marca, busca, ações rotuladas no desktop ou botões de ícone no compacto), barra de status com selo de modo, sidebar (Adicionar fonte, Descobrir fontes, Todas as notícias, Não lidos, Favoritos, seção FONTES agrupada automaticamente por tema com cabeçalhos recolhíveis, não lidos por tema, botão *Recolher tudo*/*Expandir tudo*, contadores e remoção), cartões de artigo e painel de leitura; converte largura física em lógica por `device_pixel_ratio`, usa breakpoint 900 px lógicos, diálogos de adicionar fonte, Fontes sugeridas (agrupado por tema) e Configurações (Aparência + Fontes (OPML) + Servidor FreshRSS), tema escuro/claro persistido em `app_settings` (`theme_mode`, padrão escuro), abertura de links (`UrlLauncher` ou callback injetado); `build_default_storage`, `main(page)` e `run()`. | `flet` |
| `__main__.py` | Executa `run()` para permitir `python -m rss_reader`. | — |

## Contrato `ReaderBackend`

```python
def list_feeds(self) -> list[Feed]
def unread_counts(self) -> dict[str, int]
def list_articles(
    self,
    feed_id: str | None = None,
    unread_only: bool = False,
    query: str = "",
    starred_only: bool = False,
) -> list[Article]
def add_feed(self, raw_url: str) -> Feed
def refresh(self) -> RefreshReport
def remove_feed(self, feed_id: str) -> bool
def set_read(self, article_id: str, read: bool) -> bool
def set_starred(self, article_id: str, starred: bool) -> bool
def mark_all_read(self, feed_id: str | None = None) -> int
```

- IDs são `str` nos dois modos (UUIDs locais ou IDs nativos do FreshRSS).
- `list_articles` ordena do mais recente para o mais antigo; no modo local a ordenação é `published_at DESC, rowid DESC`, com filtros `unread_only`/`starred_only` no SQLite e `query` aplicado em memória via `filter_articles`. No modo servidor `filter_articles` combina `unread_only`, `starred_only` e `query` sobre o cache.
- `set_starred` atualiza o SQLite local ou envia `edit-tag` com `user/-/state/com.google/starred` no servidor, atualizando o cache só após sucesso.
- `refresh` no modo local continua após erro de uma fonte e relata `errors` por fonte; no modo servidor retorna `RefreshReport` com erro único se a API falhar.

## Fluxo da UI (`app.py`)

- **Estado:** `_mode` (`local`/`server`), `_backend`, `_selected_feed_id`, `_selected_article_id`, `_collapsed_categories` (temas recolhidos na sidebar, carregados de `app_settings`/`collapsed_categories` em `mount()` e persistidos como lista JSON ordenada), `_query`, `_unread_only` (filtro contextual, não persistido), `_status`, `_compact`, `_compact_view` (`feeds`/`articles`/`detail`) e `_palette`. Valores ausentes, JSON inválido, não-listas ou itens não-string em `collapsed_categories` são ignorados sem quebrar a abertura.
- **Responsividade:** `COMPACT_BREAKPOINT = 900` px **lógicos**. `_logical_width()` divide `page.width` por `page.media.device_pixel_ratio` (fallback 1); `page.width is None` é tratado como desktop. O container raiz recebe `width` explícito em pixels lógicos. `_reader_width()` calcula a coluna de leitura entre 280 e 720 px lógicos. `page.on_resize` recalcula o modo compacto e sempre chama `_render()` para atualizar a largura explícita da raiz; se o modo não mudou, preserva a view compacta e a seleção; se entrou no compacto, volta para `feeds`.
- **Controles persistentes:** busca, ações superiores (Atualizar e Configurações; no compacto, `IconButton` com tooltip), seção FONTES agrupada por tema (`categorize_feed`) com cabeçalho clicável (`nav:category:<tema>`) que alterna seta e esconde/mostra os feeds do grupo via `_toggle_category`/`_render()`, contador `count:category:<tema>` com o total de não lidos do tema, botão `nav:toggle-all-categories` (*Recolher tudo*/*Expandir tudo*, exibido só quando há fontes) que recolhe todos os temas se algum estiver expandido ou expande todos se todos estiverem recolhidos via `_toggle_all_categories`, contadores e remoção, lista de cartões com estrela e detalhe com ações (favorito, lido/não lido, abrir link), selo de modo na barra de status, checkbox "Somente não lidos" em Favoritos/fonte e botão "Adicionar fonte" preenchido. Temas são ordenados alfabeticamente, com `Outras fontes` por último. `_toggle_category` e `_toggle_all_categories` persistem `collapsed_categories` antes de `_render()`. `_render()` reaplica a paleta, atualiza lista/detalhe e recria a árvore raiz.
- **Favoritos:** a estrela no cartão e o botão no detalhe chamam `_on_toggle_starred`; o status exibe "Artigo adicionado aos favoritos."/"Artigo removido dos favoritos." e erros do backend viram status sem alterar o estado. O detalhe mostra "Favorito" quando aplicável.
- **Tema:** `mount()` lê `theme_mode` de `app_settings`: `"light"` → claro; ausente ou inválido → escuro (padrão). O diálogo **Configurações → Aparência** alterna o tema, atualiza rótulo/ícone e `_on_toggle_theme` persiste `"dark"`/`"light"` e re-renderiza sem fechar o diálogo.
- **Compacto:** fluxo `Feeds` → clique numa fonte ou visão abre `Artigos`; clique num artigo abre `Leitura`; botões "Voltar às fontes"/"Voltar aos artigos".
- **Diálogo Adicionar fonte:** campo URL, botões Cancelar/Adicionar e envio por Enter; validação/erros do backend aparecem dentro do diálogo e o mantêm aberto.
- **Diálogo Fontes sugeridas:** o botão "Descobrir fontes" da sidebar abre um `AlertDialog` com explicação opt-in e lista rolável de `SUGGESTED_FEEDS` (260 fontes em 26 temas, 10 por tema) agrupada por tema via `itertools.groupby`, com cabeçalho `TEMA.upper()` único por categoria. Cada item exibe título, descrição, URL e ação: `OutlinedButton` "Adicionar" ou, quando a URL já está em `backend.list_feeds()`, "Já adicionada" desabilitado. Abrir o diálogo não chama o backend nem a rede. Só o clique em "Adicionar" chama `backend.add_feed(url)` no backend ativo (local ou FreshRSS), atualiza o status, executa `_reload()` e reconstrói a lista do diálogo; `RssError` (rede, validação, duplicidade) aparece no próprio diálogo e a lista é reconstruída. "Fechar" descarta o diálogo sem assinatura. O catálogo não cria tabela nem configuração.
- **Diálogo Configurações:** conteúdo em `ft.Container(width=480, height=280)` com `ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO)` e seções nesta ordem: Aparência (tema atual e botão alternar), Fontes (OPML) e Servidor FreshRSS (URL/usuário/senha com `password=True`, texto de que a senha fica só em memória), botões **Usar modo local**, **Cancelar** e **Conectar**. Na seção Fontes (OPML), o campo `Arquivo OPML` inicia com `str(Path.home() / "leitor_rss.opml")` e aceita `~`; **Exportar OPML** lista `self._backend.list_feeds()`, grava `export_opml(feeds)` em UTF-8 e mostra `format_opml_export_message`; **Importar OPML** lê o arquivo, chama `parse_opml` e `self._backend.add_feed(entry.url)` para cada fonte, coleta `RssError` por URL e mostra `format_opml_import_message`; erros de caminho vazio/leitura/escrita aparecem no diálogo, que permanece aberto, e o status global é atualizado com recarga da lista/sidebar. Ao conectar: cria cliente pela fábrica, monta `FreshRssBackend`, chama `connect()`; em erro fecha o cliente pendente e mostra a mensagem no diálogo; em sucesso fecha o cliente anterior (se houver), salva apenas `server_url` e `server_username`, fecha o diálogo e atualiza. Ao voltar ao modo local: fecha o cliente, restaura o backend local, limpa seleção e recarrega. O estado do modo servidor não é restaurado automaticamente na abertura do app.
- **Abrir link:** usa o callback `open_url` se fornecido (testes/embedding) ou `page.run_task(ft.UrlLauncher().launch_url, url)`.
- **Persistência de senha:** nunca sai da memória; não há chave de senha no SQLite.

## Esquema SQLite (v3)

```sql
feeds(
  id TEXT PRIMARY KEY,
  url TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL,
  site_url TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
)
articles(
  id TEXT PRIMARY KEY,
  feed_id TEXT NOT NULL REFERENCES feeds(id) ON DELETE CASCADE,
  guid TEXT NOT NULL,
  title TEXT NOT NULL,
  link TEXT NOT NULL DEFAULT '',
  summary TEXT NOT NULL DEFAULT '',
  published_at TEXT NOT NULL DEFAULT '',
  read INTEGER NOT NULL DEFAULT 0 CHECK (read IN (0, 1)),
  categories TEXT NOT NULL DEFAULT '[]',  -- v2, JSON
  image_url TEXT,                          -- v2
  starred INTEGER NOT NULL DEFAULT 0 CHECK (starred IN (0, 1)),  -- v3
  UNIQUE(feed_id, guid)
)
app_settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)
```

Chaves de `app_settings` usadas pela UI: `server_url` (canonical `.../api/greader.php`), `server_username`, `theme_mode` (`"dark"` ou `"light"`) e `collapsed_categories` (lista JSON de temas recolhidos na sidebar, ex.: `["Aviação", "Economia"]`).

## Contrato FreshRSS usado

Base: `{server_url}/api/greader.php` (canonicalizado por `validate_server_url`).

| Operação | Método e caminho | Parâmetros observados |
|---|---|---|
| Login | `POST /accounts/ClientLogin` | formulário `Email`, `Passwd`; resposta texto com linha `Auth=<token>` |
| Token de escrita | `GET /reader/api/0/token` | header `Authorization: GoogleLogin auth=<token>` |
| Listar assinaturas | `GET /reader/api/0/subscription/list` | `output=json` |
| Artigos | `GET /reader/api/0/stream/contents/reading-list` | `n=<máx>`, `output=json` |
| Assinar | `POST /reader/api/0/subscription/quickadd` | query `quickadd=<url>`; resposta JSON com `streamId` e `numResults` |
| Remover | `POST /reader/api/0/subscription/edit` | `ac=unsubscribe`, `s=<id>`, `T=<token>` |
| Marcar/desmarcar lido | `POST /reader/api/0/edit-tag` | `i=<item>`, `a` ou `r` = `user/-/state/com.google/read`, `T=<token>` |
| Favoritar/desfavoritar | `POST /reader/api/0/edit-tag` | `i=<item>`, `a` ou `r` = `user/-/state/com.google/starred`, `T=<token>` |
| Marcar tudo | `POST /reader/api/0/mark-all-as-read` | `s=<stream>`, `ts=<nanossegundos>`, `T=<token>` |

O contrato foi conferido na [documentação oficial do FreshRSS](https://freshrss.github.io/FreshRSS/en/developers/06_GoogleReader_API.html) e no fonte `p/api/greader.php` (upstream `edge`): em `mark-all-as-read`, o parâmetro `ts` é descrito no código como "Older than timestamp in nanoseconds". Nenhum código PHP do FreshRSS foi copiado ou embutido; o FreshRSS roda como serviço externo do usuário.

## Decisões de design

- **IDs `str` e contrato único:** permitem testar a UI com qualquer backend e manter os dois modos intercambiáveis sem conversões.
- **Cache do backend servidor:** a API é a fonte da verdade; `refresh()` substitui o cache completo a partir de `subscription/list` + `stream/contents/reading-list`. O estado de leitura e de favoritos é atualizado localmente só após sucesso da chamada remota.
- **Favoritos locais e remotos:** no modo local a estrela é uma coluna booleana (`starred`) no SQLite; no modo servidor é a tag `user/-/state/com.google/starred` lida no parsing e alterada via `edit-tag`. Ambos usam o mesmo contrato `set_starred`/`starred_only`.
- **Tema persistente:** a preferência claro/escuro fica em `app_settings` (`theme_mode`), com escuro como padrão, e é restaurada no `mount()`; não envolve segredos nem sincronização remota.
- **Catálogo opt-in e agrupamento automático:** `suggestions.py` é só um catálogo estático; a assinatura passa pelo mesmo `backend.add_feed` dos modos local/servidor e o estado "Já adicionada" é derivado de `list_feeds()`, sem persistir sugestões nem histórico de uso. A sidebar e o diálogo agrupam por tema: o catálogo de sugestões agrupa por `category`; a sidebar usa `categorize_feed(title, url)` (URL no catálogo → palavras-chave → `Outras fontes`). O recolhimento é apenas visual, mas o conjunto de temas recolhidos é persistido como preferência local em `app_settings` (`collapsed_categories`, JSON), sem migração de schema e sem depender de segredos ou da rede.
- **OPML via stdlib:** `opml.py` usa só `xml.etree.ElementTree`, sem biblioteca de terceiros, tabela ou configuração nova. Exportar agrupa pelo `categorize_feed` já existente; importar normaliza/deduplica URLs e delega cada assinatura ao `backend.add_feed`, preservando a paridade local/FreshRSS e sem interpretar títulos/pastas do arquivo. Entidades e DOCTYPE são recusados antes do parse e o tamanho é limitado a 1 MB, evitando expansão de entidades e arquivos abusivos. O arquivo fica no caminho local informado pelo usuário; nada é enviado além das URLs assinadas pelo backend ativo.
- **Layout em pixels lógicos:** medidas ficam em `ui_theme.py`; o Flet 1.1.5 pode reportar largura física, então a UI usa `device_pixel_ratio` para decidir entre três painéis e fluxo compacto (breakpoint 900).
- **Senha só em memória:** requisito de segurança; a UI nunca persiste nem registra a senha.
- **Fetcher conservador:** bloqueio de rede privada, redirects manuais e limites protegem contra SSRF e respostas abusivas no modo local.
- **Sem host Flutter nos testes:** `RssApp` recebe uma página compatível e é testado chamando handlers reais e inspecionando propriedades visíveis dos controles.

## Limitações conhecidas

- Sem atualização automática/periódica; sem edição de pastas/labels na UI; sem FTS5; sem leitura do conteúdo completo do artigo; sem reconexão automática ao modo servidor.
- **OPML:** importação sequencial (uma busca HTTP por fonte), sem preservar pastas/títulos do arquivo (o título vem do fetch), campo de caminho textual sem seletor nativo de arquivos e sem validação real de `quickadd` contra um FreshRSS (coberto só por cliente falso/MockTransport). O export agrupa pelo `categorize_feed`, não pelas pastas do leitor de origem.
- O catálogo de fontes sugeridas é estático (260 fontes em 26 temas) e suas URLs não são revalidadas automaticamente; a curadoria de 25/12/2026 validou os feeds novos por HTTP + `feedparser`, mas alguns feeds legados mantidos para compatibilidade (Yahoo Finance, Hoje no Mundo Militar) não responderam. A adição em modo servidor passa por `quickadd` e não foi testada contra um FreshRSS real (apenas com cliente falso/MockTransport). O agrupamento da sidebar não permite edição manual/renomeação de grupos; apenas o estado recolhido dos temas é persistido em `app_settings` (`collapsed_categories`).
- **Janela desktop real:** em 25/12/2026 a UI foi aberta em janela Flet 1.1.5 no Windows (1280×720; layout compacto redimensionado para 480×860) usando banco SQLite temporário de demonstração. As capturas reais ficam em `docs/assets/captura-desktop-escuro.png`, `captura-desktop-claro.png`, `captura-compacto-escuro.png` e `captura-fontes-sugeridas.png` (diálogo aberto via launcher temporário fora do repositório). Os SVGs `ui-desktop.svg`/`ui-mobile.svg` permanecem como ilustrações antigas, **não** são capturas reais nem representam o shell atual. Em 26/12/2026 a janela real foi reaberta (launcher temporário e cópia temporária do SQLite local) para conferir o diálogo Configurações com a seção Fontes (OPML) e a barra de ações visível em 1280×720, sem alterar os dados do banco real do usuário.
- **Empacotamento:** `flet-desktop==1.1.5` foi instalado apenas no `.venv` para a validação da janela real e não está declarado no `pyproject.toml`; builds web e mobile não foram gerados nem validados.
- Sem validação real de operações de escrita no FreshRSS (`quickadd`, `unsubscribe`, `edit-tag`, `mark-all-as-read`); a validação real de 24/12/2026 foi somente leitura (login, token, 23 assinaturas e artigos), e as escritas usam testes com mocks.
- Sem builds mobile/web gerados.
- O bloqueio de rede privada não cobre DNS rebinding (o hostname é re-resolvido pelo `httpx` ao conectar).
- O modo servidor exige que a instância seja alcançável pela máquina (HTTPS/Tailscale ou túnel); não há verificação de certificado customizada além do padrão do `httpx`.
