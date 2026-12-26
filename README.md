<div align="center">

<img src="docs/assets/captura-desktop-escuro.png" alt="Janela desktop do Leitor RSS em tema escuro" width="920" />

# Leitor RSS

**Leia seus feeds onde quiser. Os dados ficam com você.**

Leitor RSS/Atom **local-first** para desktop e mobile, feito em Python 3.13 com interface [Flet](https://flet.dev) (Material Design 3). Funciona sem servidor, assinando feeds direto em SQLite, e também conecta a uma instância **FreshRSS** existente.

[Visão geral](#-sobre) ·
[Funcionalidades](#-funcionalidades) ·
[Interface](#%EF%B8%8F-interface-do-aplicativo) ·
[Fluxos](#-fluxos-sugeridos) ·
[Como rodar](#-como-rodar) ·
[Como funciona](#-como-funciona) ·
[Testes](#-testes-e-qualidade) ·
[Stack](#-stack) ·
[FAQ](#-faq) ·
[Roadmap](#-roadmap)

![versão](https://img.shields.io/badge/vers%C3%A3o-0.1.0-8b5cf6?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.13-3776ab?style=flat-square)
![Flet](https://img.shields.io/badge/Flet-1.1.5-02569b?style=flat-square)
![SQLite](https://img.shields.io/badge/SQLite-local-003b57?style=flat-square)
![FreshRSS](https://img.shields.io/badge/FreshRSS-API%20Google%20Reader-f97316?style=flat-square)
![testes](https://img.shields.io/badge/testes-220%20passando-34d399?style=flat-square)
![cobertura](https://img.shields.io/badge/cobertura-100%25-22d3ee?style=flat-square)

</div>

---

## 📚 O que você vai encontrar

| Área | Entrega |
|---|---|
| **Leitura local** | Feeds RSS 2.0/Atom assinados por URL, baixados via HTTP e guardados em SQLite no seu disco |
| **Servidor opcional** | Integração com FreshRSS pela API Google Reader compatível; a senha de API fica só em memória |
| **Organização** | Fontes com contador de não lidos, visões *Todas as notícias*, *Não lidos* e *Favoritos*, busca e filtros |
| **Portabilidade** | Importação e exportação OPML 2.0 das assinaturas em Configurações → Fontes (OPML) |
| **Leitura** | Lista central de cartões + painel de leitura com favorito, lido/não lido, abrir link, temas, imagem e resumo |
| **Interface** | Shell escuro por padrão, tema claro opcional persistido, três painéis no desktop e fluxo empilhado no compacto |
| **Qualidade** | 220 testes, gate de cobertura de 100% em statements, branches, functions e lines |

---

## Tabela de conteúdos

- [Sobre](#-sobre)
- [Funcionalidades](#-funcionalidades)
- [Interface do aplicativo](#%EF%B8%8F-interface-do-aplicativo)
  - [Barra superior](#barra-superior)
  - [Barra de status](#barra-de-status)
  - [Barra lateral de fontes](#barra-lateral-de-fontes)
  - [Lista de artigos](#lista-de-artigos)
  - [Painel de leitura](#painel-de-leitura)
  - [Layout compacto](#layout-compacto)
  - [Diálogos](#di%C3%A1logos)
- [Fluxos sugeridos](#-fluxos-sugeridos)
- [Como rodar](#-como-rodar)
  - [Modo local](#modo-local-padr%C3%A3o)
  - [Modo servidor FreshRSS](#modo-servidor-freshrss)
- [Como funciona](#-como-funciona)
  - [Modo local](#-modo-local)
  - [Modo servidor](#-modo-servidor)
  - [Fontes sugeridas (catálogo opt-in)](#-fontes-sugeridas-cat%C3%A1logo-opt-in)
  - [Importação e exportação OPML](#-importa%C3%A7%C3%A3o-e-exporta%C3%A7%C3%A3o-opml)
  - [Persistência e migrações](#-persist%C3%AAncia-e-migra%C3%A7%C3%B5es)
  - [Segurança e limites](#-seguran%C3%A7a-e-limites)
- [Testes e qualidade](#-testes-e-qualidade)
- [Stack](#-stack)
- [Estrutura de pastas](#-estrutura-de-pastas)
- [FAQ](#-faq)
- [Privacidade](#-privacidade)
- [Roadmap](#-roadmap)
- [Contribuindo](#-contribuindo)
- [Referências](#-refer%C3%AAncias)
- [Licença](#-licença)

---

## 🌱 Sobre

O **Leitor RSS** é um aplicativo pessoal para acompanhar feeds RSS e Atom sem depender de um serviço de terceiros. No modo local, ele baixa os feeds diretamente pela rede, valida o conteúdo e persiste fontes, artigos, temas, imagens de capa, estado de leitura e favoritos em um banco SQLite no próprio computador. Se você já tem um **FreshRSS**, pode conectá-lo pela API Google Reader compatível e usar o app como interface de leitura, assinatura e marcação.

> **Para quem:** pessoas que querem um leitor próprio, offline-first, para acompanhar notícias, blogs, revistas e fontes técnicas — sem perder o controle dos dados nem das assinaturas.

> 💡 **Visão de produto:** a leitura é sempre explícita. O app não marca artigo como lido ao abrir, não assina fonte sem confirmação e não inventa recursos como tradução, pastas inteligentes ou recomendações que ainda não existem.

O que o app **é hoje**, com limites reais:

- Modo local completo: adicionar/remover fontes, atualizar, buscar, filtrar, ler, favoritar, marcar lido/não lido e marcar tudo como lido.
- Modo servidor FreshRSS: conexão, leitura de assinaturas/artigos, assinatura/remoção, leitura e favoritos, com a senha mantida apenas em memória.
- Interface desktop testada em janela real Flet 1.1.5 no Windows (1280×720) e layout compacto testado por interações automatizadas.
- Builds para web e mobile ainda **não gerados nem validados** neste ambiente.

---

## ⚡ Funcionalidades

| Módulo | O que faz |
|---|---|
| **Adicionar fonte** | Valida a URL, baixa o feed, faz parsing com `feedparser`, cria a fonte e importa os artigos; erros aparecem em pt-BR no próprio diálogo |
| **OPML** | Importa e exporta assinaturas em OPML 2.0 em Configurações → Fontes (OPML); a exportação agrupa por tema e a importação adiciona as URLs pelo backend ativo, informando adicionadas e falhas |
| **Fontes sugeridas** | Botão *Descobrir fontes* abre um catálogo local opt-in (260 fontes em 26 temas, 10 por tema), agrupado por tema; cada cartão mostra categoria, título, descrição e URL, e só assina a fonte após clicar em *Adicionar*; fontes já cadastradas aparecem como *Já adicionada* e erros ficam no diálogo |
| **Todas as notícias** | Mostra todos os artigos carregados, com contador total de não lidos |
| **Não lidos** | Filtra apenas artigos não lidos e mostra o total de não lidos |
| **Favoritos** | Mostra artigos marcados com estrela; funciona como filtro exclusivo, com checkbox opcional *Somente não lidos* |
| **Fontes** | Agrupa as fontes cadastradas por tema na barra lateral, mostra não lidos por tema e por fonte, permite recolher/expandir cada grupo ou todos de uma vez (estado persistido em `app_settings`) e remover fontes; clicar em uma fonte abre os artigos dela |
| **Busca** | Busca sem distinção de acentos em título, resumo, fonte e temas; combina com as visões e filtros |
| **Filtro de não lidos** | Checkbox contextual *Somente não lidos* aparece nas visões Favoritos e fonte |
| **Cartões** | Ponto indicador de não lido, nome da fonte, título, resumo, data, estado de leitura, imagem HTTPS opcional e estrela de favorito |
| **Painel de leitura** | Ações de favorito, lido/não lido e abrir link; kicker de temas/fonte, título, metadados, estado, temas, imagem opcional e resumo |
| **Atualizar** | Busca novamente todas as fontes; erros parciais não interrompem as demais e geram mensagem legível |
| **Marcar tudo como lido** | Marca todos os artigos da visão atual ou de uma fonte como lidos |
| **Abrir link** | Abre o link do artigo no navegador padrão via `UrlLauncher`; sem link válido, a ação não é exibida |
| **Tema** | Escuro por padrão; alterna para claro em Configurações → Aparência e persiste em `app_settings` (`theme_mode`) |
| **Status** | Mensagens em pt-BR para sucesso, atualização parcial, modo local/servidor e falhas de validação, rede ou servidor |
| **Download seguro** | Bloqueia hosts privados/loopback/reservados, revalida redirecionamentos (máximo 3), timeout de 10 s, limite de 4 MiB e recusa tipos binários |
| **Privacidade da senha** | A senha de API do FreshRSS é usada apenas em memória e nunca é gravada em SQLite, logs, testes ou documentação |

Recursos que **não** existem hoje: tradução de artigos, "Ler depois", pastas temáticas manuais/editáveis, leitura do texto completo fora do feed, atualização automática em segundo plano e extensão de navegador.

---

## 🖥️ Interface do aplicativo

A interface usa um shell de três painéis no desktop: **Fontes → Artigos → Leitura**.
O tema escuro é o padrão; o tema claro fica disponível em *Configurações → Aparência*.

As imagens abaixo são **capturas reais** da janela Flet 1.1.5 no Windows, feitas com um banco SQLite temporário de demonstração (3 fontes e 7 artigos fictícios), sem credenciais. Os arquivos ficam em [`docs/assets/`](docs/assets/). As capturas de desktop foram feitas antes do agrupamento automático da barra lateral; a seção FONTES atual exibe cabeçalhos de tema recolhíveis.

**Desktop em tema escuro (1280×720):**

![Desktop do Leitor RSS em tema escuro](docs/assets/captura-desktop-escuro.png)

**Desktop em tema claro (1280×720):**

![Desktop do Leitor RSS em tema claro](docs/assets/captura-desktop-claro.png)

**Layout compacto em tema escuro (480×860):**

<p align="center">
  <img src="docs/assets/captura-compacto-escuro.png" alt="Layout compacto do Leitor RSS na tela de fontes" width="360">
</p>

> As ilustrações antigas `ui-desktop.svg` e `ui-mobile.svg` continuam em `docs/assets/`, mas **não** são capturas reais e não representam o shell atual.

### Barra superior

- **Marca Leitor RSS:** ícone de feed em laranja e o nome do app.
- **Busca:** campo preenchido com o texto *Pesquisar artigos, fontes e assuntos...*; digitar filtra a lista em tempo real.
- **Atualizar:** no desktop aparece como botão rotulado com ícone de atualização; no compacto vira um botão de ícone com tooltip *Atualizar*.
- **Configurações:** no desktop aparece como botão rotulado; no compacto vira um botão de ícone com tooltip *Configurações*. Abre o diálogo rolável com Aparência, Fontes (OPML) e Servidor FreshRSS.

### Barra de status

Fica logo abaixo da barra superior:

- À esquerda, a mensagem de status da última ação (ex.: `Pronto.`, `Fonte adicionada: Ciência Hoje`, `Artigo marcado como lido.` ou uma mensagem de erro).
- À direita, o **selo de modo**: `Modo local (sem servidor)` ou `Servidor FreshRSS`.

### Barra lateral de fontes

- **Adicionar fonte:** botão preenchido que abre o diálogo de cadastro de URL de feed.
- **Descobrir fontes:** botão contornado que abre o diálogo *Fontes sugeridas*, com o catálogo local opt-in de 260 fontes em 26 temas; nada é assinado ao abrir o diálogo.
- **Navegação principal:** *Todas as notícias*, *Não lidos* e *Favoritos*, cada uma com contador à direita; a visão ativa fica destacada.
- **Seção FONTES:** agrupa automaticamente as fontes cadastradas por tema (catálogo de sugestões primeiro, palavras-chave no título/URL depois e *Outras fontes* como fallback). Cada grupo tem cabeçalho clicável com seta e contador de **não lidos do tema** para recolher/expandir; dentro dele ficam as fontes com ícone de RSS, nome, contador de não lidos e botão de remover (com tooltip *Remover <nome>*). Quando há fontes, o cabeçalho da seção exibe o botão *Recolher tudo*/*Expandir tudo*. Sem fontes, mostra o texto de estado vazio. O estado recolhido/expandido é persistido em `app_settings` (`collapsed_categories`) e restaurado ao reabrir o app; valores inválidos são ignorados.
- O layout se adapta ao redimensionamento: com largura lógica **≥ 900 px** os três painéis aparecem lado a lado; **abaixo de 900 px** entra o layout compacto.
- A largura física reportada pelo Flet é convertida para pixels lógicos usando `device_pixel_ratio` da página.

### Lista de artigos

- **Cabeçalho:** título da visão ativa (`Todas as notícias`, `Não lidos`, `Favoritos` ou o nome da fonte), subtítulo `N não lidos · Mais recentes` e botão de ícone *Marcar tudo como lido*.
- **Somente não lidos:** checkbox exibido apenas em Favoritos e ao abrir uma fonte; combina com a busca e muda a lista na hora.
- **Cartões de artigo:**
  - ponto azul para artigo não lido e cinza para lido;
  - nome da fonte em destaque, título (até duas linhas), resumo (até duas linhas) e data + estado (`Lido`/`Não lido`);
  - imagem de capa HTTPS opcional quando o feed publica uma;
  - estrela para adicionar/remover dos favoritos sem abrir o artigo.
- Clicar em um cartão seleciona o artigo no painel de leitura (no compacto, abre a tela de leitura).

### Painel de leitura

- Sem artigo selecionado: ícone de livro e a mensagem *Selecione um artigo para ler.*
- Com artigo selecionado:
  - **Ações no topo:** favorito (estrela), alternar lido/não lido e abrir link (quando o artigo tem link);
  - **Kicker:** temas do artigo em maiúsculas separados por `•`, ou o nome da fonte quando não há temas;
  - **Título** em destaque e **metadados** com fonte, data e tempo estimado de leitura (200 palavras/minuto, mínimo 1 min);
  - **Estado:** `Lido` ou `Não lido` e `Favorito` quando marcado;
  - **Temas:** lista de categorias ou `Sem temas`;
  - **Imagem** de capa opcional (HTTPS) e **resumo** selecionável.
- A coluna de leitura cresce conforme o espaço disponível e é limitada a 720 px lógicos.
- Abrir um artigo **não** marca como lido; a marcação é sempre por ação explícita.

### Layout compacto

Abaixo de 900 px lógicos, a interface vira um fluxo de telas:

1. **Fontes:** barra superior com marca, ícones *Atualizar*/*Configurações* e busca abaixo; depois barra lateral em largura total.
2. **Artigos:** ao escolher uma visão ou fonte, aparece o botão *Voltar às fontes* e a lista de cartões.
3. **Leitura:** ao clicar em um cartão, aparece o botão *Voltar aos artigos* e o detalhe do artigo.

Ao redimensionar de volta para largura desktop, o app volta aos três painéis preservando a visão e o artigo selecionado quando ainda existem.

### Diálogos

- **Adicionar fonte:** campo *URL do feed*, texto de apoio, botões *Cancelar* e *Adicionar*. Valida URL `http(s)`, exibe erros de rede, HTTP, conteúdo inválido e duplicidade; Enter no campo também envia.
- **Fontes sugeridas:** explicação do caráter opt-in, lista rolável com categoria, título, descrição, URL e botão *Adicionar* em cada fonte. Clicar em *Adicionar* chama `add_feed` no backend ativo (local ou FreshRSS); a fonte adicionada vira *Já adicionada* (botão desabilitado), os dados da tela são recarregados e o status é atualizado. Erros de rede, validação ou duplicidade aparecem no próprio diálogo. O botão *Fechar* descarta o diálogo sem assinar nada.
- **Configurações:**
  - **Aparência:** mostra o tema atual e alterna entre *Usar tema claro* e *Usar tema escuro*;
  - **Fontes (OPML):** campo *Arquivo OPML* (padrão `~/leitor_rss.opml`, aceita `~`), botões *Importar OPML* e *Exportar OPML* e mensagem de resultado no próprio diálogo. A exportação grava as fontes do backend ativo agrupadas por tema; a importação adiciona as URLs válidas pelo backend ativo e informa quantas entraram e quais falharam;
  - **Servidor FreshRSS:** campos *URL do servidor*, *Usuário* e *Senha de API* (oculta), texto explicando que a senha só fica em memória, e botões *Usar modo local*, *Cancelar* e *Conectar*;
  - ao reabrir, URL e usuário salvos são preenchidos, mas a senha volta vazia.

**Diálogo Fontes sugeridas (captura real da janela Flet 1.1.5, tema escuro):**

![Diálogo Fontes sugeridas com o catálogo opt-in de feeds](docs/assets/captura-fontes-sugeridas.png)

---

## 🔁 Fluxos sugeridos

```mermaid
flowchart TD
    A["Adicionar fonte<br/>URL RSS/Atom"] --> B["Atualizar<br/>baixa e importa artigos"]
    B --> C{"Filtrar"}
    C -->|"Todas / Não lidos"| D["Lista de cartões"]
    C -->|"Favoritos"| E["Somente favoritos<br/>+ opção não lidos"]
    C -->|"Fonte"| F["Artigos da fonte<br/>+ opção não lidos"]
    D --> G["Selecionar artigo"]
    E --> G
    F --> G
    G --> H["Ler, favoritar,<br/>marcar lido ou abrir link"]
    H --> I["Atualizar ou trocar visão"]
    I --> C
```

| Fluxo | Quando usar | Caminho no app | Resultado |
|---|---|---|---|
| **Primeiro uso** | Ainda não há fontes | *Adicionar fonte* → informar URL → *Adicionar* | Fonte criada e artigos importados; a visão abre na fonte nova |
| **Descobrir uma fonte** | Não sei a URL do feed ou quero explorar temas | *Descobrir fontes* → escolher um cartão → *Adicionar* | Catálogo local opt-in mostra 260 fontes em 26 temas; só a fonte clicada é assinada e passa a *Já adicionada* |
| **Leitura diária** | Quero ver o que chegou | *Atualizar* → *Não lidos* → clicar em um cartão | Lista atualizada e artigo aberto no painel de leitura |
| **Triagem rápida** | Quero limpar a fila | *Todas as notícias* → ler/marcar lidos → *Marcar tudo como lido* | Contadores de não lidos zerados na visão |
| **Rever favoritos** | Quero reler o que guardei | *Favoritos* → marcar *Somente não lidos* se quiser | Lista apenas dos favoritos, com filtro opcional |
| **Acompanhar uma fonte** | Quero focar em um veículo | Clicar na fonte na barra lateral | Artigos só daquela fonte, com opção *Somente não lidos* |
| **Migrar ou guardar assinaturas** | Vim de outro leitor ou quero um backup | *Configurações* → *Fontes (OPML)* → informar o arquivo → *Importar OPML* ou *Exportar OPML* | Exportação grava OPML 2.0 agrupado por tema; importação adiciona as URLs válidas pelo backend ativo e relata falhas |
| **Trocar o tema** | Prefiro interface clara ou escura | *Configurações* → *Aparência* → alternar tema | Tema aplicado e salvo em `app_settings` |
| **Usar FreshRSS** | Já tenho um servidor FreshRSS | *Configurações* → preencher URL/usuário/senha → *Conectar* | Assinaturas e artigos do servidor aparecem no app; senha fica só em memória |
| **Voltar ao local** | Quero ler offline de novo | *Configurações* → *Usar modo local* | Cliente do servidor é fechado e o banco local volta a ser usado |

> 💡 **Regra de ouro:** o app não decide por você. Ele não assina fontes, não marca artigos como lidos ao abrir e não salva senhas.

---

## 🚀 Como rodar

**Pré-requisitos:** Python 3.13 e [uv](https://docs.astral.sh/uv/).

```powershell
# 1) instalar ambiente e dependências
uv sync --python 3.13

# 2) runtime desktop nativo (Flet 1.1.5)
uv pip install flet-desktop==1.1.5

# 3) abrir o app
uv run leitor-rss
```

Alternativa equivalente:

```powershell
uv run python -m rss_reader
```

> O `pyproject.toml` declara `flet>=1.1.5`, mas não declara `flet-desktop`. Neste ambiente, `flet-desktop==1.1.5` foi instalado manualmente no `.venv` para validar a janela desktop nativa. Um `uv sync` pode removê-lo; nesse caso, reinstale-o antes de abrir a janela.

Para usar outro banco SQLite:

```powershell
$env:LEITOR_RSS_DB = "D:\dados\rss.sqlite"; uv run leitor-rss
```

Sem `LEITOR_RSS_DB`, o banco fica em `~/.leitor_rss/rss.sqlite`.

### Modo local (padrão)

1. Abra o app; o selo da barra de status mostra `Modo local (sem servidor)`.
2. Clique em **Adicionar fonte**, informe a URL de um feed RSS/Atom (ex.: `https://exemplo.com/rss.xml`) e clique em **Adicionar**.
3. O app baixa o feed, valida o conteúdo, cria a fonte e importa os artigos.
4. Navegue por **Todas as notícias**, **Não lidos**, **Favoritos** ou por uma fonte; clique em um cartão para ler no painel direito.
5. Use a busca, o checkbox **Somente não lidos** (em Favoritos/fonte), a estrela, as ações de leitura e **Marcar tudo como lido**.
6. **Atualizar** busca novamente todas as fontes e informa quantos artigos novos entraram, além de eventuais erros por fonte.
7. Em **Configurações → Fontes (OPML)** é possível exportar as assinaturas para um arquivo `.opml` ou importar um OPML de outro leitor; a importação baixa cada feed válido e informa o resultado por fonte.

### Modo servidor FreshRSS

1. No FreshRSS, habilite o acesso por API no seu perfil e gere a **senha de API** específica (não é a senha web nem a senha SSH do servidor). Veja a [documentação de acesso mobile/API do FreshRSS](https://freshrss.github.io/FreshRSS/en/users/06_Mobile_access.html).
2. No app, abra **Configurações** e preencha:
   - **URL do servidor:** ex.: `https://freshrss.exemplo.com` ou a URL completa `.../api/greader.php` (o app acrescenta `/api/greader.php` se faltar);
   - **Usuário:** o usuário do FreshRSS;
   - **Senha de API:** usada só para autenticar e mantida em memória.
3. Clique em **Conectar**. O app autentica em `/accounts/ClientLogin`, valida a conexão, carrega assinaturas e artigos e troca o selo para `Servidor FreshRSS`.
4. As ações de assinatura, remoção, leitura, favoritos e marcar tudo como lido são enviadas ao servidor.
5. Para voltar ao banco local, abra **Configurações** e clique em **Usar modo local** — o cliente HTTP do servidor é fechado e a senha sai da memória.

Regras do modo servidor:

- A URL precisa ser **HTTPS**; `http://` só é aceito em `localhost`, `127.0.0.1` e `::1`.
- Apenas `server_url` (canonical `.../api/greader.php`) e `server_username` são persistidos em `app_settings`; a senha nunca é salva.
- Adicionar uma fonte usa `subscription/quickadd` e exige que ela apareça na lista de assinaturas; remover usa `subscription/edit` (`ac=unsubscribe`); marcar/desmarcar usa `edit-tag` com a tag `.../read`; favoritar usa `edit-tag` com a tag `.../starred`; marcar tudo como lido usa `mark-all-as-read` com timestamp em nanossegundos. A importação de OPML no modo servidor chama o mesmo `add_feed` (`quickadd`) para cada URL do arquivo.
- O servidor não é reconectado automaticamente ao abrir o app: URL e usuário são preenchidos no diálogo, mas a senha precisa ser digitada novamente.

### Desktop, web e mobile

- **Desktop (Windows, Linux, macOS):** `uv run leitor-rss` — janela nativa Flet. O fluxo desktop foi capturado em janela real nesta máquina (Windows, 1280×720 e 480×860 no compacto).
- **Web:** o mesmo código Flet pode ser servido para navegador pelo Flet CLI; **não validado** automaticamente nesta máquina.
- **Mobile (Android/iOS):** o código é um app Flet único com layout compacto coberto por testes de interação, mas o build (`uv run flet build apk --module-name rss_reader.app`, por exemplo) **não foi gerado nem validado** aqui porque depende de Flutter e Android SDK.

---

## 🔬 Como funciona

### 🗂️ Modo local

O `LocalBackend` implementa o contrato `ReaderBackend` (`list_feeds`, `unread_counts`, `list_articles`, `refresh`, `add_feed`, `remove_feed`, `set_read`, `set_starred`, `mark_all_read`) usando `Storage` (SQLite) e `HttpFetcher`/`parser` para baixar e interpretar os feeds.

- `add_feed` valida a URL, baixa o feed, extrai título, site, artigos, categorias e imagem HTTPS opcional, e persiste tudo em uma transação.
- `refresh` percorre todas as fontes; cada fonte é processada isoladamente e o relatório final informa sucesso, artigos novos e falhas por fonte.
- `list_articles` combina fonte, não lidos, favoritos e busca (título, resumo, fonte e temas, sem acento) e ordena pelos mais recentes.
- O resumo e o título passam por limpeza de HTML, decodificação de entidades, colapso de espaços e limite de tamanho (200 para título, 320 para resumo).
- Links de artigos e fontes só são aceitos em `http(s)` sem credenciais; imagens só em `https`.

### 🌐 Modo servidor

O `FreshRssClient` fala HTTP com a API Google Reader compatível do FreshRSS usando `httpx`, com timeout, limite de resposta e recusa de redirecionamentos `3xx`. O `FreshRssBackend` adapta esse cliente ao mesmo contrato `ReaderBackend` e mantém um cache em memória espelhando a API; se um `refresh()` falhar, o estado anterior é preservado.

### 🧭 Fontes sugeridas (catálogo opt-in)

O catálogo fica em `src/rss_reader/suggestions.py` (`SuggestedFeed` + `SUGGESTED_FEEDS`, 260 fontes em 26 temas, 10 por tema, ordenadas por tema e com hosts distintos dentro de cada tema). Abrir *Descobrir fontes* só renderiza a lista agrupada por tema: nenhuma rede é acessada e nenhuma assinatura é feita. Clicar em *Adicionar* chama o `add_feed` do backend ativo (local ou FreshRSS), exibe a mensagem no diálogo, atualiza sidebar/listas/contadores, troca o botão daquela fonte para *Já adicionada* e mostra erros de rede, validação ou duplicidade no próprio diálogo. O catálogo não tem estado próprio, tabela nova nem configuração persistida; a fonte adicionada segue o fluxo normal de assinatura.

A mesma `suggestions.py` expõe `categorize_feed(title, url)` para agrupar as fontes assinadas na barra lateral: primeiro procura a URL normalizada no catálogo; se não houver, classifica por palavras-chave sem acento em título + URL; por fim usa `Outras fontes`. As fontes novas do catálogo foram verificadas por HTTP + `feedparser` em 25/12/2026 (status 200 e pelo menos uma entrada) durante a curadoria; alguns feeds legados mantidos para compatibilidade com assinaturas existentes não responderam (por exemplo, Yahoo Finance e Hoje no Mundo Militar). Não há revalidação automática de disponibilidade.

### 📦 Importação e exportação OPML

O módulo `src/rss_reader/opml.py` usa apenas `xml.etree.ElementTree` da stdlib, sem dependência nova, migração SQLite ou configuração persistida:

- `export_opml(feeds)` gera um documento OPML 2.0 com cabeçalho UTF-8, título `Leitor RSS` e uma pasta por tema retornado por `categorize_feed` (`Outras fontes` por último). Cada fonte vira um `outline` com `type="rss"`, `text`, `title` e `xmlUrl`; `htmlUrl` só é incluído quando `safe_link(site_url)` aceita a URL. Títulos e URLs são escapados pelo ElementTree.
- `parse_opml(data)` lê OPML 1.0/2.0 com tags e atributos sem diferenciar maiúsculas/minúsculas, namespaces e outlines aninhados. Outlines sem `xmlUrl` (pastas) são ignorados; URLs válidas passam por `normalize_feed_url` e são deduplicadas preservando a ordem; o título usa `title`, depois `text`, depois a própria URL.
- Limites e segurança: arquivo acima de `OPML_MAX_BYTES` (1.000.000 bytes), XML malformado, `<!DOCTYPE`/`<!ENTITY`, raiz sem `opml`, ausência de `body` ou `xmlUrl` inválido viram `ValidationError` com mensagem em pt-BR. Não há resolução de entidades externas.
- Na UI, **Configurações → Fontes (OPML)** tem o campo *Arquivo OPML* (padrão `~/leitor_rss.opml`, aceita `~`), os botões *Importar OPML* e *Exportar OPML* e o feedback no próprio diálogo. A exportação lista as fontes do backend ativo (`LocalBackend` ou `FreshRssBackend`) e grava o arquivo em UTF-8; a importação chama `backend.add_feed(url)` para cada fonte na ordem do arquivo (no modo servidor isso usa `quickadd`), soma os sucessos e relata falhas `RssError` por URL. O diálogo permanece aberto e a lista/sidebar são recarregadas ao final.
- Limitações: a importação é sequencial e faz uma requisição por fonte; títulos e pastas do OPML não são preservados (o `add_feed` refaz o fetch e o título vem do feed); o campo de caminho é textual, sem seletor nativo de arquivos; o `quickadd` do modo servidor não foi validado contra um FreshRSS real.

### 💾 Persistência e migrações

- Caminho padrão: `~/.leitor_rss/rss.sqlite` (ou `LEITOR_RSS_DB`).
- Esquema atual: `PRAGMA user_version = 3`.
- Migrações **aditivas e versionadas** em `storage.py`:
  - **v1:** tabelas `feeds`, `articles` (com `UNIQUE(feed_id, guid)` e `read` restrito a 0/1) e `app_settings`;
  - **v2:** colunas `categories` (JSON) e `image_url` em `articles`, preservando dados existentes;
  - **v3:** coluna `starred` (0/1, padrão 0) em `articles`, preservando dados e o estado de leitura existente.
- `app_settings` guarda `theme_mode`, `server_url`, `server_username` e `collapsed_categories` (lista JSON de temas recolhidos na barra lateral); nunca guarda senha.

### 🔒 Segurança e limites

| Área | Regra implementada |
|---|---|
| URL de feed/servidor | Somente `http(s)`, sem credenciais embutidas, sem caracteres de controle; porta validada; fragmento removido. |
| Rede local (SSRF) | O `HttpFetcher` resolve o host e recusa IPs privados, loopback, link-local, reservados, multicast ou não especificados. |
| Redirecionamentos | Seguidos manualmente, no máximo 3; cada salto é revalidado (URL e host público). |
| Resposta HTTP | Timeout de 10 s; limite de 4 MiB por corpo; status fora de 2xx vira erro legível; `application/pdf`, `application/octet-stream`, `application/zip`, `image/*`, `audio/*` e `video/*` são recusados. |
| Conteúdo do feed | `feedparser` com validação de versão; títulos/resumos normalizados e limitados. |
| Links e imagens | Links de artigos/fontes só em `http(s)` sem credenciais; imagens só em `https`. |
| Senha do FreshRSS | Mantida apenas em memória; nunca persistida nem incluída em mensagens de erro; testes verificam que os bytes do SQLite não contêm a senha. |
| Arquivo OPML | Limite de 1.000.000 bytes, recusa `<!DOCTYPE`/`<!ENTITY`, XML malformado, raiz sem `opml`/`body` e `xmlUrl` inválido; só URLs `http(s)` normalizadas entram no backend. |
| Erros | Falhas de rede, HTTP, autenticação, validação e servidor têm mensagens próprias em pt-BR; redirecionamentos inesperados no servidor são recusados; `3xx` não é seguido automaticamente no cliente FreshRSS. |

Limitações conhecidas:

- O bloqueio de rede privada depende da resolução DNS no momento da busca; proteção contra DNS rebinding não é tratada.
- A validação de host do fetcher não se aplica ao modo servidor, que precisa alcançar a instância FreshRSS configurada pelo usuário (inclusive LAN/Tailscale); a exigência é HTTPS fora de loopback.
- Não há refresh automático em segundo plano; a atualização é manual.
- O catálogo de fontes sugeridas é estático (260 fontes em `suggestions.py`), não é atualizado por telemetria/curadoria remota e suas URLs não são revalidadas automaticamente.
- O agrupamento da barra lateral é automático e apenas visual (por tema): não há pastas manuais editáveis nem renomeação; o estado recolhido/expandido é apenas uma preferência local de interface persistida em `app_settings` (`collapsed_categories`).
- A importação de OPML é sequencial, faz uma busca HTTP por fonte e descarta pastas e títulos do arquivo (o título é o do feed); o campo de caminho não abre seletor nativo de arquivos; a importação no modo servidor (`quickadd`) só foi testada com cliente falso/MockTransport.
- A data dos artigos é formatada em UTC no padrão `dd/mm/aaaa hh:mm UTC`.

---

## ✅ Testes e qualidade

```powershell
uv run pytest
```

O `pyproject.toml` configura `pytest-cov` com branch coverage e **falha abaixo de 100%**. Resultado mais recente (26/12/2026):

- **220 testes passando**, incluindo **38 testes de UI** e **7 testes unitários de OPML**;
- **100% statements (1542/1542), branches (410/410), functions e lines** em todos os módulos de `src/rss_reader`, sem exclusões nem `pragma: no cover`;
- testes de UI exercitam cliques/submissões nos handlers reais e verificam o efeito visível na árvore Flet: layout desktop e compacto, largura lógica/DPR, tema persistente, busca, filtros, favoritos, leitura, fontes sugeridas, agrupamento automático/recolhimento persistido da sidebar com não lidos por tema e *Recolher tudo*/*Expandir tudo*, importação/exportação OPML local e servidor, diálogos, erros e limites.

| Gate | Comando | Falha quando |
|---|---|---|
| Suíte completa + cobertura | `uv run pytest` | algum teste falha ou a cobertura fica abaixo de 100% em qualquer métrica |
| Foco rápido em UI | `uv run pytest tests/test_app.py --no-cov` | algum fluxo de interface regride |
| Cobertura sem gate | `uv run pytest --no-cov` | algum teste falha (sem medir cobertura) |

> `flet.testing` exige host Flutter e não está disponível neste ambiente. Por isso a UI é testada com `FakePage` em `tests/test_app.py`, que simula `clean/add/update/show_dialog/pop_dialog/run_task/on_resize` e permite chamar handlers reais. A janela nativa Flet 1.1.5 foi validada manualmente com capturas reais (veja [`docs/assets/`](docs/assets/)).

As regras seguidas e o registro dos ciclos TDD estão em [`docs/testing/regras-de-testes.md`](docs/testing/regras-de-testes.md) e [`docs/testing/registro-tdd.md`](docs/testing/registro-tdd.md).

---

## 🏗 Stack

| Camada | Tecnologia |
|---|---|
| Linguagem | Python 3.13 |
| Interface | [Flet](https://flet.dev) 1.1.5 (Material Design 3) |
| Parsing de feeds | [feedparser](https://github.com/kurtmckee/feedparser) 6.0.14 |
| HTTP | [httpx](https://www.python-httpx.org/) 0.29.0 |
| Banco de dados | SQLite via `sqlite3` da stdlib — migrações versionadas e conexão com `RLock` |
| Testes | [pytest](https://pytest.org/) 9.2.0 + [pytest-cov](https://github.com/pytest-dev/pytest-cov) 7.1.0 |
| Servidor opcional | FreshRSS pela API Google Reader compatível |

O fluxo local é sempre: a interface Flet conversa com o contrato `ReaderBackend`; `LocalBackend` usa `HttpFetcher`, `parser` e `Storage` (SQLite no disco). No modo servidor, `FreshRssBackend` usa `FreshRssClient` via HTTP e mantém um cache em memória.

---

## 📁 Estrutura de pastas

<details>
<summary><b>Expandir árvore</b></summary>

```
leitor_rss/
├── src/
│   └── rss_reader/
│       ├── __init__.py          # versão do pacote
│       ├── __main__.py          # execução via `python -m rss_reader`
│       ├── app.py               # RssApp: UI Flet, layout desktop/compacto, diálogos e entrypoints
│       ├── ui_theme.py          # tokens visuais, paletas escura/clara e medidas do layout
│       ├── models.py            # dataclasses de domínio + normalização/filtro/formatação puros
│       ├── errors.py            # hierarquia RssError (erros de domínio exibíveis)
│       ├── parser.py            # parsing RSS/Atom com feedparser -> ParsedFeed
│       ├── fetcher.py           # busca HTTP segura com limites e bloqueio de rede privada
│       ├── storage.py           # SQLite local-first com migrações versionadas
│       ├── suggestions.py       # catálogo local opt-in (SuggestedFeed + SUGGESTED_FEEDS)
│       ├── opml.py              # importação/exportação OPML 2.0 (stdlib xml.etree)
│       ├── local_backend.py     # contrato ReaderBackend + LocalBackend + mensagens de status
│       ├── freshrss_client.py   # cliente HTTP da API Google Reader compatível do FreshRSS
│       └── freshrss_backend.py  # adapta o cliente FreshRSS ao contrato ReaderBackend
├── tests/
│   ├── conftest.py              # fixtures de XML RSS/Atom
│   ├── test_app.py              # testes de UI com FakePage (38 testes)
│   ├── test_suggestions.py      # catálogo e categorização automática (5 testes)
│   ├── test_opml.py             # exportação, parsing, limites e mensagens OPML (7 testes)
│   ├── test_models.py
│   ├── test_parser.py
│   ├── test_fetcher.py
│   ├── test_storage.py
│   ├── test_local_backend.py
│   ├── test_freshrss_client.py
│   ├── test_freshrss_backend.py
│   └── test_entrypoints.py
├── docs/
│   ├── arquitetura.md           # módulos, contratos, fluxos e schema SQLite
│   ├── adr/
│   │   └── 001-pesquisa-open-source-e-stack.md
│   ├── assets/                  # capturas reais da janela + ilustrações antigas
│   └── testing/
│       ├── regras-de-testes.md
│       └── registro-tdd.md
├── AGENTS.md                    # regras obrigatórias para agentes e contribuidores
├── pyproject.toml               # dependências, script `leitor-rss` e gate de cobertura 100%
├── uv.lock
└── README.md
```

</details>

---

## ❔ FAQ

**O app precisa de internet?**
No modo local, só para baixar/atualizar os feeds e abrir links de artigos. A leitura do que já está no SQLite funciona offline. O modo servidor precisa alcançar a instância FreshRSS configurada.

**Onde ficam meus dados?**
Em um SQLite no seu disco: `~/.leitor_rss/rss.sqlite` por padrão, ou o caminho definido em `LEITOR_RSS_DB`.

**A senha do FreshRSS é salva?**
Não. Ela fica apenas em memória durante a sessão e nunca é gravada em SQLite, logs ou mensagens de erro. Apenas URL e usuário do servidor são persistidos para preencher o diálogo na próxima vez.

**Por que o app abre no tema escuro?**
O tema escuro é o padrão do shell atual. O tema claro fica salvo em `app_settings` (`theme_mode = light`) e é restaurado nas próximas sessões; valores ausentes ou inválidos voltam ao escuro.

**Funciona em celular?**
O layout compacto (abaixo de 900 px lógicos) é coberto por testes de interação, mas o build mobile ainda não foi gerado nem validado. O código é um app Flet único.

**Tem tradução, "Ler depois" ou pastas temáticas?**
Não há tradução, "Ler depois" nem pastas temáticas editáveis. A barra lateral agrupa as fontes automaticamente por tema, mostra os não lidos por grupo e permite recolher/expandir cada grupo ou todos de uma vez; o estado recolhido é lembrado entre sessões, mas o usuário não edita nem renomeia grupos.

**O que são fontes sugeridas?**
É um catálogo local opt-in de 260 feeds em 26 temas (10 por tema), aberto pelo botão *Descobrir fontes* na barra lateral, e a mesma classificação alimenta o agrupamento automático da seção FONTES. Abrir o diálogo não consulta a rede nem assina nada; só a fonte em que você clicar em *Adicionar* é cadastrada, pelo mesmo `add_feed` do modo local ou do FreshRSS. Fontes já cadastradas aparecem como *Já adicionada*, e erros ficam visíveis no diálogo. O catálogo é estático e não há verificação automática de disponibilidade das URLs.

**Como importo ou exporto minhas assinaturas?**
Abra **Configurações → Fontes (OPML)**, informe o caminho do arquivo (padrão `~/leitor_rss.opml`) e clique em *Importar OPML* ou *Exportar OPML*. A exportação grava um OPML 2.0 com as fontes do modo ativo agrupadas por tema; a importação lê o arquivo, normaliza e deduplica as URLs e chama o backend ativo para cada fonte, mostrando quantas entraram e quais falharam. Pastas e títulos do arquivo não são preservados, e arquivos com `<!DOCTYPE`/`<!ENTITY`, acima de 1 MB ou com XML/URL inválidos são recusados.

**Tem atualização automática?**
Não. **Atualizar** é manual; não há refresh em segundo plano.

**Como conectar em um FreshRSS só acessível por túnel?**
Abra um túnel SSH local (ex.: redirecionando uma porta local para a porta do FreshRSS no servidor) e use `http://127.0.0.1:<porta>/api/greader.php`; `http://` é aceito apenas em loopback.

**Posso usar no navegador ou empacotar para desktop?**
O mesmo código Flet pode ser empacotado/servido pelo Flet CLI. Neste ambiente, só a janela desktop nativa (com `flet-desktop==1.1.5`) e os testes automatizados foram validados; builds web e mobile não foram.

---

## 🔒 Privacidade

**Local-first, sem telemetria.** Os dados de leitura, fontes, temas, imagens e favoritos ficam no SQLite do app. No modo servidor, o app só conversa com a URL do FreshRSS informada por você, usando HTTPS fora de loopback.

A senha de API do FreshRSS nunca é persistida; as únicas configurações salvas são `theme_mode`, `server_url`, `server_username` e `collapsed_categories`. A importação/exportação OPML lê e grava apenas o caminho de arquivo local informado, sem telemetria; os dados das fontes importadas seguem o backend ativo (SQLite local ou FreshRSS configurado). O `HttpFetcher` bloqueia endereços privados, loopback, link-local, reservados e multicast, revalida cada redirecionamento e limita tempo/tamanho das respostas.

---

## 🗺 Roadmap

**Concluído e coberto por testes**

- [x] Modo local com SQLite, migrações aditivas v1–v3 e leitura offline.
- [x] Cadastro, atualização, remoção e contagem de não lidos por fonte.
- [x] Visões Todas as notícias, Não lidos e Favoritos; filtro contextual *Somente não lidos*.
- [x] Busca sem acentos em título, resumo, fonte e temas.
- [x] Marcar lido/não lido, favoritar, marcar tudo como lido e abrir link.
- [x] Integração FreshRSS pela API Google Reader (com senha só em memória).
- [x] Tema escuro padrão e tema claro persistido entre sessões.
- [x] Catálogo opt-in de fontes sugeridas (*Descobrir fontes*) com 260 fontes em 26 temas, adição só após clique, estado *Já adicionada* e erros no diálogo.
- [x] Agrupamento automático das fontes assinadas por tema na barra lateral, com cabeçalhos recolhíveis por clique, não lidos por tema, botão *Recolher tudo*/*Expandir tudo* e estado recolhido persistido entre sessões.
- [x] Importação e exportação OPML 2.0 em Configurações → Fontes (OPML), com agrupamento por tema na exportação, normalização/deduplicação na importação, limites de segurança e relato de falhas por fonte.
- [x] Redesenho da interface com topbar, barra de status, sidebar, cartões e leitor; capturas reais em `docs/assets/`.
- [x] Suíte com 100% de cobertura em statements, branches, functions e lines.

**Pendente ou parcialmente validado**

- [ ] Validar integração real com FreshRSS em novas versões e cobrir escrita remota em ambiente de teste (as operações de escrita seguem cobertas só por mocks/cliente falso; a validação real de 24/12/2026 foi somente leitura).
- [ ] Reconectar automaticamente ao servidor FreshRSS sem redigitar a senha (exigiria cofre nativo; hoje não existe).
- [ ] Preservar pastas e títulos do OPML na importação e abrir seletor nativo de arquivos (hoje o campo é textual).
- [ ] Atualização automática periódica em segundo plano.
- [ ] Leitura do conteúdo completo do artigo (extração do HTML da página).
- [ ] Busca full-text offline com FTS5.
- [ ] Tradução de artigos (sem segundo motor de tradução).
- [ ] "Ler depois" e pastas inteligentes/temáticas.
- [ ] Revalidar periodicamente as URLs do catálogo de fontes sugeridas e ampliar a curadoria.
- [ ] Extensão de navegador e integração com FreshRSS.
- [ ] Builds web e mobile gerados e validados.
- [ ] Licença definida no repositório.

---

## 👋 Contribuindo

Projeto pessoal, mas contribuições são bem-vindas. Antes de abrir um PR, siga as regras de [`AGENTS.md`](AGENTS.md):

1. **TDD:** registre o comportamento observável, escreva o teste e rode para ver falhar (Red); depois implemente o mínimo (Green) e refatore.
2. **Cobertura 100%:** `uv run pytest` precisa passar com 100% em statements, branches, functions e lines — sem reduzir thresholds nem adicionar `pragma: no cover`.
3. **Testes de UI por interação + efeito visível:** clique/submeta pelos handlers reais e verifique o que muda na tela e nos argumentos enviados ao backend.
4. **Migrações SQLite aditivas e testadas** para qualquer mudança de esquema.
5. **Sem segredos:** nunca grave senhas, tokens ou credenciais reais em arquivos, testes, docs, logs ou commits.
6. **Commits:** um commit por intenção, assunto imperativo em inglês com até 50 caracteres, corpo em pt-BR quando necessário; nunca `git add -A` sem revisar.
7. **Documentação viva:** atualize README, ADRs, docs de arquitetura/testes e o registro TDD junto com o código.

```powershell
uv sync --python 3.13
uv run pytest
```

---

## 📚 Referências

| Tema | Link |
|---|---|
| Interface | [Flet](https://flet.dev) · [Material Design 3](https://m3.material.io/) |
| Parsing de feeds | [feedparser](https://github.com/kurtmckee/feedparser) |
| HTTP | [httpx](https://www.python-httpx.org/) |
| Banco local | [SQLite](https://www.sqlite.org/) |
| Servidor opcional | [FreshRSS](https://freshrss.org/) · [documentação da API mobile](https://freshrss.github.io/FreshRSS/en/users/06_Mobile_access.html) |
| Testes | [pytest](https://pytest.org/) · [pytest-cov](https://github.com/pytest-dev/pytest-cov) |
| Pesquisa open source | [`docs/adr/001-pesquisa-open-source-e-stack.md`](docs/adr/001-pesquisa-open-source-e-stack.md) |
| Arquitetura | [`docs/arquitetura.md`](docs/arquitetura.md) |
| Regras de teste | [`docs/testing/regras-de-testes.md`](docs/testing/regras-de-testes.md) |
| Registro TDD | [`docs/testing/registro-tdd.md`](docs/testing/registro-tdd.md) |

---

## 📜 Licença

Ainda não há arquivo `LICENSE` neste repositório e a licença do projeto não foi definida. As licenças das bibliotecas e referências avaliadas estão registradas em [`docs/adr/001-pesquisa-open-source-e-stack.md`](docs/adr/001-pesquisa-open-source-e-stack.md).

---

<div align="center">

**Leitor RSS** · seus feeds, suas regras, seus dados.

</div>
