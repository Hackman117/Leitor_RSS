# ADR 001 — Pesquisa open source, stack e integração FreshRSS

- **Status:** Aceita.
- **Data:** 24/12/2026.
- **Atualização (24/12/2026):** favoritos (estrelas), persistência do tema em `app_settings` e as ilustrações SVG do README foram implementados sem novas dependências de terceiros (somente stdlib/Flet já adotados); os SVGs são autorais e usam dados fictícios.
- **Atualização (25/12/2026):** redesenho da interface (shell escuro, três painéis, layout compacto e tokens em `ui_theme.py`) sem novas dependências de terceiros; o tema escuro virou padrão. Para validar a janela desktop nativa, `flet-desktop==1.1.5` foi instalado apenas no `.venv` via `uv pip install`, sem alterar `pyproject.toml`/`uv.lock`; as capturas reais da janela (tema escuro, claro e compacto 480×860, com banco SQLite temporário de demonstração sem credenciais) estão em `docs/assets/`. Os SVGs `ui-desktop.svg`/`ui-mobile.svg` são ilustrações antigas, não capturas reais do shell atual; a licença do repositório segue não definida (não há arquivo `LICENSE`).
- **Atualização (25/12/2026) — fontes sugeridas e agrupamento automático:** o catálogo opt-in (`suggestions.py`) foi ampliado para 260 fontes em 26 temas (10 por tema, hosts distintos dentro de cada tema), escrito neste projeto sem novas dependências. A curadoria de URLs/categorias usou como referência de dados públicos o catálogo local do SOAA (`App-de-estudos-SOAA-main/src/client/FreshRssReader.tsx`, licença MIT do checkout local); **nenhum código, componente ou layout do SOAA foi copiado** e o SOAA não foi incluído como dependência. As descrições foram redigidas neste repositório. Os feeds novos foram sondados por HTTP + `feedparser` em 25/12/2026 (status 200 e `entries > 0`); candidatos com 403/404/429/406, erro de conexão ou resposta não-XML foram descartados, e alguns feeds legados (Yahoo Finance, Hoje no Mundo Militar) foram mantidos no catálogo para compatibilidade com assinaturas existentes. Não há revalidação automática; a adição só ocorre por clique explícito no diálogo, via `backend.add_feed`, nos modos local e servidor. O agrupamento da sidebar usa `categorize_feed(title, url)` (URL normalizada no catálogo → palavras-chave sem acento em título+URL → `Outras fontes`); inicialmente o recolhimento por clique era apenas de sessão. **Atualização (25/12/2026) - recolhimento persistido e contadores por tema:** o conjunto de temas recolhidos passou a ser salvo como lista JSON em `app_settings` (`collapsed_categories`), chave já existente na tabela `app_settings` do schema v3, sem migração, dependência ou segredo novo; cada cabeçalho de grupo mostra o total de não lidos do tema e a seção FONTES ganhou *Recolher tudo*/*Expandir tudo* quando há fontes.
- **Atualização (26/12/2026) — importação/exportação OPML 2.0:** implementada em `opml.py` usando apenas `xml.etree.ElementTree` da stdlib, sem biblioteca de terceiros, dependência nova, migração SQLite ou configuração persistida; nenhum código open source foi copiado ou adaptado neste ciclo. A exportação agrupa por `categorize_feed` e a importação normaliza/deduplica URLs e delega ao `backend.add_feed` (local ou `quickadd`), recusando `<!DOCTYPE`/`<!ENTITY`, XML malformado, arquivo acima de 1 MB, raiz sem `opml`/`body` e `xmlUrl` inválido. Bibliotecas de terceiros para OPML foram deliberadamente evitadas por não reduzirem risco frente ao parser XML da stdlib com validação e limites próprios. A importação em modo servidor foi validada só com `FakeServerClient`/`MockTransport`, sem escrita em FreshRSS real.
- **Contexto:** o usuário pediu um leitor RSS/Atom em Python com boa interface para desktop e mobile, que funcione com e sem servidor (FreshRSS). Os projetos irmãos exigem (SOAA `docs/PROJECT_RULES.md:45`) pesquisar projetos open source mantidos antes de implementar, avaliar atividade, licença, dependências, testes, segurança e compatibilidade, comparar contratos/comportamento, reaproveitar bibliotecas/módulos pequenos quando reduzirem risco, não copiar código sem cumprir licença/avisos, inspecionar código baixado antes de executar e registrar em ADR/backlog o que foi adotado, adaptado ou rejeitado.

## Escopo da pesquisa

- Pesquisa **documental** em 24/12/2026, sem baixar nem executar código de terceiros neste repositório (o `uv` apenas instalou as dependências declaradas). O código de terceiros não foi copiado para `src/` ou `tests/`.
- Foram aproveitados conhecimentos registrados nas ADRs dos projetos irmãos (SOAA ADR 003) e documentação pública dos projetos citados; **não foi feita auditoria nova de commits/issues/dependências** de cada alternativa nesta data. Onde a avaliação se baseia em documentação pública, isso está indicado.
- A instância FreshRSS do usuário foi inspecionada apenas em leitura por SSH (Docker, endpoint `/api/greader.php` respondendo HTTP 200), sem extrair credenciais nem alterar configuração. Nenhuma credencial de API real foi validada.

## Decisões

### 1. Interface desktop + mobile: Flet (adotado)

- **Adotado:** [Flet](https://flet.dev) 1.1.5, licença **Apache-2.0**, projeto mantido pela comunidade Flet (`flet-dev/flet`). Um único código Python gera desktop (Windows/Linux/macOS), web, Android e iOS com widgets Material 3, e o Flet CLI 1.1.5 (`flet run`, `flet build`) está incluído no ambiente.
- **Por que:** atende diretamente o requisito de desktop **e** mobile com uma base Python só, reaproveitando o mesmo domínio/backends testados. O layout pode ser responsivo com controles nativos do framework (ListTile, TextField, AlertDialog, Column/Row, ícones Material).
- **Custo/risco:** `flet.testing` depende de host Flutter indisponível nesta máquina; a UI é testada em Python puro com uma `FakePage` que reproduz a API de página usada. Builds mobile (APK/IPA) não foram gerados (exigem Flutter/Android SDK/Xcode).
- **Adaptado:** a UI foi mantida em um controlador (`RssApp`) independente de host, com handlers que aceitam `event=None`, para permitir testes de interação + efeito visível sem Flutter.

### 2. Alternativas de UI avaliadas e rejeitadas

| Alternativa | Licença (documentação pública) | Motivo da rejeição |
|---|---|---|
| PySide6/Qt | LGPL-3.0 / comercial (Qt) | Excelente desktop, mas suporte mobile fraco/prático inadequado para um único código; a versão anterior do projeto chegou a citar PySide6, descartada após o requisito mobile. |
| Tkinter (stdlib) | PSF | Sem suporte mobile real, visual datado e mais trabalho para layout responsivo Material. |
| Kivy | MIT | Multiplataforma, porém visual menos nativo/Material e contrato diferente para o mesmo esforço; Flet oferece Material 3 pronto. |
| Electron/Tauri + frontend web | MIT / Apache-2.0 | Introduziriam segunda linguagem/stack (JS/Rust) e build complexo; o projeto é Python e não havia necessidade de WebView. |
| ReactFlux (MIT) | MIT | É frontend para Miniflux (exige servidor Miniflux), não um app Python local-first. |
| Fluent Reader (BSD-3-Clause) | BSD-3-Clause | Leitor desktop completo em Electron/TypeScript; poderia ser referência de produto ou leitor externo, mas não reaproveitável como biblioteca Python nem mobile no nosso contrato. |

### 3. Parsing de feeds: feedparser (adotado)

- **Adotado:** [feedparser](https://github.com/kurtmckee/feedparser) 6.0.14, licença **BSD-2-Clause**. Normaliza RSS 2.0, Atom e variações, datas, categorias, enclosures e media; é maduro e amplamente usado.
- **Adaptado:** usamos apenas o subconjunto necessário (`version`, `feed`, `entries`, `published_parsed/updated_parsed`, `tags`, `enclosures`, `media_content`, `media_thumbnail`) e aplicamos nossa própria limpeza de HTML, validação de links/imagens e política de GUID.
- **Alternativas rejeitadas:**
  - `atoma` (MIT): mais recente e enxuto, porém menos difundido para RSS legado; `feedparser` reduz risco de compatibilidade.
  - `BeautifulSoup`/parsers XML genéricos (MIT/PSF): não resolvem normalização de RSS/Atom/datas, exigiriam mais código próprio e testes.
  - `feed-rs` (Rust, MIT): recomendado no SOAA (stack Rust/Tauri), não se aplica a um app Python.

### 4. HTTP: httpx (adotado)

- **Adotado:** [httpx](https://www.python-httpx.org) 0.29.0, licença **BSD-3-Clause**. Suporta `timeout`, streaming (`client.stream`, `iter_bytes`), redirects manuais (`follow_redirects=False`) e transporte simulado (`httpx.MockTransport`) para testes de contrato sem rede.
- **Alternativas rejeitadas:**
  - `requests` (Apache-2.0): maduro, mas sem `MockTransport` nativo equivalente e streaming menos ergonômico para os limites que precisamos.
  - `urllib.request` (stdlib): mais código próprio para timeout/streaming/erros e sem cliente síncrono moderno; maior superfície para bugs de segurança.
- **Adaptado:** o fetcher local implementa sua própria validação de host/redirects/limites em cima do `httpx`, e o cliente FreshRSS usa `httpx.Client` com `follow_redirects=False`.

### 5. Persistência: sqlite3 da stdlib (adotado)

- **Adotado:** `sqlite3` (stdlib, licença PSF) com runner de migrações próprio baseado em `PRAGMA user_version`.
- **Rejeitado:** SQLAlchemy/Alembic (MIT) e ORMs afins: adicionariam dependências e complexidade sem ganho para duas tabelas e configurações locais; migrações aditivas simples são fáceis de testar.

### 6. Servidor: FreshRSS via API Google Reader compatível (adotado por contrato, sem copiar código)

- **Adotado:** [FreshRSS](https://github.com/FreshRSS/FreshRSS), que o usuário já opera em Docker; integração pela API HTTP compatível com Google Reader em `/api/greader.php`. Licença do FreshRSS é **AGPL-3.0**: por isso **não** embutimos nem copiamos código PHP; ele permanece um serviço externo consumido via HTTP.
- **Contrato conferido:** [documentação oficial da API](https://freshrss.github.io/FreshRSS/en/developers/06_GoogleReader_API.html) e fonte `p/api/greader.php` no upstream `edge` (somente leitura). Endpoints adotados: `accounts/ClientLogin`, `reader/api/0/token`, `subscription/list`, `stream/contents/reading-list`, `subscription/quickadd`, `subscription/edit` (`ac=unsubscribe`), `edit-tag` (`a`/`r` com `user/-/state/com.google/read` e `user/-/state/com.google/starred`), `mark-all-as-read` (`s` e `ts` em nanossegundos, confirmado no fonte).
- **Adaptado:** apenas o subconjunto necessário ao leitor; a senha de API é a senha específica de API do FreshRSS (não a senha web/SSH), fica só em memória e nunca é persistida. O backend mantém cache em memória e sincroniza por refresh manual.
- **Alternativas rejeitadas (herdadas da avaliação do SOAA ADR 003 e reavaliadas para este app):**
  - **Miniflux/ReactFlux:** exigiria outro servidor e migração das assinaturas já existentes no FreshRSS.
  - **WyrmRSS (AGPL-3.0), Oxidize (AGPL-3.0):** agregadores completos em Rust/React; adotá-los duplicaria servidor e dados do FreshRSS e traria licença AGPL para dentro do app, sem necessidade.
  - **Fever API do FreshRSS:** menos completa que a Google Reader para escrita/streams; a Google Reader já cobre leitura, assinatura e marcação.
  - **Newsboat (MIT), Vienna RSS (Apache-2.0), Ultra RSS Reader (MIT), Turbo Reader (MIT):** referências de produto/leitura (offline, teclado, sincronização FreshRSS), não bibliotecas Python reaproveitáveis. Não copiamos código; os padrões adotados foram: leitura local-first, sincronização explícita com FreshRSS, foco em desempenho/limites e interface limpa.
- **Validação real (24/12/2026, somente leitura):** com credencial fornecida pelo usuário via túnel SSH local (senha apenas em memória/variável de ambiente, nunca em arquivo), o `FreshRssClient` real autenticou, obteve token de escrita, listou 23 assinaturas e retornou 100 artigos (limite padrão `max_items=100`), e o `FreshRssBackend.refresh()` concluiu sem erros. O fluxo do diálogo **Servidor** no `RssApp` também conectou com o cliente real e não gravou a senha no SQLite. **Não foram executadas operações de escrita** (`quickadd`, `unsubscribe`, `edit-tag`, `mark-all-as-read`) no servidor real, para preservar o estado remoto; elas seguem validadas somente com `httpx.MockTransport` e cliente falso.

### 7. Ferramentas de desenvolvimento (adotadas)

- `pytest` 9.2.0 (MIT) e `pytest-cov` 7.1.0 (MIT) para testes e gate de cobertura; `uv` para ambiente e lockfile; Python 3.13.

## Resumo do que foi adotado, adaptado e rejeitado

- **Adotado:** Flet, feedparser, httpx, sqlite3 stdlib, pytest, pytest-cov.
- **Adotado por contrato HTTP, sem código copiado:** FreshRSS (API Google Reader).
- **Adaptado:** UI sem host Flutter nos testes (`FakePage`), fetcher próprio de segurança sobre httpx, contrato `ReaderBackend` único, cache em memória do backend servidor, validação canonical de URL `/api/greader.php`.
- **Rejeitado:** PySide6/Qt, Tkinter, Kivy, Electron/Tauri, ReactFlux/Miniflux, SQLAlchemy, Fever API, agregadores AGPL WyrmRSS/Oxidize e leitores desktop completos como dependência embutida.

## Referências

- SOAA — `docs/PROJECT_RULES.md` (regra open source, linha 45), `docs/testing/regra-obrigatoria-de-testes.md`, `docs/adr/003-rss-reader-integration.md`.
- Flet: <https://flet.dev> e <https://github.com/flet-dev/flet> (Apache-2.0).
- feedparser: <https://github.com/kurtmckee/feedparser> (BSD-2-Clause).
- httpx: <https://www.python-httpx.org> e <https://github.com/encode/httpx> (BSD-3-Clause).
- FreshRSS: <https://github.com/FreshRSS/FreshRSS> (AGPL-3.0), documentação da API Google Reader e `p/api/greader.php`.
- Ultra RSS Reader: <https://github.com/jey3dayo/ultra-rss-reader> (MIT), referência via SOAA ADR 003.
- Turbo Reader: <https://github.com/t21dev/turbo-reader> (MIT), referência via SOAA ADR 003.
- Fluent Reader: <https://github.com/yang991178/fluent-reader> (BSD-3-Clause), referência via SOAA ADR 003.
- Newsboat: <https://github.com/newsboat/newsboat> (MIT); Vienna RSS: <https://github.com/ViennaRSS/vienna-rss> (Apache-2.0), listados na tabela de clientes compatíveis do FreshRSS.
- ReactFlux: <https://github.com/electh/ReactFlux> (MIT); WyrmRSS: <https://github.com/wyrmrss/WyrmRSS> (AGPL-3.0); Oxidize: <https://github.com/vagmcs/oxidize> (AGPL-3.0).
