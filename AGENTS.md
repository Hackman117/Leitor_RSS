# AGENTS.md — Leitor RSS

Guia para agentes de IA e pessoas contribuidoras. As regras abaixo vêm dos projetos irmãos (SOAA `regra-obrigatoria-de-testes.md`, `PROJECT_RULES.md`, `git-commits-akita.md` e `AGENTS.md` do Gerenciador-Financeiro) e são obrigatórias neste repositório.

## Produto

Leitor RSS/Atom em Python 3.13 com interface Flet 1.1.5, **local-first**, para desktop e mobile. Deve funcionar:

- **sem servidor:** feeds RSS/Atom assinados diretamente, persistidos em SQLite local;
- **com servidor:** integração com FreshRSS pela API Google Reader compatível, com senha de API apenas em memória.

A interface é em pt-BR e todos os erros exibíveis ao usuário também.

## Regras obrigatórias

1. **TDD:** para toda funcionalidade nova ou correção, primeiro registre o comportamento observável, escreva o teste e rode-o para confirmar que falha pelo motivo esperado (Red). Só então implemente o mínimo para passar (Green) e refatore mantendo tudo verde.
2. **Cobertura 100%:** todo código novo ou alterado deve ficar em 100% de statements, branches, functions e lines. O gate padrão (`uv run pytest`) exige `--cov-fail-under=100`. **Não** reduza thresholds, não adicione `pragma: no cover`/`exclude_lines` e não exclua código ativo para elevar o número. Se um ramo for inalcançável ou obsoleto, remova/refatore e teste o comportamento substituto.
3. **Testes de UI por interação + efeito visível:** clique/submeta pelo handler real e verifique o que muda na tela (texto, contador, seleção, navegação, diálogo, árvore renderizada) e, quando houver integração, os argumentos enviados ao backend/fábrica. Testar apenas "o botão existe" ou "o handler foi chamado" não basta.
4. **Erros e limites cobertos:** validação de entrada, duplicidade, falhas de rede/HTTP/autenticação/servidor, timeout, redirecionamento inválido, resposta grande, permissões/estado vazio, cancelamento e reconexão precisam de testes próprios.
5. **Migrações SQLite aditivas e testadas:** cada mudança de esquema é uma nova entrada em `_MIGRATIONS` em `storage.py`, preservando dados existentes; teste criação do zero, atualização a partir de versão anterior e idempotência.
6. **Pesquisa open source primeiro:** antes de implementar algo já resolvido por projeto mantido, avalie atividade, licença, dependências, testes, segurança e compatibilidade; prefira reaproveitar biblioteca/módulo pequeno quando reduzir risco; **não copie código sem cumprir licença e avisos**; inspecione código baixado antes de executar; registre em ADR (`docs/adr/`) o que foi adotado, adaptado ou rejeitado. Ver `docs/PROJECT_RULES.md:45` no SOAA e a ADR 001 deste repositório.
7. **Sem segredos:** nunca grave senhas, tokens, chaves ou credenciais reais em arquivos, testes, docs, commits, logs ou mensagens. A senha do FreshRSS vive só em memória. Inspeções em servidor do usuário são somente leitura e não devem extrair credenciais. Use placeholders em exemplos.
8. **Documentação viva:** README, ADR, regras de teste e registro TDD devem refletir o código real, incluindo limitações e o que não foi validado. Não documente recursos inexistentes como prontos.
9. **Comunicação em pt-BR:** clara e curta, separando fato observado, inferência, risco e próximo passo.

## Comandos

```powershell
uv sync --python 3.13                 # instalar ambiente
uv run leitor-rss                     # executar desktop
uv run python -m rss_reader           # alternativa via módulo
uv run pytest                         # suíte completa + gate 100% (padrão)
uv run pytest tests/test_app.py --no-cov   # foco rápido durante o ciclo TDD
```

- No PowerShell, avisos do `uv` em stderr podem fazer o comando parecer erro mesmo com o pytest passando (exit 0). Confira o resumo e, se preciso, rode via `cmd /c "uv run pytest -q 2>nul & echo EXIT=%ERRORLEVEL%"`.
- `flet.testing` exige host Flutter e não está disponível neste ambiente; a UI é testada com `FakePage` (`tests/test_app.py`), que simula `clean/add/update/show_dialog/pop_dialog/run_task/on_resize` e permite chamar handlers diretamente.

## Git e commits

- Um commit por intenção (ex.: docs, core, UI, testes, build), revisando cada arquivo antes de `git add` (nunca `git add -A` sem revisar; `.venv`, `.coverage`, `.pytest_cache`, `__pycache__` ficam fora via `.gitignore`).
- Assunto **imperativo em inglês, ≤ 50 caracteres** (ex.: `Add FreshRSS backend tests`). Corpo, se necessário, em pt-BR explicando o porquê e o que foi verificado.
- Branch principal: `main`. **Nunca** fazer force push em `main`.
- Identidade local usada neste projeto: `Hackman117 <Hackman117@users.noreply.github.com>`.
- Remoto: `git@github.com:Hackman117/Leitor_RSS.git` (se a chave SSH do GitHub não estiver configurada na máquina, use HTTPS ou configure a chave antes do push).

## Estrutura

- `src/rss_reader/`: código de produção (13 arquivos, `app.py` concentra a UI, `ui_theme.py` os tokens/paletas e `suggestions.py` o catálogo opt-in de fontes sugeridas; `freshrss_client.py`/`freshrss_backend.py` são o modo servidor).
- `tests/`: testes pytest; `conftest.py` traz fixtures de XML RSS/Atom.
- `docs/`: ADR, regras de testes, registro TDD e arquitetura.
- `pyproject.toml`: dependências, script `leitor-rss` e configuração do gate de cobertura.

## Definição de pronto (checklist de merge)

- [ ] Critério de aceite observável descrito antes da implementação.
- [ ] Teste escrito primeiro, visto falhando (Red) e depois passando (Green).
- [ ] Interação e efeito visível cobertos para cada controle novo/alterado.
- [ ] Caminhos felizes, validações, erros e limites cobertos.
- [ ] `uv run pytest` verde com 100% nos quatro indicadores, sem exclusões novas.
- [ ] Documentação e registro TDD atualizados (incluindo limitações).
- [ ] Nenhum segredo ou artefato gerado adicionado ao Git.
