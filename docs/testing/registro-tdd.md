# Registro TDD — Leitor RSS

Histórico dos ciclos Red → Green → Refactor seguidos no desenvolvimento. Ciclos 1–3 em 24/12/2026; ciclos 4–7 em 25/12/2026; ciclo 8 em 26/12/2026.

## Preparação

- Ambiente criado com `uv sync --python 3.13`: Flet 1.1.5, feedparser 6.0.14, httpx 0.29.0, pytest 9.2.0, pytest-cov 7.1.0; pacote instalável em modo editável (`src/rss_reader`).
- `pyproject.toml` configurado com `--cov=rss_reader --cov-branch --cov-report=term-missing --cov-fail-under=100`, `branch = true` e `source = ["rss_reader"]`.
- APIs do Flet 1.1.5 inspecionadas antes dos testes de UI: `FilledButton`/`OutlinedButton`/`TextButton` usam `content` (string ou controle) e não `text`; `page.show_dialog`/`pop_dialog`, `page.run_task`, `page.on_resize` com `PageResizeEvent(width, height)`; `ft.UrlLauncher().launch_url` é coroutine; `page.width` pode ser `None`.

## Ciclo 1 — Núcleo (local-first + FreshRSS)

Ordem adotada: testes primeiro por módulo, depois implementação e iteração de cobertura.

1. `errors.py` e `models.py`: testes de validação/normalização de URL, links/imagens seguros, limpeza de resumo, formatação de data e filtro sem acentos → implementação.
2. `parser.py`: fixtures de RSS, Atom e mídia em `tests/conftest.py`; casos de feeds inválidos, entradas sem GUID, categorias duplicadas e imagens HTTP rejeitadas → implementação com `feedparser`.
3. `fetcher.py`: `MockTransport` + resolver injetável para sucesso, streaming, limite de bytes, timeout, erros HTTP/URL, redirecionamentos (incluindo excesso, ausência de `Location` e salto para host privado/inválido) e bloqueio de IPs privados/loopback/link-local/reservados/multicast → implementação.
4. `storage.py`: SQLite temporário para schema v1/v2, migração preservando dados, unicidade `(feed_id, guid)`, `upsert_article` sem sobrescrever `read`, contadores, settings e fechamento → implementação.
5. `local_backend.py`: contrato, mensagens de status (vazio, sucesso com 0/1/N novos, parcial, falha, marcar tudo 0/1/N) e fluxos com fetcher falso → implementação.
6. `freshrss_client.py` e `freshrss_backend.py`: testes com `httpx.MockTransport`/cliente falso para validação de URL (HTTPS, loopback, credenciais, porta), login lazy, token de escrita em cache, erros 401/403/3xx/HTTP/timeout/conexão, parsing de itens e cada endpoint, além de cache, refresh com preservação de estado em erro, quickadd, unsubscribe, edit-tag e mark-all-as-read com clock injetado → implementação.

### Ajustes observados no ciclo 1

- O teste do cliente esperava `2026-12-24` para o epoch `1766577600`; o valor correto é `2025-12-24T12:00:00+00:00`. Expectativas corrigidas e casos de borda acrescentados (categorias não-string, `canonical` não-lista, `enclosure` não-dict, `origin` sem `streamId`, item sem `read`, etc.).
- No teste de `add_feed` do backend, o artigo inicial usava id `"a1"` implícito e o id esperado na lista era outro; alinhado para `article("a1")` e `article("n1", "feed/9", ...)`.
- Substituído `client: object` por um `Protocol` `FreshRssApi`, removendo `# type: ignore[attr-defined]`.

Resultado ao final do ciclo 1: **163 testes passando**, 100% de statements e branches em todos os módulos do núcleo.

## Ciclo 2 — UI Flet e entrypoints

### Red

- Criados `tests/test_app.py` e `tests/test_entrypoints.py` antes de `app.py`/`__main__.py`.
- Execução confirmou `ModuleNotFoundError: No module named 'rss_reader.app'` (Red real pela ausência da funcionalidade).

### Green

- Implementados `src/rss_reader/app.py` (`RssApp`, layout desktop/compacto, handlers, diálogo do servidor, `build_default_storage`, `main`, `run`) e `src/rss_reader/__main__.py`.
- `pyproject.toml`: script `leitor-rss = "rss_reader.app:run"` e remoção do `exclude_lines` de `__main__` para não excluir código ativo.

### Refactor/correções após a primeira execução

A primeira rodada teve 15 testes passando e 4 falhas, todas em expectativas dos testes, não em comportamento da UI:

1. `has_text(view, "Marcar como não lido")` só olhava `ft.Text`; botões usam `content`. Trocado para `find_button(view, "Marcar como não lido")`.
2. No teste compacto de filtro de não lidos, `"Item A"` era substring de `"Item A2"`. Títulos renomeados para `"Primeiro artigo"`/`"Segundo artigo"`.
3. No teste de reconexão, o fake `quickadd_error` permanecia setado após o caso de erro de assinatura; adicionado reset para `None` antes do caso de sucesso.
4. `test_python_m_entrypoint_invokes_run` importava e recarregava `rss_reader.__main__`, executando `ft.run` duas vezes. Ajustado para afirmar após o import, limpar as chamadas e afirmar após o `reload`.

### Resultado final

```
182 passed
TOTAL 1068 statements, 306 branches, 0 missing — 100%
Required test coverage of 100% reached. Total coverage: 100.00%
```

Exit code 0 (conferido via `cmd /c "uv run pytest -q 2>nul & echo EXIT=%ERRORLEVEL%"` no PowerShell, porque o PowerShell trata avisos do `uv` em stderr como erro apesar do sucesso). O aviso `CoverageWarning: Module rss_reader was previously imported, but not measured` é emitido quando o módulo já foi importado por um teste antes da instrumentação e não altera o resultado — a cobertura medida cobre todos os arquivos.

## Ciclo 3 — Favoritos, tema persistente e SVGs da interface

### Red

- Adicionados primeiro testes de comportamento observável em `test_models.py`, `test_storage.py`, `test_local_backend.py`, `test_freshrss_client.py`, `test_freshrss_backend.py`, `test_app.py` e `test_entrypoints.py`.
- Execução focada falhou por 25 motivos esperados: `Article` sem campo `starred`, banco ainda em `user_version = 2`, `Storage`/`LocalBackend`/`FreshRssBackend` sem `set_starred`, `FreshRssClient` sem `edit_starred`, checkbox "Somente favoritos" ausente e `theme_mode` não gravado/restaurado.
- Casos registrados: filtro de favoritos combinado com não lidos e busca; migração v2→v3 preservando categorias/imagem/leitura e idempotência ao reabrir; `upsert_article` preservando `starred`; `edit_starred` enviando `a`/`r` com `user/-/state/com.google/starred` e reutilizando o token de escrita; parsing da tag `starred`; cache do backend servidor e erro remoto preservando estado; estrela na lista e no detalhe com status e textos visíveis; erro de favorito no servidor; filtros combinados na UI; tema restaurado entre instâncias e valor inválido caindo em claro.

### Green

- `models.py`: `Article.starred: bool = False` e `filter_articles(..., starred_only=False)`.
- `storage.py`: migração aditiva v3 (`ALTER TABLE articles ADD COLUMN starred ... DEFAULT 0`), leitura de `starred` em `_ARTICLE_SELECT`, `set_starred` e filtro `starred_only` em `list_articles`; `upsert_article` mantém a estrela existente.
- `local_backend.py`/`freshrss_backend.py`: contrato `ReaderBackend` ganhou `set_starred` e `list_articles(..., starred_only=False)`; backend FreshRSS usa `edit_starred` e só altera o cache após sucesso; `freshrss_client.py` ganhou `STARRED_TAG`, `edit_starred` (helper `_edit_tag` compartilhado com `edit_tag`) e parsing da tag nas categorias.
- `app.py`: checkbox "Somente favoritos", estrela em cada `ListTile` e botão no detalhe, status "Artigo adicionado aos favoritos."/"Artigo removido dos favoritos.", mensagem "Favorito" no detalhe, `theme_mode` lido no `mount()` e gravado em `_on_toggle_theme`.

### Refactor/verificação

- Nenhum `pragma: no cover`, exclusão ou redução de threshold; ramos novos exercitados pelos testes de interação/erro.
- Suíte completa: **187 testes passando**, **100% de cobertura (1115 statements, 316 branches, 0 faltando)**.
- Documentação visual: criados `docs/assets/ui-desktop.svg` e `docs/assets/ui-mobile.svg` como ilustrações autorais com dados fictícios (não capturas reais), validados como XML e renderizados em Chrome headless para conferência visual; README ganhou a seção **Interface** com as duas imagens.

## Ciclo 4 — Redesenho da interface (shell escuro, três painéis e compacto)

### Red

- Novo shell desktop inspirado na imagem de referência: barra superior com marca, busca preenchida, ações rotuladas **Atualizar** (`TextButton`) e **Configurações** (`TextButton`), selo de modo movido para a barra de status, sidebar com **Adicionar fonte** como `FilledButton` e seção **FONTES** em maiúsculas, cartões e leitor com mais contraste.
- `tests/test_app.py` atualizado primeiro para o comportamento observável: 7 testes falharam (Red) pelos motivos esperados — ausência de `TextButton` "Atualizar"/"Configurações", `FilledButton` "Adicionar fonte", texto "FONTES", selo fora da topbar e ícones no compacto.
- Também foram escritos testes de largura lógica/DPR, breakpoint 900 px, leitor limitado a 720 px, `page.width is None` e `width` explícito do container raiz.

### Green

- Criado `src/rss_reader/ui_theme.py` com `Palette` (incluindo `button`), `DARK_PALETTE`, `LIGHT_PALETTE`, `palette_for`, `SIDEBAR_WIDTH = 230`, `ARTICLE_LIST_WIDTH = 320` e `READING_MAX_WIDTH = 720`.
- `src/rss_reader/app.py` reescrito para o shell escuro: topbar desktop/compacta, selo de modo na barra de status, sidebar com contadores/remoção e `FilledButton`, cartões com ponto de lido/não lido, estrela, imagem HTTPS opcional, leitor com ações em ícones, kicker de temas/fonte, título, metadados, estado, temas, imagem e resumo, além dos diálogos **Adicionar fonte** e **Configurações** (Aparência + FreshRSS).
- Tema escuro passou a ser o padrão; `"light"` restaura o tema claro e valores ausentes/inválidos caem no escuro.
- Largura física do Flet 1.1.5 convertida para pixels lógicos com `page.media.device_pixel_ratio`; `COMPACT_BREAKPOINT` alterado de 760 para 900 para evitar leitor estreito demais em desktop pequeno. Container raiz recebe `width` explícito e `_on_resize` sempre re-renderiza.
- Recursos fictícios da referência (tradução, "Ler depois", pastas temáticas, parágrafos inventados e descoberta de fontes) **não** foram implementados nem exibidos como se existissem.

### Verificação e validação visual

- Suíte completa: **191 testes passando** (21 de UI), **100% de cobertura — 1257 statements, 334 branches, 0 faltando**.
- Janela real Flet 1.1.5 validada no Windows em 25/12/2026 com banco SQLite temporário de demonstração (3 fontes, 7 artigos, sem credenciais): capturas reais em tema escuro (1280×720), tema claro (1280×720) e layout compacto (480×860) em `docs/assets/captura-desktop-escuro.png`, `captura-desktop-claro.png` e `captura-compacto-escuro.png`.
- Os SVGs antigos `ui-desktop.svg`/`ui-mobile.svg` permanecem no repositório como ilustrações antigas, explicitamente identificadas no README como não sendo capturas reais.

## Ciclo 5 — Fontes sugeridas (catálogo opt-in)

### Red

- Critério de aceite observável: botão *Descobrir fontes* na sidebar abre o diálogo *Fontes sugeridas* com 19 fontes (categoria, título, descrição, URL e ação *Adicionar*); abrir não chama o backend nem a rede; clicar em *Adicionar* chama `backend.add_feed` com a URL correta, atualiza status/sidebar/contadores e troca a ação para *Já adicionada*; fontes já cadastradas aparecem como *Já adicionada*; erros de rede e duplicidade ficam visíveis no diálogo; *Fechar* descarta sem assinar.
- Primeiro foram escritos `tests/test_suggestions.py` (2 testes do catálogo) e 6 testes em `tests/test_app.py`; a execução inicial falhou por `ModuleNotFoundError: rss_reader.suggestions` (módulo novo ausente).
- Depois de criar apenas o catálogo estático, `tests/test_suggestions.py` ficou verde e os 6 testes de UI falharam pelo motivo esperado: `botão 'Descobrir fontes': encontrados 0`.

### Green

- Criado `src/rss_reader/suggestions.py` com `SuggestedFeed` (frozen dataclass) e `SUGGESTED_FEEDS` (19 fontes em 14 categorias), sem dependências externas, rede ou persistência.
- `src/rss_reader/app.py` ganhou o botão contornado *Descobrir fontes* na sidebar e o diálogo *Fontes sugeridas*: lista rolável, estado *Já adicionada* desabilitado derivado de `backend.list_feeds()`, adição somente no clique via `backend.add_feed(suggestion.url)` (funciona com `LocalBackend` e `FreshRssBackend`), mensagens de sucesso/erro no diálogo e reconstrução da lista após sucesso ou falha. O schema SQLite permaneceu v3, sem migração nem configuração nova.

### Verificação

- Suíte completa: **199 testes passando** (27 de UI + 2 do catálogo), **100% de cobertura — 1301 statements, 338 branches, 0 faltando**.
- Diálogo *Fontes sugeridas* aberto em janela real Flet 1.1.5 no Windows (1280×720, tema escuro) por launcher temporário fora do repositório com banco demo temporário; captura real salva em `docs/assets/captura-fontes-sugeridas.png`.
- As URLs do catálogo não foram reverificadas por HTTP neste ciclo; a validação em modo servidor usa `FakeServerClient.quickadd` (incluindo erro), sem escrita em FreshRSS real.

## Ciclo 6 - Catálogo 260 fontes/26 temas e agrupamento automático da sidebar

### Red

- Critério de aceite observável do catálogo: `SUGGESTED_FEEDS` com 260 fontes em 26 temas (Economia, Empresas, Saúde, Meio Ambiente, Direito, Esportes, Cultura e Internacional entre os novos), mínimo de 10 por tema, títulos/URLs únicos, URLs normalizadas, hosts distintos dentro de cada tema e temas ordenados.
- Critério de aceite observável do agrupamento: `categorize_feed(title, url)` prioriza a URL normalizada no catálogo, depois palavras-chave sem acento em título+URL e por fim `Outras fontes`; a seção FONTES da sidebar mostra um cabeçalho clicável `nav:category:<Tema>` por tema (com seta e contagem), oculta os feeds do grupo recolhido e volta a mostrá-los ao clicar de novo, sem refetch.
- `tests/test_suggestions.py` atualizado primeiro para 260/26/10 e para `categorize_feed`; a execução falhou por `assert 60 == 260` (catálogo ainda com 60 fontes) e depois por `ImportError: cannot import name 'FALLBACK_CATEGORY'` (função de categorização ainda ausente).
- `tests/test_app.py::test_sidebar_groups_feeds_automatically_by_topic_and_collapses_with_click` escrito antes da UI e falhou por não encontrar os cabeçalhos `AVIAÇÃO`, `CIÊNCIA`, `ECONOMIA` e `OUTRAS FONTES` na árvore renderizada (sidebar ainda plana).

### Green

- `suggestions.py`: catálogo ampliado para 260 fontes em 26 temas (10 por tema) e adicionados `FALLBACK_CATEGORY`, `_CATEGORY_BY_URL`, `_CATEGORY_KEYWORDS` e `categorize_feed(title, url)`. Feeds novos validados por HTTP + `feedparser` durante a curadoria; candidatos com falha descartados e feeds legados do usuário preservados.
- `app.py`: `_collapsed_categories` (estado de sessão), agrupamento de `self._feeds` via `categorize_feed`, ordenação alfabética com `Outras fontes` ao final, cabeçalho clicável `nav:category:<Tema>` com seta/contagem e `_toggle_category(category)` chamando apenas `_render()`. O diálogo *Fontes sugeridas* já agrupava os cartões por categoria e passou a exibir os 26 temas.
- Nenhuma migração SQLite, dependência, persistência nova ou exclusão de cobertura foi adicionada.

### Verificação

- Foco: `tests/test_suggestions.py` (5 testes) e `tests/test_app.py::test_sidebar_groups_feeds_automatically_by_topic_and_collapses_with_click` verdes.
- Suíte completa: **206 testes passando**, **100% de cobertura - 1361 statements, 354 branches, 0 faltando**, sem `pragma: no cover` nem redução de thresholds.
- Janela real Flet 1.1.5 reaberta no Windows em 25/12/2026 com o banco local do usuário: a sidebar exibiu o grupo `AVIAÇÃO` com seta, contagem 3 e as fontes AERO Magazine, Aeroflap e Cavok Brasil; nenhuma credencial ou segredo foi exibida.
- Validação HTTP dos 200 feeds novos foi feita por scripts temporários fora do repositório; não há revalidação automática na suíte.

## Ciclo 7 - Recolhimento persistido, não lidos por tema e recolher/expandir tudo

### Red

- Critérios de aceite observáveis:
  - cada cabeçalho de tema na sidebar exibe o total de não lidos do grupo em `data="count:category:<Tema>"` (soma dos contadores das fontes do grupo), em vez da quantidade de fontes;
  - recolher/expandir um grupo persiste a lista de temas recolhidos em `app_settings` (`collapsed_categories`, JSON) e a restaura em um novo `mount()`;
  - valores ausentes, JSON inválido, não-lista ou itens não-string são ignorados (apenas strings válidas recolhem o grupo);
  - quando há fontes, o cabeçalho da seção FONTES mostra *Recolher tudo* (recolhe todos os temas atuais) ou *Expandir tudo* (quando todos já estão recolhidos), alternando o rótulo conforme o estado; sem fontes, nenhum dos dois aparece; a ação também persiste e re-renderiza.
- `tests/test_app.py::test_sidebar_collapsed_categories_persist_and_show_group_unread_totals`, `::test_sidebar_collapsed_categories_ignores_invalid_saved_settings` e `::test_sidebar_collapse_all_and_expand_all_categories` foram escritos antes da UI e falharam pelos motivos esperados: contador `category:Aviação` ausente, persistência não aplicada e botão *Recolher tudo* ausente.

### Green

- `app.py`: `import json` e `COLLAPSED_CATEGORIES_KEY = "collapsed_categories"`; `_load_collapsed_categories()` lê e valida o JSON de `app_settings` (usado em `mount()`); `_persist_collapsed_categories()` grava a lista ordenada em JSON; `_toggle_category()` persiste antes de `_render()`; `_toggle_all_categories()` recolhe todos os temas atuais se não estiverem todos recolhidos, senão expande, persiste e re-renderiza.
- Cabeçalho de cada grupo passa a mostrar `sum(self._counts.get(feed.id, 0) for feed in feeds)` em `data=f"count:category:{category}"`; o cabeçalho de FONTES vira `ft.Row` com `ft.TextButton` `data="nav:toggle-all-categories"`, rótulo *Expandir tudo* se todos os temas estão recolhidos ou *Recolher tudo* caso contrário, exibido apenas quando `self._feeds` não está vazio.
- Nenhuma migração SQLite, dependência ou exclusão de cobertura foi adicionada; a persistência usa a tabela `app_settings` existente.
- Testes com o catálogo de 260 sugestões foram otimizados para coletar a árvore uma vez (`all_texts`/`suggestion_actions`) em vez de repetir `walk` dentro de loops, mantendo as mesmas asserções de interação e efeito visível.

### Verificação

- Foco: os três testes novos e os testes de agrupamento/recolhimento da sidebar verdes; `tests/test_app.py` completo com 34 testes verde rapidamente.
- Suíte completa: **209 testes passando**, **100% de cobertura - 1390 statements, 362 branches, 0 faltando**, sem `pragma: no cover` nem redução de thresholds.

## Ciclo 8 - Importação e exportação OPML 2.0

### Red

- Critérios de aceite observáveis:
  - `export_opml(feeds)` gera OPML 2.0 em UTF-8, agrupa fontes por `categorize_feed` (`Outras fontes` por último), escapa títulos/URLs, inclui `htmlUrl` só quando `safe_link` aceita e faz roundtrip por `parse_opml`;
  - `parse_opml(data)` aceita OPML 1.0/2.0 com tags/atributos case-insensitive, namespaces e outlines aninhados, ignora pastas sem `xmlUrl`, normaliza/deduplica URLs em ordem e rejeita arquivo acima de `OPML_MAX_BYTES`, `<!DOCTYPE`/`<!ENTITY`, XML malformado, raiz sem `opml`, ausência de `body` e `xmlUrl` inválido com `ValidationError` em pt-BR;
  - Configurações → Fontes (OPML) tem campo `Arquivo OPML` (padrão `~/leitor_rss.opml`, aceita `~`), *Importar OPML* e *Exportar OPML* com feedback no diálogo e status global; exportar grava as fontes do backend ativo; importar chama `add_feed` por fonte, soma sucessos, relata erros por URL e mantém o diálogo aberto; caminho vazio/ilegível/gravação inválida têm mensagens próprias; funciona com backend local e servidor (`quickadd`).
- Escritos primeiro `tests/test_opml.py` (7 testes) e 4 testes em `tests/test_app.py`. A execução falhou por `ModuleNotFoundError: No module named 'rss_reader.opml'` e a UI falhou com `AssertionError: campo 'Arquivo OPML': encontrados 0` (Red real pela ausência das funcionalidades).

### Green

- Criado `src/rss_reader/opml.py` usando apenas `xml.etree.ElementTree` da stdlib: `OpmlEntry`, `OPML_MAX_BYTES`, `export_opml`, `parse_opml` e `format_opml_export_message`/`format_opml_import_message`.
- `src/rss_reader/app.py`: diálogo Configurações com `Container(480×280)` e coluna rolável; seção Fontes (OPML) entre Aparência e Servidor FreshRSS, handlers `opml_path`, `export_opml_file` e `import_opml_file` com validação de caminho, leitura/escrita, backend ativo, erros por fonte, feedback colorido no diálogo e status global. A altura foi ajustada de 560 para 280 após a validação em janela real (1280×720 físicos, DPR 1,25), para que a barra de ações (Usar modo local/Cancelar/Conectar) fique visível dentro da janela; o restante do conteúdo rola no diálogo.
- Nenhuma dependência, migração SQLite ou configuração persistida foi adicionada.

### Verificação

- Foco verde nos 7 testes de OPML e nos 4 testes de UI de OPML; suíte completa: **220 testes passando** (38 de UI, 7 de OPML), **100% de cobertura — 1542 statements, 410 branches, 0 faltando**, sem `pragma: no cover` nem redução de thresholds.
- Janela real Flet 1.1.5 reaberta no Windows em 26/12/2026 (1280×720 físicos) com launcher temporário fora do repositório e cópia temporária do SQLite local: o diálogo **Configurações** exibiu Aparência, Fontes (OPML) com campo `Arquivo OPML` preenchido (`C:\Users\luizf\leitor_rss.opml`), botões *Importar OPML*/*Exportar OPML* e a barra de ações visível; nenhum dado do banco real do usuário foi alterado e nenhuma credencial foi exibida.

## O que os testes de UI cobrem

- **Desktop:** título da página, tema escuro padrão, selo "Modo local (sem servidor)" na barra de status, status "Pronto.", topbar sem o selo, `TextButton` "Atualizar"/"Configurações", `FilledButton` "Adicionar fonte", seção "FONTES", três painéis, estado vazio, contadores e ausência de botões de voltar.
- **Largura e responsividade:** largura física convertida por DPR, `width` explícito da raiz, leitor limitado a 720 px, `page.width=None` tratado como desktop, breakpoint 900 px lógicos, redimensionamento preservando ou alternando o layout.
- **Adicionar fonte:** URL inválida mantém o valor digitado e mostra erro; sucesso limpa o campo, cria a fonte, mostra status, contador e artigo; duplicata e erro de rede exibem mensagem.
- **Fontes sugeridas:** catálogo válido/normalizado (260 fontes, 26 temas, 10 por tema, títulos/URLs únicos, hosts distintos por tema, descrições preenchidas); diálogo lista todos os cartões agrupados por tema sem chamar rede/backend antes do clique; *Adicionar* chama o backend com a URL exata, atualiza status/sidebar/contadores, marca *Já adicionada* e mantém as demais disponíveis; fonte pré-cadastrada aparece como *Já adicionada*; erro de rede e duplicidade aparecem no diálogo e a lista é reconstruída; *Fechar* descarta sem assinar; funciona no compacto e no modo servidor via `quickadd`, incluindo erro remoto.
- **Agrupamento da sidebar:** fontes do catálogo e externas são agrupadas automaticamente por tema via URL normalizada/palavras-chave/fallback; cabeçalhos aparecem uma vez, ordenados com `Outras fontes` ao final, e o clique recolhe/expande o grupo alternando a seta e ocultando ou exibindo os feeds. O cabeçalho mostra o total de não lidos do tema (`count:category:<Tema>`), o estado recolhido é persistido em `collapsed_categories` e restaurado em nova sessão, valores inválidos são ignorados e *Recolher tudo*/*Expandir tudo* alterna todos os temas (persistindo e alternando o rótulo), sem aparecer quando não há fontes.
- **OPML:** exportação pela UI grava arquivo que faz roundtrip por `parse_opml`, valida caminho vazio e pasta inexistente/sem permissão, mantém diálogo aberto e mostra status no diálogo e na barra; importação adiciona fontes válidas em ordem, deduplica URLs, relata falhas parciais/`RssError` com cor de perigo, lê OPML vazio como mensagem neutra, rejeita malformado/ilegível/caminho vazio e recarrega sidebar/status; no modo servidor exporta `list_subscriptions` e importa via `quickadd` com `FakeServerClient`.
- **Seleção e detalhe:** clicar em fonte filtra artigos e marca seleção; clicar em artigo mostra título, fonte/data, temas, resumo, imagem HTTPS, botões de lido e abrir link; alternar lido/não lido atualiza status, subtítulos e contadores; artigo sem extras mostra "Sem temas"/"Sem resumo." e esconde link/imagem.
- **Busca e filtros:** busca sem acentos em título/resumo/fonte/temas; "Somente não lidos" contextual em Favoritos e fonte; visão Favoritos; estado vazio.
- **Favoritos:** estrela na lista e no detalhe alternam favorito, atualizam status, ícones, tooltip, texto "Favorito" e filtro; erro do servidor mantém estado e mostra mensagem; backend servidor recebe `edit_starred`.
- **Refresh:** sem fontes, sucesso (0/1/2 novos), parcial com erros e falha total.
- **Marcar tudo como lido:** escopo por fonte selecionada e total, mensagem para 0/1/N.
- **Remover fonte:** removida selecionada ou não selecionada, preserva seleção, limpa artigos.
- **Compacto:** barra superior com ícones "Atualizar"/"Configurações", navegação fontes → artigos → detalhe e botões de voltar; resize alterna layouts preservando estado; filtro no modo compacto.
- **Tema:** diálogo Configurações com Aparência, alterna claro/escuro, atualiza rótulo/ícone, persiste `theme_mode` no SQLite e restaura entre sessões; ausente/inválido cai no escuro.
- **Servidor:** diálogo com campos e senha oculta/vazia; conexão bem-sucedida chama a fábrica com URL/usuário/senha, autentica, atualiza dados, persiste apenas `server_url` canonical e `server_username`, fecha o diálogo, não grava a senha (checagem dos bytes do SQLite); reabertura preenche URL/usuário e mantém senha vazia; cancelar mantém estado; validação e erro de autenticação mantêm modo local e fecham o cliente pendente; erros de operação no servidor preservam dados; reconexão fecha o cliente anterior; voltar ao modo local fecha o cliente e restaura fontes locais (inclusive quando já está local).
- **Abrir link:** callback injetado e caminho padrão chamando `page.run_task(ft.UrlLauncher().launch_url, url)`.
- **Entrypoints:** `run()` chama `ft.run(main)`, `python -m` executa o módulo, `main(page)` monta o app com storage padrão e `build_default_storage` respeita `LEITOR_RSS_DB` e o caminho padrão `~/.leitor_rss/rss.sqlite`.

## Limitações da validação

- A validação automatizada da UI continua sendo pela árvore Flet com `FakePage` (sem host Flutter), porque `flet.testing` exige Flutter indisponível neste ambiente. Em 25/12/2026 a janela real Flet 1.1.5 foi aberta manualmente no Windows (1280×720 e 480×860 no compacto) e capturada, incluindo o diálogo *Fontes sugeridas* pelo launcher temporário; isso valida renderização desktop, não builds web/mobile nem jornada E2E automatizada na janela. Os SVGs antigos do README são ilustrações antigas com dados fictícios e não capturas reais.
- O catálogo de fontes sugeridas é estático (260 fontes em 26 temas) e suas URLs não foram reverificadas por HTTP na suíte; a validação HTTP pontual de 25/12/2026 cobriu os feeds novos, mas feeds legados mantidos para compatibilidade (Yahoo Finance, Hoje no Mundo Militar) não responderam. O agrupamento da sidebar não tem pastas manuais editáveis nem renomeação; o estado recolhido por tema é persistido apenas como preferência local em `app_settings` (`collapsed_categories`) e restaurado em nova sessão. A adição/erro no modo servidor foi validada apenas com `FakeServerClient`, sem escrita real no FreshRSS.
- **OPML:** a importação no modo servidor (`quickadd`) e a exportação via `list_subscriptions` usam apenas `FakeServerClient`/`MockTransport`; não houve escrita real em FreshRSS. A importação é sequencial, refaz o fetch de cada feed (sem preservar pastas/títulos do arquivo) e o campo de caminho é textual, sem seletor nativo de arquivos.
- `flet-desktop==1.1.5` foi instalado só no `.venv` via `uv pip install` (não está no `pyproject.toml`); um `uv sync` pode removê-lo.

## Validação real somente leitura — 24/12/2026

- **Ambiente:** servidor FreshRSS do usuário acessado por túnel SSH local (`127.0.0.1:18080` → `127.0.0.1:8080` no servidor), com `FreshRssClient`/`FreshRssBackend` reais e `http://127.0.0.1:18080/api/greader.php` (HTTP permitido em loopback).
- **Cuidados:** a senha de API foi passada apenas por variável de ambiente para um script temporário fora do repositório, que foi removido ao final; nenhuma senha/token foi impresso ou gravado em arquivo, SQLite, doc ou log. Nenhuma operação de escrita foi chamada.
- **Resultados observados:**
  - `login_ok=True`, `token_ok=True` (GET do token de escrita, sem alteração de dados);
  - `list_subscriptions()` → **23 assinaturas**;
  - `fetch_articles()` → **100 artigos** (limite padrão `max_items=100`);
  - `FreshRssBackend.refresh()` → 23 fontes, 100 artigos no cache, 0 erros;
  - fluxo do diálogo **Servidor** no `RssApp` com o cliente real: conectou, fechou o diálogo, exibiu **Servidor FreshRSS** e a mensagem de atualização; `server_url` e `server_username` persistidos, `server_password=None` e bytes da senha ausentes do SQLite.
- **Não validado em ambiente real:** `quickadd`, `unsubscribe`, `edit-tag` e `mark-all-as-read` (escrita). Continuam cobertos por `httpx.MockTransport` e cliente falso.
- **Observação:** o retorno de 100 artigos atingiu o limite padrão de `fetch_articles(max_items=100)`; não foi feita paginação nem tentativa de buscar mais itens além desse limite.
