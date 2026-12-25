# Arquitetura

## Visão geral

O Leitor RSS é um app local-first em Python 3.13 com UI Flet 1.1.5. A UI conversa apenas com o contrato `ReaderBackend`, que tem duas implementações intercambiáveis:

```
RssApp (Flet)
   │  ReaderBackend
   ├── LocalBackend ── Storage (SQLite) + HttpFetcher (httpx) + parser (feedparser)
   └── FreshRssBackend ── FreshRssClient (httpx) ── API Google Reader (/api/greader.php)
```

O app sempre inicia em modo local. O modo servidor só é ativado por ação explícita no diálogo **Servidor**.

## Módulos (`src/rss_reader/`)

| Módulo | Responsabilidade | Dependências externas |
|---|---|---|
| `errors.py` | Hierarquia `RssError` com mensagens pt-BR: `ValidationError`, `DuplicateFeedError`, `FetchError`, `InvalidFeedError`, `AuthError`, `ServerError`. | — |
| `models.py` | Dataclasses `Feed`, `Article`, `ParsedFeed`, `ParsedArticle`, `RefreshReport`; funções puras de normalização de URL, links/imagens seguros, limpeza de resumo, formatação de data ISO UTC e filtro sem acentos. | stdlib |
| `parser.py` | `parse_feed(bytes)` com `feedparser`: valida versão do feed, extrai GUID (id/link/título), título, link, resumo limpo, data (published/updated), categorias sem duplicatas e primeira imagem HTTPS (enclosure, `media:content`, `media:thumbnail`). | `feedparser` |
| `fetcher.py` | `HttpFetcher.fetch(url)`: resolução DNS com bloqueio de IPs privados/loopback/link-local/reservados/multicast/unspecified; GET em streaming; redirects manuais (301/302/303/307/308) com máximo 3 e revalidação por salto; timeout 10 s; limite 4 MiB; recusa content-types binários; mapeia erros `httpx` para `FetchError`. | `httpx`, `ipaddress`, `socket` |
| `storage.py` | `Storage`: SQLite com `PRAGMA foreign_keys=ON`, lock `RLock`, migrações aditivas versionadas por `PRAGMA user_version` (v1: feeds/articles/app_settings; v2: categories/image_url; v3: starred), CRUD de fontes e artigos, `upsert_article` (insere novo retornando `True`, atualiza existente retornando `False` sem mexer em `read`/`starred`), `set_starred`, filtros de não lidos/favoritos, contadores de não lidos e `app_settings`. | `sqlite3` stdlib |
| `local_backend.py` | Protocolos `FeedFetcher` e `ReaderBackend`; `LocalBackend` (inclui `set_starred` e `list_articles(..., starred_only=...)`); funções puras `format_refresh_message` e `format_mark_all_message` para mensagens de status. | — |
| `freshrss_client.py` | `validate_server_url` (HTTPS obrigatório fora de loopback, canonicaliza `.../api/greader.php`), `FreshRssClient` com login lazy via `ClientLogin`, token de escrita em cache, `_send` com mapeamento de erros (401/403→`AuthError`, 3xx e outros status→`ServerError`, timeout/HTTPError→`FetchError`), parsing de itens do servidor (`parse_server_item`, categorias, tags `read`/`starred`, imagem HTTPS, links, timestamps) e operações `list_subscriptions`, `fetch_articles`, `quickadd`, `unsubscribe`, `edit_tag`, `edit_starred`, `mark_all_read`, `close`. | `httpx` |
| `freshrss_backend.py` | Protocolo `FreshRssApi`; `FreshRssBackend` implementa `ReaderBackend` com cache em memória; `refresh` preserva o cache se a chamada falhar; `add_feed` normaliza URL, recusa duplicata, chama `quickadd`, atualiza e exige a fonte na lista; `remove_feed`, `set_read`, `set_starred` (via `dataclasses.replace`), `list_articles` com filtros de não lidos/favoritos e `mark_all_read` (stream `feed/<id>` ou `user/-/state/com.google/reading-list`, timestamp em nanossegundos com clock injetável). | — |
| `app.py` | `RssApp`: monta a página Flet, mantém estado de seleção/busca/filtros (`_unread_only`, `_starred_only`)/status/modo, renderiza layout desktop (3 painéis) ou compacto, estrelas na lista/detalhe, diálogo do servidor, tema claro/escuro persistido em `app_settings` (`theme_mode`) e abertura de links (`UrlLauncher` ou callback injetado); `build_default_storage`, `main(page)` e `run()`. | `flet` |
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

- **Estado:** `_mode` (`local`/`server`), `_backend`, `_selected_feed_id`, `_selected_article_id`, `_query`, `_unread_only`, `_starred_only`, `_status`, `_compact`, `_compact_view` (`feeds`/`articles`/`detail`).
- **Responsividade:** `COMPACT_BREAKPOINT = 760`. `page.width is None` é tratado como desktop. `page.on_resize` recalcula o modo compacto; mudanças de layout preservam a seleção e voltam o fluxo compacto para `feeds`.
- **Controles persistentes:** campo/botão de adicionar, busca, checkboxes "Somente não lidos" e "Somente favoritos", listas de fontes/artigos/detalhe com estrela por artigo, botões de atualizar/marcar tudo/servidor, botão de tema e selo de modo. `_render()` atualiza os controles e recria a árvore raiz.
- **Favoritos:** a estrela na lista (`trailing`) e o botão no detalhe chamam `_on_toggle_starred`; o status exibe "Artigo adicionado aos favoritos."/"Artigo removido dos favoritos." e erros do backend viram status sem alterar o estado. O detalhe mostra "Favorito" quando aplicável.
- **Tema:** `mount()` lê `theme_mode` de `app_settings` (`"dark"` → escuro; ausente/inválido → claro), define o ícone correspondente e `_on_toggle_theme` persiste `"dark"`/`"light"` antes de atualizar a página.
- **Compacto:** `Feeds` → clique numa fonte abre `Artigos`; clique num artigo abre `Leitura`; botões "Voltar às fontes"/"Voltar aos artigos".
- **Diálogo do servidor:** campos URL/usuário/senha (senha com `password=True` e vazia ao abrir), botões **Usar modo local**, **Cancelar** e **Conectar**. Ao conectar: cria cliente pela fábrica, monta `FreshRssBackend`, chama `connect()`; em erro fecha o cliente pendente e mostra a mensagem no diálogo; em sucesso fecha o cliente anterior (se houver), salva apenas `server_url` e `server_username`, fecha o diálogo e atualiza. Ao voltar ao modo local: fecha o cliente, restaura o backend local, limpa seleção e recarrega. O estado do modo servidor não é restaurado automaticamente na abertura do app.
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

Chaves de `app_settings` usadas pela UI: `server_url` (canonical `.../api/greader.php`), `server_username` e `theme_mode` (`"dark"` ou `"light"`).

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
- **Tema persistente:** a preferência claro/escuro fica em `app_settings` (`theme_mode`) e é restaurada no `mount()`; não envolve segredos nem sincronização remota.
- **Senha só em memória:** requisito de segurança; a UI nunca persiste nem registra a senha.
- **Fetcher conservador:** bloqueio de rede privada, redirects manuais e limites protegem contra SSRF e respostas abusivas no modo local.
- **Sem host Flutter nos testes:** `RssApp` recebe uma página compatível e é testado chamando handlers reais e inspecionando propriedades visíveis dos controles.

## Limitações conhecidas

- Sem atualização automática/periódica; sem OPML; sem edição de pastas/labels na UI; sem FTS5; sem leitura do conteúdo completo do artigo; sem reconexão automática ao modo servidor.
- A UI não foi aberta em janela Flutter real neste ambiente; os SVGs do README são ilustrações autorais do layout com dados fictícios, não capturas de tela.
- Sem validação real de operações de escrita no FreshRSS (`quickadd`, `unsubscribe`, `edit-tag`, `mark-all-as-read`); a validação real de 24/12/2026 foi somente leitura (login, token, 23 assinaturas e artigos), e as escritas usam testes com mocks.
- Sem builds mobile/web gerados.
- O bloqueio de rede privada não cobre DNS rebinding (o hostname é re-resolvido pelo `httpx` ao conectar).
- O modo servidor exige que a instância seja alcançável pela máquina (HTTPS/Tailscale ou túnel); não há verificação de certificado customizada além do padrão do `httpx`.
