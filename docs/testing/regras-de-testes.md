# Regra obrigatória de testes — Leitor RSS

Adaptada de `docs/testing/regra-obrigatoria-de-testes.md` e `docs/PROJECT_RULES.md` do projeto irmão SOAA para este repositório Python/Flet. Vale para todo código novo ou alterado em `src/rss_reader/`.

## Meta

Manter **100% de cobertura de statements, branches, functions e lines em todo o código de produção** (`src/rss_reader/`), sem exclusões, e validar o comportamento visível de cada funcionalidade.

O gate padrão é o próprio `uv run pytest`, configurado em `pyproject.toml` com:

```
--cov=rss_reader --cov-branch --cov-report=term-missing --cov-fail-under=100
```

`coverage.py` não separa a métrica de funções no relatório de terminal; com 0 statements e 0 branches descobertos (0 linhas faltando), todas as linhas e funções executáveis estão cobertas. O relatório deve ser lido junto do resumo de testes.

## Ciclo obrigatório antes de implementar (TDD)

1. **Critério de aceite observável:** descreva o comportamento esperado em termos do que o usuário vê ou do contrato retornado.
2. **Red:** escreva primeiro o teste que executa a ação real (ou chama o contrato) e confirme que falha pelo motivo esperado — não por erro de sintaxe/import inesperado quando o módulo já existe. Para UI Flet, os testes chamam os handlers reais (`on_click`, `on_submit`, `on_change`) e verificam a árvore renderizada.
3. **Green:** implemente o mínimo para passar, sem remover ou enfraquecer asserções.
4. **Refactor/verificação:** rode o foco e depois a suíte completa com cobertura; revise ramos descobertos, regressões e documentação.

Se a correção vier de relato de bug, reproduza-o primeiro em teste de regressão contemplando a mensagem/estado visível esperado.

Integrações externas (HTTP de feeds, API FreshRSS) são testadas primeiro **sem rede real**, com `httpx.MockTransport` e clientes/fetchers falsos, cobrindo contrato, erros e efeitos visíveis. Testes mockados não provam que a credencial/instalação real funciona; a validação real deve ser registrada separadamente e declarada como pendente quando não executada (é o caso da autenticação FreshRSS real neste projeto).

## Casos exigidos para cada controle novo ou alterado

1. **Interação:** digitar, selecionar, clicar, submeter, redimensionar, cancelar, reconectar como o usuário faria.
2. **Resultado visual:** verificar texto de status, contador de não lidos, seleção, título/subtítulo do artigo, presença/ausência de botões e imagens, troca de painéis, diálogo aberto/fechado.
3. **Integração:** verificar argumentos enviados ao backend/fábrica/URL e atualização da tela após sucesso.
4. **Falha:** simular rejeição, resposta vazia/inválida, erro HTTP, timeout, autenticação recusada; verificar mensagem útil, estado consistente e possibilidade de continuar.
5. **Limites e ramos:** entradas vazias/inválidas, duplicata, URL com credenciais/porta inválida, redirecionamentos (incluindo excesso e redirecionamento inválido), resposta acima do limite de bytes, content-type bloqueado, listas vazias, seleção removida, reconexão e modo local sem cliente.
6. **Persistência/segurança:** verificar que só `server_url` e `server_username` (e a preferência não sensível `theme_mode`) são gravados, que a senha não existe no SQLite (checagem de bytes do arquivo) e que migrações preservam dados e estados existentes.

Não basta testar que o componente renderiza, que um botão existe ou que um handler foi chamado. Os testes de UI deste projeto usam `FakePage` (`tests/test_app.py`) porque `flet.testing` exige host Flutter indisponível; `FakePage` registra diálogos, tarefas e permitem inspecionar os controles e propriedades visíveis.

## Tipos de teste no projeto

- **Lógica pura:** `tests/test_models.py` (normalização, links/imagens, resumo, data, filtro sem acentos, filtro de favoritos combinado com não lidos/busca), `tests/test_parser.py` (RSS/Atom/mídia/entradas inválidas), `tests/test_local_backend.py` (mensagens de status, favoritos e orquestração), `tests/test_opml.py` (exportação agrupada/escapada, roundtrip, outlines aninhados/case/namespaces/duplicatas, limites de tamanho, DOCTYPE/ENTITY, XML/URL inválidos e mensagens de importação/exportação).
- **Persistência:** `tests/test_storage.py` com SQLite em diretório temporário (`tmp_path`): criação do zero (v3), migração v1→v3 e v2→v3 preservando dados/categorias/imagem/leitura, constraints, CRUD, favoritos, contadores, filtros e configurações.
- **Rede:** `tests/test_fetcher.py` com `httpx.MockTransport` e resolver injetável: sucesso, streaming, limite de bytes, timeout, erros HTTP, redirects e bloqueio de hosts privados.
- **Contrato do servidor:** `tests/test_freshrss_client.py` e `tests/test_freshrss_backend.py` com `MockTransport`/cliente falso: login, token, cada endpoint, tag `starred`, mapeamento de erros, parsing de itens, cache, adicionar/remover/marcar lido/favoritar/marcar tudo, filtros e preservação de estado em falha.
- **UI/integração de tela:** `tests/test_app.py` com `FakePage`, `FakeFetcher`, `FakeServerClient` e `ClientFactory`: fluxos completos desktop e compacto, barra superior com ações rotuladas/ícones, selo de modo na barra de status, sidebar/cartões/leitor, largura lógica/DPR e breakpoint 900, resize, busca/filtros, adicionar/remover, **fontes sugeridas (catálogo opt-in, sem chamadas antes do clique, adição local/servidor, *Já adicionada*, erro de rede/duplicidade e fechamento)**, **sidebar agrupada por tema com não lidos por grupo, recolhimento persistido em `collapsed_categories` (incluindo valores inválidos) e *Recolher tudo*/*Expandir tudo***, **OPML em Configurações (campo de caminho, exportação/roundtrip, importação com sucessos e erros parciais, arquivo vazio/inválido/ilegível, caminho vazio, erros de escrita e backend servidor via `quickadd`)**, refresh, lidos, favoritos (cartão/detalhe/erro), servidor (Configurações, sucesso, validação, autenticação, reconexão, troca para local), tema escuro padrão com persistência/restauração/valor inválido, abrir link e persistência sem senha.
- **Catálogo local:** `tests/test_suggestions.py` valida `SuggestedFeed`/`SUGGESTED_FEEDS` (260 fontes em 26 temas, mínimo de 10 por tema, URLs normalizadas por `normalize_feed_url`, títulos/descrições preenchidos, sem duplicatas e hosts distintos por tema) e `categorize_feed` (catálogo → palavras-chave → `Outras fontes`).
- **Entrypoints:** `tests/test_entrypoints.py`: `run`, `python -m rss_reader`, `main(page)` e `build_default_storage` com `LEITOR_RSS_DB` e `~/.leitor_rss/rss.sqlite`.

## Política de cobertura

- O gate global deste repositório é 100% e **não** deve ser reduzido.
- Não usar `pragma: no cover`, não adicionar `exclude_lines` no `pyproject.toml` e não excluir código ativo só para elevar o número. O antigo `exclude_lines` para `if __name__ == "__main__"` foi removido; `__main__.py` é coberto por teste que importa/recarrega o módulo com `ft.run` substituído.
- Código descoberto: se for produção ativo, adicionar teste de comportamento; se inalcançável/obsoleto, remover/refatorar e testar o substituto.
- Recursos ainda não implementados não devem aparecer como botões que aparentam funcionar (ver limitações no README).

## Checklist de pronto para merge

- [ ] Requisito/critério de aceite descrito antes da implementação.
- [ ] Teste criado antes do código e visto falhando (Red) pelo motivo esperado.
- [ ] Cada controle novo/alterado tem teste de interação e efeito visível.
- [ ] Caminho feliz, validação e falhas relevantes cobertos.
- [ ] Integrações verificam contrato, argumentos e atualização da tela.
- [ ] Senhas/segredos não aparecem em código, testes, docs nem SQLite.
- [ ] `uv run pytest` passa com 100% (sem redução de thresholds/exclusões).
- [ ] Documentação e registro TDD atualizados, incluindo limitações e o que não foi validado no ambiente real.
- [ ] Nenhum artefato gerado (`.venv`, `.coverage`, caches) foi adicionado ao Git.

## Registro de mudanças

| Data | Requisito/cobertura | Testes | Verificação |
|---|---|---|---|
| 24/12/2026 | Núcleo local-first e modo servidor: modelos, erros, parser, fetcher seguro, storage/migrações, LocalBackend, cliente e backend FreshRSS | `test_models.py`, `test_parser.py`, `test_fetcher.py`, `test_storage.py`, `test_local_backend.py`, `test_freshrss_client.py`, `test_freshrss_backend.py` | 163 testes passando; 100% statements/branches no núcleo. Timestamps do teste do cliente corrigidos (epoch 1766577600 = 24/12/2025 UTC) e casos de borda adicionados (categorias não-string, enclosure não-dict, `canonical` não-lista, `origin` sem `streamId`, `mark_all_read` etc.). |
| 24/12/2026 | UI Flet responsiva (desktop 3 painéis e compacto), busca/filtro, ações de leitura, diálogo FreshRSS, tema, abrir link e entrypoints | `test_app.py` (13), `test_entrypoints.py` (4) | Red confirmado (`ModuleNotFoundError: rss_reader.app`) antes de `app.py`. Após implementação, 4 falhas de teste corrigidas (assinatura de botão em `has_text` → `find_button`; títulos com prefixo colidindo na busca "Item A"/"Item A2"; `quickadd_error` do fake não resetado; dupla execução no reload de `__main__`). Resultado: **182 testes, 100% (1068 statements, 306 branches, 0 faltando)**. |
| 24/12/2026 | Validação real somente leitura do modo servidor (fora da suíte automatizada) | script temporário fora do repositório, removido após a execução; nenhuma credencial gravada | Túnel SSH local → `http://127.0.0.1:18080/api/greader.php`: `login_ok=True`, `token_ok=True`, **23 assinaturas**, **100 artigos** (limite padrão `max_items=100`), `refresh()` com 0 erros; diálogo **Servidor** do app conectou com `FreshRssClient` real, fechou o diálogo, mostrou selo de servidor e status de atualização; senha ausente dos bytes do SQLite. Nenhuma escrita foi feita no servidor remoto. |
| 24/12/2026 | Favoritos (estrelas) nos modos local/FreshRSS, filtro "Somente favoritos", migração SQLite v3 e persistência do tema entre sessões | `test_models.py`, `test_storage.py`, `test_local_backend.py`, `test_freshrss_client.py`, `test_freshrss_backend.py`, `test_app.py`, `test_entrypoints.py` | Red confirmado com 25 falhas esperadas (campo `starred`, schema ainda v2, `set_starred`/`edit_starred`, checkbox e `theme_mode` ausentes); após implementação, foco e suíte completa verdes. Resultado: **187 testes, 100% (1115 statements, 316 branches, 0 faltando)**. SVGs ilustrativos `ui-desktop.svg`/`ui-mobile.svg` validados como XML e renderizados em Chrome headless; dados fictícios. |
| 25/12/2026 | Redesenho da interface (shell escuro, topbar com ações rotuladas, selo na barra de status, sidebar com `FilledButton`/FONTES, cartões e leitor), tema escuro padrão, largura lógica/DPR e breakpoint 900 | `test_app.py` (21) e demais suítes | Red confirmado com 7 falhas de UI esperadas antes do ajuste visual; 21 testes de UI e suíte completa verdes. Resultado: **191 testes, 100% (1257 statements, 334 branches, 0 faltando)**. Capturas reais da janela Flet 1.1.5 no Windows (tema escuro, tema claro e compacto 480×860) salvas em `docs/assets/` com banco demo temporário; SVGs antigos declarados como ilustrações antigas. |
| 25/12/2026 | Catálogo opt-in de fontes sugeridas (*Descobrir fontes*): 19 fontes em 14 áreas, adição só após clique via backend local/FreshRSS, *Já adicionada*, erros no diálogo e fechamento sem assinatura | `test_suggestions.py` (2), `test_app.py` (6 novos; 27 de UI) e demais suítes | Red confirmado por `ModuleNotFoundError: rss_reader.suggestions` (módulo novo); após criar só o catálogo, os 6 testes de UI falharam por `botão 'Descobrir fontes': encontrados 0`. Resultado: **199 testes, 100% (1301 statements, 338 branches, 0 faltando)**. Captura real do diálogo em janela Flet 1.1.5 (1280×720, tema escuro) em `docs/assets/captura-fontes-sugeridas.png`; URLs não reverificadas por HTTP neste ciclo. |
| 25/12/2026 | Catálogo ampliado para 260 fontes em 26 temas (10 por tema, hosts distintos) e agrupamento automático da sidebar por tema via catálogo/palavras-chave/`Outras fontes`, com grupos recolhíveis por clique | `test_suggestions.py` (5), `test_app.py` (31, incluindo o teste de agrupamento/recolhimento) e demais suítes | Red confirmado por `assert 60 == 260`, `ImportError: FALLBACK_CATEGORY` e ausência dos cabeçalhos de tema na sidebar. Feeds novos sondados por HTTP + `feedparser` fora da suíte; resultado: **206 testes, 100% (1361 statements, 354 branches, 0 faltando)**. Janela Flet 1.1.5 reaberta com o banco local exibiu `AVIAÇÃO` com 3 fontes; estado recolhido não é persistido. |
| 25/12/2026 | Recolhimento persistido em `app_settings` (`collapsed_categories`), não lidos por tema no cabeçalho do grupo e botão *Recolher tudo*/*Expandir tudo* | `test_app.py` (3 novos; 34 no total) e demais suítes | Red confirmado pela ausência do contador `category:Aviação`, da persistência em `collapsed_categories` e do botão *Recolher tudo*. Após implementação, testes novos verdes e suíte completa: **209 testes, 100% (1390 statements, 362 branches, 0 faltando)**. Testes do diálogo de 260 sugestões otimizados para coletar a árvore uma vez sem reduzir asserções. Janela real precisa ser reaberta após o ciclo para validação visual. |
| 26/12/2026 | Importação/exportação OPML 2.0 em Configurações → Fontes (OPML), com agrupamento por tema, normalização/deduplicação, limites de segurança e backend local/FreshRSS | `test_opml.py` (7), `test_app.py` (4 novos; 38 de UI) e demais suítes | Red confirmado por `ModuleNotFoundError: rss_reader.opml` e ausência do campo `Arquivo OPML` na UI. Após implementação, suíte completa: **220 testes, 100% (1542 statements, 410 branches, 0 faltando)**, sem dependência/migração nova; `quickadd` no modo servidor validado apenas com fake. |

## Matriz de cobertura - 26/12/2026 (importação/exportação OPML)

Comando: `uv run pytest` (gate padrão).

| Arquivo | Statements | Branches | Faltando | Cobertura |
|---|---:|---:|---:|---:|
| `src/rss_reader/__init__.py` | 1 | 0 | 0 | 100% |
| `src/rss_reader/__main__.py` | 2 | 0 | 0 | 100% |
| `src/rss_reader/app.py` | 601 | 104 | 0 | 100% |
| `src/rss_reader/errors.py` | 8 | 0 | 0 | 100% |
| `src/rss_reader/fetcher.py` | 87 | 22 | 0 | 100% |
| `src/rss_reader/freshrss_backend.py` | 87 | 24 | 0 | 100% |
| `src/rss_reader/freshrss_client.py` | 238 | 110 | 0 | 100% |
| `src/rss_reader/local_backend.py` | 85 | 24 | 0 | 100% |
| `src/rss_reader/models.py` | 127 | 42 | 0 | 100% |
| `src/rss_reader/opml.py` | 86 | 36 | 0 | 100% |
| `src/rss_reader/parser.py` | 43 | 24 | 0 | 100% |
| `src/rss_reader/storage.py` | 120 | 18 | 0 | 100% |
| `src/rss_reader/suggestions.py` | 31 | 6 | 0 | 100% |
| `src/rss_reader/ui_theme.py` | 26 | 0 | 0 | 100% |
| **Total** | **1542** | **410** | **0** | **100%** |

Suíte completa: **220 testes passando**, exit code 0.

## Matriz de cobertura - 25/12/2026 (recolhimento persistido, não lidos por tema e recolher/expandir tudo)

Comando: `uv run pytest` (gate padrão).

| Arquivo | Statements | Branches | Faltando | Cobertura |
|---|---:|---:|---:|---:|
| `src/rss_reader/__init__.py` | 1 | 0 | 0 | 100% |
| `src/rss_reader/__main__.py` | 2 | 0 | 0 | 100% |
| `src/rss_reader/app.py` | 535 | 92 | 0 | 100% |
| `src/rss_reader/errors.py` | 8 | 0 | 0 | 100% |
| `src/rss_reader/fetcher.py` | 87 | 22 | 0 | 100% |
| `src/rss_reader/freshrss_backend.py` | 87 | 24 | 0 | 100% |
| `src/rss_reader/freshrss_client.py` | 238 | 110 | 0 | 100% |
| `src/rss_reader/local_backend.py` | 85 | 24 | 0 | 100% |
| `src/rss_reader/models.py` | 127 | 42 | 0 | 100% |
| `src/rss_reader/parser.py` | 43 | 24 | 0 | 100% |
| `src/rss_reader/storage.py` | 120 | 18 | 0 | 100% |
| `src/rss_reader/suggestions.py` | 31 | 6 | 0 | 100% |
| `src/rss_reader/ui_theme.py` | 26 | 0 | 0 | 100% |
| **Total** | **1390** | **362** | **0** | **100%** |

Suíte completa: **209 testes passando**, exit code 0.

## Matriz de cobertura - 25/12/2026 (catálogo 260/26 temas e sidebar agrupada)

Comando: `uv run pytest` (gate padrão).

| Arquivo | Statements | Branches | Faltando | Cobertura |
|---|---:|---:|---:|---:|
| `src/rss_reader/__init__.py` | 1 | 0 | 0 | 100% |
| `src/rss_reader/__main__.py` | 2 | 0 | 0 | 100% |
| `src/rss_reader/app.py` | 506 | 84 | 0 | 100% |
| `src/rss_reader/errors.py` | 8 | 0 | 0 | 100% |
| `src/rss_reader/fetcher.py` | 87 | 22 | 0 | 100% |
| `src/rss_reader/freshrss_backend.py` | 87 | 24 | 0 | 100% |
| `src/rss_reader/freshrss_client.py` | 238 | 110 | 0 | 100% |
| `src/rss_reader/local_backend.py` | 85 | 24 | 0 | 100% |
| `src/rss_reader/models.py` | 127 | 42 | 0 | 100% |
| `src/rss_reader/parser.py` | 43 | 24 | 0 | 100% |
| `src/rss_reader/storage.py` | 120 | 18 | 0 | 100% |
| `src/rss_reader/suggestions.py` | 31 | 6 | 0 | 100% |
| `src/rss_reader/ui_theme.py` | 26 | 0 | 0 | 100% |
| **Total** | **1361** | **354** | **0** | **100%** |

Suíte completa: **206 testes passando**, exit code 0.

## Matriz de cobertura — 25/12/2026 (redesenho da interface)

Comando: `uv run pytest` (gate padrão).

| Arquivo | Statements | Branches | Faltando | Cobertura |
|---|---:|---:|---:|---:|
| `src/rss_reader/__init__.py` | 1 | 0 | 0 | 100% |
| `src/rss_reader/__main__.py` | 2 | 0 | 0 | 100% |
| `src/rss_reader/app.py` | 433 | 70 | 0 | 100% |
| `src/rss_reader/errors.py` | 8 | 0 | 0 | 100% |
| `src/rss_reader/fetcher.py` | 87 | 22 | 0 | 100% |
| `src/rss_reader/freshrss_backend.py` | 87 | 24 | 0 | 100% |
| `src/rss_reader/freshrss_client.py` | 238 | 110 | 0 | 100% |
| `src/rss_reader/local_backend.py` | 85 | 24 | 0 | 100% |
| `src/rss_reader/models.py` | 127 | 42 | 0 | 100% |
| `src/rss_reader/parser.py` | 43 | 24 | 0 | 100% |
| `src/rss_reader/storage.py` | 120 | 18 | 0 | 100% |
| `src/rss_reader/ui_theme.py` | 26 | 0 | 0 | 100% |
| **Total** | **1257** | **334** | **0** | **100%** |

Suíte completa: **191 testes passando**, exit code 0.

## Matriz de cobertura — 24/12/2026

Comando: `uv run pytest` (gate padrão).

| Arquivo | Statements | Branches | Faltando | Cobertura |
|---|---:|---:|---:|---:|
| `src/rss_reader/__init__.py` | 1 | 0 | 0 | 100% |
| `src/rss_reader/__main__.py` | 2 | 0 | 0 | 100% |
| `src/rss_reader/app.py` | 317 | 52 | 0 | 100% |
| `src/rss_reader/errors.py` | 8 | 0 | 0 | 100% |
| `src/rss_reader/fetcher.py` | 87 | 22 | 0 | 100% |
| `src/rss_reader/freshrss_backend.py` | 87 | 24 | 0 | 100% |
| `src/rss_reader/freshrss_client.py` | 238 | 110 | 0 | 100% |
| `src/rss_reader/local_backend.py` | 85 | 24 | 0 | 100% |
| `src/rss_reader/models.py` | 127 | 42 | 0 | 100% |
| `src/rss_reader/parser.py` | 43 | 24 | 0 | 100% |
| `src/rss_reader/storage.py` | 120 | 18 | 0 | 100% |
| **Total** | **1115** | **316** | **0** | **100%** |

Suíte completa: **187 testes passando**, exit code 0.
