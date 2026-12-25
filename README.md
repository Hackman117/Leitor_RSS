# Leitor RSS

Leitor RSS/Atom **local-first** em Python 3.13 com interface [Flet](https://flet.dev) (Material 3) para **desktop, mobile e web**. Funciona sem servidor, assinando feeds diretamente em SQLite local, e também pode conectar a uma instância **FreshRSS** existente pela API Google Reader compatível.

## Funcionalidades

- **Modo local (sem servidor):** cadastra feeds RSS 2.0/Atom por URL, baixa via HTTP, faz parsing com `feedparser` e guarda fontes, artigos, categorias, favoritos e estado de leitura em SQLite local.
- **Modo servidor (FreshRSS):** conecta em uma instância FreshRSS, lista assinaturas e artigos do stream de leitura, assina/remove fontes, marca artigos como lidos/não lidos, adiciona/remove favoritos e marca tudo como lido — sempre por ação explícita do usuário.
- **Interface responsiva:** em telas largas (≥ 760 px lógicos) mostra três painéis — *Fontes*, *Artigos* e *Leitura*. Em telas compactas (mobile) navega em fluxo: fontes → artigos → detalhe, com botões de voltar. Redimensionar a janela alterna os layouts.
- **Leitura e favoritos:** busca sem distinção de acentos em título, resumo, fonte e temas; filtros "Somente não lidos" e "Somente favoritos" (combináveis); contadores de não lidos por fonte e total; estrela em cada artigo e no detalhe; marcar/desmarcar lido; marcar tudo como lido (total ou por fonte); remover fonte; abrir o link do artigo no navegador; imagem de capa (somente HTTPS); tema claro/escuro **persistido entre sessões**.
- **Status legível:** mensagens em pt-BR para sucesso, atualização parcial (com erros por fonte) e falha, sempre sem expor detalhes internos ou segredos.
- **Segurança:** bloqueia fontes em endereços privados/loopback/link-local/reservados/multicast; revalida cada salto de redirecionamento (máximo 3); aplica timeout de 10 s e limite de 4 MiB por resposta; recusa tipos de conteúdo binários; valida URLs de links e imagens; a senha de API do FreshRSS fica **somente em memória** e nunca é gravada em SQLite, logs ou documentação.

## Interface

As imagens abaixo são **ilustrações SVG com dados fictícios**, fiéis ao layout e aos textos produzidos pelo app — **não são capturas de tela reais** (a UI não foi aberta em janela Flutter neste ambiente).

**Desktop (tema claro):** três painéis (*Fontes*, *Artigos* e *Leitura*), filtros de não lidos/favoritos, estrela nos artigos e ações de leitura.

![Interface desktop do Leitor RSS](docs/assets/ui-desktop.svg)

**Mobile (layout compacto):** fluxo *Fontes* → *Artigos*, com o botão "Voltar às fontes" e os mesmos filtros e favoritos.

<p align="center">
  <img src="docs/assets/ui-mobile.svg" alt="Interface compacta do Leitor RSS em duas telas: Fontes e Artigos" width="620">
</p>

Os arquivos vetoriais ficam em [`docs/assets/ui-desktop.svg`](docs/assets/ui-desktop.svg) e [`docs/assets/ui-mobile.svg`](docs/assets/ui-mobile.svg).

## Requisitos

- Python 3.13 e [uv](https://docs.astral.sh/uv/).
- Para gerar builds mobile (APK/IPA) ou web: Flutter/Android SDK/Xcode conforme o alvo, instalados à parte e compatíveis com o Flet CLI 1.1.5.

## Instalação e execução

```powershell
uv sync --python 3.13
uv run leitor-rss
```

Alternativa equivalente:

```powershell
uv run python -m rss_reader
```

Na primeira execução, o app abre em **modo local** com o banco padrão. Para usar outro caminho de banco, defina `LEITOR_RSS_DB` antes de iniciar:

```powershell
$env:LEITOR_RSS_DB = "D:\dados\rss.sqlite"; uv run leitor-rss
```

### Desktop, web e mobile

- **Desktop (Windows, Linux, macOS):** `uv run leitor-rss` (Flet executa como app nativo desktop).
- **Web:** o mesmo código Flet pode ser empacotado/servido para navegador pelo Flet CLI; não validado automaticamente nesta máquina.
- **Mobile (Android/iOS):** o código é um app Flet único, com layout compacto testado. O empacotamento usa o Flet CLI, por exemplo `uv run flet build apk --module-name rss_reader.app`; esse build **não foi gerado nem validado** neste ambiente porque exige Flutter e Android SDK.

## Modos de uso

### Modo local (padrão)

1. Digite a URL de um feed RSS/Atom (ex.: `https://exemplo.com/rss.xml`) no campo **URL do feed** e clique em **Adicionar**.
2. O app baixa o feed, valida o conteúdo, cria a fonte e importa os artigos.
3. Selecione uma fonte (ou **Todas as fontes**) e um artigo para ler; use **Marcar como lido**, **Adicionar aos favoritos**/**Remover dos favoritos**, **Abrir link**, **Marcar tudo como lido**, **Remover** e **Atualizar**.
4. Use os filtros **Somente não lidos** e **Somente favoritos** (podem ser combinados) e a busca para refinar a lista. A estrela na lista ou no detalhe alterna o favorito.
5. **Atualizar** busca novamente todas as fontes cadastradas e informa o que mudou; erros por fonte não interrompem as demais.

Os dados ficam no SQLite local. Nenhum servidor é necessário.

### Modo servidor (FreshRSS)

1. No FreshRSS, habilite o acesso por API no seu perfil e gere a **senha de API** específica (não é a senha web nem a senha SSH do servidor). Veja a [documentação de acesso mobile/API do FreshRSS](https://freshrss.github.io/FreshRSS/en/users/06_Mobile_access.html).
2. No app, clique em **Servidor**, informe:
   - **URL do servidor:** ex.: `https://freshrss.exemplo.com` ou a URL completa `https://freshrss.exemplo.com/api/greader.php` (o app acrescenta `/api/greader.php` se faltar);
   - **Usuário:** o usuário do FreshRSS;
   - **Senha de API:** usada apenas para autenticar e mantida em memória.
3. Clique em **Conectar**. O app autentica (`/accounts/ClientLogin`), valida a conexão, carrega assinaturas e artigos e passa a exibir o selo **Servidor FreshRSS**.
4. As ações de assinatura, remoção, leitura e favoritos são enviadas ao servidor. Ao terminar, use **Usar modo local** no diálogo **Servidor** para voltar ao modo local — o cliente HTTP do servidor é fechado e a senha sai da memória.

Regras do modo servidor:

- A URL do servidor precisa ser **HTTPS**; `http://` só é aceito em `localhost`, `127.0.0.1` e `::1`. Sem Tailscale/túnel permanente, é possível abrir um túnel SSH local (ex.: redirecionando uma porta local para a porta do FreshRSS no servidor) e conectar em `http://127.0.0.1:<porta>/api/greader.php`.
- Apenas `server_url` (canonical `.../api/greader.php`) e `server_username` são persistidos no SQLite, na tabela `app_settings`. A senha nunca é salva: ao reabrir o diálogo, o campo de senha aparece vazio.
- Ao conectar, o app preenche a lista a partir do servidor. Adicionar uma fonte usa `subscription/quickadd` e exige que ela apareça na lista de assinaturas; remover usa `subscription/edit` (`ac=unsubscribe`); marcar/desmarcar usa `edit-tag` com a tag `.../read`; adicionar/remover favorito usa `edit-tag` com a tag `.../starred`; marcar tudo como lido usa `mark-all-as-read` com timestamp em nanossegundos.
- O tema escolhido (`light`/`dark`) é salvo em `app_settings` (`theme_mode`) e restaurado ao abrir o app; valores ausentes ou inválidos voltam ao tema claro.

## Persistência e migrações

- Caminho padrão: `~/.leitor_rss/rss.sqlite` (ou `LEITOR_RSS_DB`).
- Esquema atual: `PRAGMA user_version = 3`.
- Migrações são **aditivas e versionadas** em `storage.py`:
  - v1: tabelas `feeds`, `articles` (com `UNIQUE(feed_id, guid)` e `read` restrito a 0/1) e `app_settings`.
  - v2: colunas `categories` (JSON) e `image_url` em `articles`, preservando dados existentes.
  - v3: coluna `starred` (0/1, padrão 0) em `articles`, preservando dados e o estado de leitura existente.
- A conexão usa `PRAGMA foreign_keys = ON` e um lock próprio (`RLock`) para uso seguro entre threads.

## Segurança e limites

| Área | Regra implementada |
|---|---|
| URL de feed/servidor | Somente `http(s)`, sem credenciais embutidas, sem caracteres de controle; porta validada; fragmento removido. |
| Rede local (SSRF) | O `HttpFetcher` resolve o host e recusa IPs privados, loopback, link-local, reservados, multicast ou não especificados. |
| Redirecionamentos | Seguidos manualmente, no máximo 3; cada salto é revalidado (URL e host público). |
| Resposta HTTP | Timeout de 10 s; limite de 4 MiB por corpo; status fora de 2xx vira erro legível; `application/pdf`, `application/octet-stream`, `application/zip`, `image/*`, `audio/*` e `video/*` são recusados. |
| Conteúdo do feed | `feedparser` com validação de versão; títulos/resumos passam por limpeza de HTML, decodificação de entidades, colapso de espaços e limite de tamanho (200 para título, 320 para resumo). |
| Links e imagens | Links de artigos/fontes só são aceitos em `http(s)` sem credenciais; imagens só em `https`. |
| Senha do FreshRSS | Mantida apenas em memória; nunca persistida nem incluída em mensagens de erro; testes verificam que os bytes do SQLite não contêm a senha. |
| Erros | Falhas de rede, HTTP, autenticação, validação e servidor têm mensagens próprias em pt-BR; redirecionamentos inesperados no servidor são recusados; `3xx` não é seguido automaticamente no cliente FreshRSS. |

Limitações conhecidas:

- O bloqueio de rede privada depende da resolução DNS no momento da busca (proteção contra DNS rebinding não é tratada; o cliente HTTP reconecta pelo hostname).
- A validação de host do fetcher não se aplica ao modo servidor, que precisa alcançar a instância FreshRSS configurada pelo usuário (inclusive na LAN/Tailscale); a exigência é HTTPS fora de loopback.
- Não há refresh automático em segundo plano; a atualização é manual.

## Arquitetura

```
src/rss_reader/
  app.py               UI Flet (RssApp), layout desktop/compacto, diálogo do servidor, entrypoints
  __main__.py          execução via `python -m rss_reader`
  models.py            dataclasses de domínio + normalização/filtro/formatação puros
  errors.py            hierarquia RssError (erros de domínio exibíveis)
  parser.py            parsing RSS/Atom com feedparser -> ParsedFeed
  fetcher.py           busca HTTP segura com limites e bloqueio de rede privada
  storage.py           SQLite local-first com migrações versionadas
  local_backend.py     contrato ReaderBackend + LocalBackend + mensagens de status
  freshrss_client.py   cliente HTTP da API Google Reader compatível do FreshRSS
  freshrss_backend.py  adapta o cliente FreshRSS ao contrato ReaderBackend
```

- Ambos os modos implementam o mesmo contrato `ReaderBackend` (`list_feeds`, `unread_counts`, `list_articles(..., starred_only=...)`, `refresh`, `add_feed`, `remove_feed`, `set_read`, `set_starred`, `mark_all_read`). Os IDs de domínio são `str`: UUIDs locais ou IDs nativos do FreshRSS (`feed/...`, `tag:google.com,...`).
- A UI depende só do contrato e de fábricas injetáveis (`client_factory`, `open_url`), o que permite testar interações sem host Flutter, sem rede e sem credenciais reais.
- O modo servidor mantém um cache em memória espelhando a API; `refresh()` atualiza assinaturas e artigos e preserva o estado anterior se a chamada falhar.

Mais detalhes em [`docs/arquitetura.md`](docs/arquitetura.md) e [`docs/adr/001-pesquisa-open-source-e-stack.md`](docs/adr/001-pesquisa-open-source-e-stack.md).

## Testes e cobertura

```powershell
uv run pytest
```

O `pyproject.toml` já configura `pytest-cov` com branch coverage e **falha abaixo de 100%**. Resultado mais recente (24/12/2026):

- **187 testes passando**;
- **100% statements (1115/1115), branches (316/316), functions e lines** em todos os módulos de `src/rss_reader` — sem exclusões nem `pragma: no cover`;
- testes de UI exercitam cliques/submissões nos handlers reais e verificam o efeito visível na árvore Flet, incluindo favoritos, filtros combinados, tema persistente, layout compacto, redimensionamento, erros, limites e persistência sem senha.

As regras seguidas e o registro dos ciclos TDD estão em [`docs/testing/regras-de-testes.md`](docs/testing/regras-de-testes.md) e [`docs/testing/registro-tdd.md`](docs/testing/registro-tdd.md).

## Pesquisa open source e licenças

Seguindo a regra dos projetos irmãos (`docs/PROJECT_RULES.md:45` do SOAA), a escolha de bibliotecas e referências foi registrada na ADR [`docs/adr/001-pesquisa-open-source-e-stack.md`](docs/adr/001-pesquisa-open-source-e-stack.md). Resumo:

- **Adotado:** Flet 1.1.5 (Apache-2.0), `feedparser` 6.0.14 (BSD-2-Clause), `httpx` 0.29.0 (BSD-3-Clause), `sqlite3` da stdlib; `pytest` (MIT) e `pytest-cov` (MIT) em desenvolvimento.
- **Integrado por contrato HTTP, sem copiar código:** FreshRSS (AGPL-3.0) pela API Google Reader compatível.
- **Referências de produto/engenharia (sem código copiado):** Ultra RSS Reader (MIT), Turbo Reader (MIT), Fluent Reader (BSD-3-Clause), Newsboat (MIT), Vienna RSS (Apache-2.0), entre outras avaliadas e rejeitadas com justificativa na ADR.

Nenhum código de terceiros foi copiado para este repositório.

## Limitações e próximos passos

- **Integração real com FreshRSS (somente leitura) validada em 24/12/2026:** por túnel SSH local e sem persistir credenciais, o cliente real autenticou (`ClientLogin`), obteve o token de escrita, listou **23 assinaturas** e buscou artigos (`fetch_articles` retornou 100 itens, limite padrão da chamada), com 0 erros no `refresh()`. O diálogo **Servidor** do app conectou com o cliente real, exibiu o selo **Servidor FreshRSS**, fechou o diálogo e gravou apenas `server_url`/`server_username` no SQLite (senha ausente do arquivo). As operações de **escrita** no servidor real (`quickadd`, `unsubscribe`, `edit-tag`, `mark-all-as-read`) **não** foram executadas para não alterar dados remotos; essas continuam cobertas apenas por `httpx.MockTransport` e cliente falso.
- **Credenciais:** a senha de API usada nessa validação não está neste repositório nem em arquivos/documentação; o app mantém a senha apenas em memória.
- **Builds mobile/web não gerados**: o código é Flet único e o layout compacto está coberto por testes de interação, mas o empacotamento depende de Flutter/Android SDK/Xcode nesta máquina.
- Recursos ainda não implementados: atualização automática periódica, importação/exportação OPML, pastas/labels editáveis na UI, busca full-text offline (FTS5) e leitura do conteúdo completo do artigo.
- A UI não foi aberta em janela Flutter real nesta máquina; os SVGs do README são ilustrações autorais do layout com dados fictícios, não capturas de tela. O tema claro/escuro é persistido em `app_settings` (`theme_mode`), mas o modo servidor (URL/usuário) não é reconectado automaticamente ao abrir o app.

## Documentação

- [`AGENTS.md`](AGENTS.md) — regras para agentes e contribuidores.
- [`docs/arquitetura.md`](docs/arquitetura.md) — módulos, contratos, fluxos e esquema SQLite.
- [`docs/adr/001-pesquisa-open-source-e-stack.md`](docs/adr/001-pesquisa-open-source-e-stack.md) — pesquisa open source, licenças, adotados/adaptados/rejeitados.
- [`docs/testing/regras-de-testes.md`](docs/testing/regras-de-testes.md) — regra obrigatória de testes adaptada ao projeto.
- [`docs/testing/registro-tdd.md`](docs/testing/registro-tdd.md) — ciclos Red/Green/Refactor e medições de cobertura.
