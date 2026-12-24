# Registro TDD — Leitor RSS

Histórico dos ciclos Red → Green → Refactor seguidos no desenvolvimento. Datas em 24/12/2026.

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

## O que os testes de UI cobrem

- **Desktop:** título da página, tema claro, selo de modo local, status "Pronto.", três painéis, estado vazio, botões principais, ausência de botões de voltar.
- **Adicionar fonte:** URL inválida mantém o valor digitado e mostra erro; sucesso limpa o campo, cria a fonte, mostra status, contador e artigo; duplicata e erro de rede exibem mensagem.
- **Seleção e detalhe:** clicar em fonte filtra artigos e marca seleção; clicar em artigo mostra título, fonte/data, temas, resumo, imagem HTTPS, botões de lido e abrir link; alternar lido/não lido atualiza status, subtítulos e contadores; artigo sem extras mostra "Sem temas"/"Sem resumo." e esconde link/imagem.
- **Busca e filtro:** busca sem acentos em título/resumo, filtro "Somente não lidos", estado vazio.
- **Refresh:** sem fontes, sucesso (0/1/2 novos), parcial com erros e falha total.
- **Marcar tudo como lido:** escopo por fonte selecionada e total, mensagem para 0/1/N.
- **Remover fonte:** removida selecionada ou não selecionada, preserva seleção, limpa artigos.
- **Compacto:** navegação fontes → artigos → detalhe e voltar; resize alterna layouts preservando estado; filtro no modo compacto.
- **Tema:** alterna claro/escuro e ícone.
- **Servidor:** diálogo com campos e senha oculta/vazia; conexão bem-sucedida chama a fábrica com URL/usuário/senha, autentica, atualiza dados, persiste apenas `server_url` canonical e `server_username`, fecha o diálogo, não grava a senha (checagem dos bytes do SQLite); reabertura preenche URL/usuário e mantém senha vazia; cancelar mantém estado; validação e erro de autenticação mantêm modo local e fecham o cliente pendente; erros de operação no servidor preservam dados; reconexão fecha o cliente anterior; voltar ao modo local fecha o cliente e restaura fontes locais (inclusive quando já está local).
- **Abrir link:** callback injetado e caminho padrão chamando `page.run_task(ft.UrlLauncher().launch_url, url)`.
- **Entrypoints:** `run()` chama `ft.run(main)`, `python -m` executa o módulo, `main(page)` monta o app com storage padrão e `build_default_storage` respeita `LEITOR_RSS_DB` e o caminho padrão `~/.leitor_rss/rss.sqlite`.

## Limitações da validação

- A UI não foi aberta em janela real neste ambiente; a validação é pela árvore Flet com `FakePage` (sem host Flutter). Um smoke manual em desktop e mobile é recomendado antes de release.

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
