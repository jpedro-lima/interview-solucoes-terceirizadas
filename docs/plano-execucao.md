# Plano de execução: RotaCerta

## Padrões de desenvolvimento

| O quê | Idioma |
|---|---|
| **Código:** arquivos, pastas, classes, funções, variáveis, componentes e variáveis de ambiente | **Inglês** |
| **Dados:** tabelas e colunas do banco, campos JSON e parâmetros de query da nossa API | **Português**, com os mesmos nomes da API externa |
| **Rotas** (caminho da URL), como `/api/entregas` e `/api/painel/resumo` | **Português** |
| **O que o usuário lê:** interface web, mensagens de erro e logs | **Português** |
| **Valores vindos da API externa** (`status`, `tipo` da ocorrência) | Gravados como chegam; a interface mostra rótulos em português |

Exemplos:
- Código: `deliveries = Table("entregas", metadata, Column("codigo_rastreio", …))`, `async def list_deliveries(…)`, `class Delivery(BaseModel): codigo_rastreio: str`, `RC_PASSWORD`.
- Contrato: `GET /api/entregas?busca=jundiai&ordenar=-atualizado_em` → `{"itens": [{"codigo_rastreio": "RC…"}]}`; erro → `{"erro": "nao_encontrada", "mensagem": "Entrega não encontrada."}`.
- Log: `Monitoramento: +3 novas · 5 atualizadas`.

Como os nomes de dados são os da API externa em todo o caminho (API externa → banco → nossa API → front), não há camada de tradução de campos.

### Qualidade do código Python (`rotacerta-console/`)

| Ferramenta | Configuração (no `pyproject.toml`) |
|---|---|
| Ruff (lint e formatação) | `line-length = 100`, `target-version = "py313"`. Regras `E`, `W`, `F`, `I`, `UP`, `B`, `SIM`, `C4`, `N`, `RUF`, `ASYNC`, `DTZ`, `T20`, `ERA` e `FAST` |
| Mypy | `strict = true`, com o plugin `pydantic.mypy` |

- As ferramentas ficam no grupo `dev` (`uv add --dev ruff mypy`) e não entram na imagem Docker, que usa `--no-dev`.
- **Todo passo da execução termina com zero erros** em `uv run ruff format --check`, `uv run ruff check` e `uv run mypy`. Não há pre-commit nem CI.
- As regras que mais pesam aqui:
  - `ASYNC`: nada bloqueante dentro das tarefas do event loop;
  - `DTZ`: datas sempre com fuso;
  - `T20`: sem `print`, só o logger;
  - `ERA`: sem código comentado.
- A arquitetura é em camadas: controllers, schemas, models e services (ver 1.1).

### Qualidade do código TypeScript (`rotacerta-front/`)

| Ferramenta | Configuração |
|---|---|
| TypeScript | `tsc -b`, rodado pelo `npm run build`, com as opções do template do Vite (`noUnusedLocals`, `noUnusedParameters`…) |
| Oxlint | `.oxlintrc.json` do template. A regra `react/only-export-components` fica desligada só em `src/components/ui/**`, gerado pelo shadcn |

- **Todo passo da execução termina sem erros nem avisos** em `npm run build` e `npm run lint`.
- O build separa o JavaScript em três arquivos (`react`, `vendor` e o código do app, via `codeSplitting` no `vite.config.ts`). Num arquivo só, ele passava dos 500 kB e o Vite avisava. As bibliotecas mudam menos que as páginas e continuam no cache do navegador entre as versões.
- Não há formatador.

---

Painel de consulta das entregas da **Atacadista Vasconcelos Ltda.** A nossa API varre a API do portal RotaCerta, grava tudo num banco próprio e serve o front. O front conhece apenas a nossa API.

Referências: [analise-rotacerta.md](analise-rotacerta.md) (análise do portal), [relatorio-sondagem.md](relatorio-sondagem.md) (comportamento medido da API externa) e [sondagem.sh](sondagem.sh) (script da sondagem).

## Visão geral

```
rotacerta/
├── rotacerta-console/    # API FastAPI (seção 1.0)
├── rotacerta-front/      # React + Vite + shadcn/ui (seção 3.0)
├── nginx/                # Dockerfile (build do front + nginx), nginx.conf, generate-cert.sh e cert/ (seção 3.2)
├── docs/                 # análise, sondagem, relatório e este plano
├── docker-compose.yml    # serviços api, db (postgres:15) e nginx
├── .env                  # fora do git
└── .env.example
```

| Decisão | Motivo |
|---|---|
| Tudo roda em Docker | Quem avaliar pode não ter Node nem Python instalados |
| Uma única empresa, com as credenciais da RotaCerta no `.env` | O painel é só de consulta: não há tela de login e a nossa API não tem autenticação própria |
| O front lê apenas o nosso banco | Se a API externa falhar, o front continua funcionando com os últimos dados. Os únicos erros que o front vê são os nossos |
| Cada entrega aparece uma única vez, e a atualização mais recente prevalece | O upsert usa `codigo_rastreio` e só sobrescreve quando o `atualizado_em` recebido é maior que o salvo |
| Indicadores vêm do `/v2/painel/resumo` externo | A cada ciclo gravamos uma cópia do resumo e servimos a mais recente. Não calculamos indicadores por SQL |
| Acesso só por HTTPS, na porta 443 | O nginx serve o front e repassa `/api` para a API, então tudo fica na mesma origem e dispensa CORS. A API não expõe porta (até o passo 3.5.2, publica `127.0.0.1:8000` só para o desenvolvimento). O banco expõe a 5432 só para o acesso por JDBC |

---

## 1.0 API (`rotacerta-console/`)

### 1.1 Stack e estrutura

- Projeto `uv` com Python 3.13 e pacote `rotacerta_console` em `src/`.
- Dependências no `pyproject.toml`:
  - `fastapi[standard]`, que já traz o `uvicorn` e o `httpx`;
  - mais `sqlalchemy` (o Core serve de query builder), `asyncpg`, `pydantic-settings` e `rich`, adicionados com `uv add`;
  - no grupo `dev`, `ruff` e `mypy` (ver os padrões de qualidade no topo).
- O uvicorn roda com **um único worker**, para que só exista um conjunto de tarefas de sincronização.
- **Arquitetura em camadas**, a mais comum em FastAPI: controllers, schemas, models e services. É um MVC sem a view: numa API pura não há HTML, e o que sai é o JSON definido pelos schemas.

```
rotacerta-console/
├── Dockerfile                     # python:3.13-slim + uv, `uv sync --frozen --no-dev`, uvicorn com 1 worker
├── pyproject.toml · uv.lock · .python-version
└── src/rotacerta_console/
    ├── main.py                    # app, lifespan, middleware de log, handler de ApiError, include_router
    ├── config.py                  # Settings lidas do .env e o fuso BRT (-03:00)
    ├── logger.py                  # rich: log por request recebida e por chamada externa
    ├── database.py                # engine async e conexão
    ├── models/                    # tabela + funções de leitura e gravação (seção 2.0)
    │   ├── metadata.py
    │   ├── addresses.py · deliveries.py · occurrences.py
    │   └── summaries.py · external_requests.py · sync_state.py
    ├── schemas/                   # contrato JSON da nossa API: Pydantic de entrada e saída
    │   ├── common.py              # paginação (PageParams) e data sem fuso lida como horário de Brasília
    │   ├── deliveries.py · occurrences.py · summary.py
    │   └── sync.py · external_requests.py · errors.py
    ├── controllers/               # HTTP: um APIRouter por grupo de rotas (ver 1.4)
    │   ├── deliveries.py          # /entregas e /entregas/{codigo_rastreio}/ocorrencias
    │   ├── dashboard.py           # /painel/resumo
    │   ├── sync.py                # /sincronizacao
    │   ├── external_requests.py   # /requisicoes e /metricas
    │   ├── dependencies.py        # o SyncOrchestrator do lifespan (app.state) como dependência
    │   └── errors.py              # ApiError e os handlers que põem todo erro em {erro, mensagem}
    └── services/                  # integração externa e tarefas em segundo plano
        ├── rotacerta/
        │   ├── client.py          # único ponto que fala com a API externa (ver 1.2)
        │   └── schemas.py         # Pydantic do JSON externo
        └── sync/                  # tarefas em segundo plano (ver 1.3)
            ├── orchestrator.py    # sobe e derruba as tarefas, decide o que fazer com cada falha e guarda o estado de /api/sincronizacao
            ├── common.py          # gravação das páginas (upsert) e contadores, compartilhados pelas tarefas
            ├── backfill.py        # carga inicial: das entregas mais antigas até T0, roda uma vez
            ├── monitor.py         # monitoramento: alterações a partir de T0, a cada 30s
            ├── history.py         # fila de histórico (detalhes) com prioridade sob demanda
            └── summary.py         # cópia do /v2/painel/resumo a cada ciclo do monitoramento
```

| Camada | Faz | Não faz |
|---|---|---|
| **Controller** (`controllers/`) | `APIRouter`: lê os parâmetros (`Annotated[..., Query()]`), chama models ou services e devolve schemas (`response_model`). Erros sobem como `ApiError(status, erro, mensagem)`, que o handler do `main.py` converte em `{"erro", "mensagem"}` | Escrever SQL ou chamar a API externa |
| **Schema** (`schemas/`) | Pydantic do JSON de entrada e saída: `DeliveryOut`, `DeliveryPage`, `DeliveryCreate`, `ErrorOut`… Valida a entrada, recorta a resposta e documenta o Swagger | Ter lógica além da validação |
| **Model** (`models/`) | Define a `Table` e as funções que leem e gravam nela: upserts, listagem com filtros e CRUD. Devolve linhas, ou `None` quando não encontra | Conhecer HTTP, os schemas da API ou a API externa |
| **Service** (`services/`) | Lógica que vai além de uma consulta: cliente da API externa, tarefas de sincronização e espera do detalhe sob demanda. Grava pelos models | Importar controllers ou os schemas da API |

- **Sentido das dependências:** controllers → schemas, models e services; services → models; schemas → models só para tipos de domínio (ex.: `SyncTask`, os valores da coluna `tarefa`); models → só `database` e `metadata`. Nenhuma camada importa a de cima.
- **Services só quando há lógica:** um controller que só lista ou edita chama o model direto, sem um service que apenas repasse a chamada.
- **Dois tipos de schema:** `schemas/` descreve a nossa API; `services/rotacerta/schemas.py` descreve o JSON da API externa.
- **Tradução no controller:** os models recebem parâmetros em inglês (`search`, `destination_state`, `updated_since`, `order_by`…). O controller recebe a entrada pelo schema, com os nomes em português da API externa (`busca`, `uf_destino`, `atualizado_desde`, `ordenar`…), e, depois que o Pydantic aceita o contrato, faz a tradução na chamada ao model.
- **Fuso `BRT` no `config.py`:** `schemas/` (entrada e saída de datas) e `services/` (datas enviadas à API externa) usam o mesmo `-03:00`. Ele fica no `config.py` porque services não importa `schemas/`.

### 1.2 Cliente da API externa (`services/rotacerta/`)

Implementa o que a sondagem mediu (ver [relatório](relatorio-sondagem.md#10-impacto-no-plano)).

| Aspecto | Regra |
|---|---|
| Headers | `x-rc-client: ${RC_CLIENT}` e `accept: application/json` em todas as chamadas, inclusive login e renovação |
| Timeout | `RC_TIMEOUT_SECONDS=15`. Cerca de 5% das respostas levam de 6 a 9 s |
| Sessão | Login na primeira chamada e token guardado em memória. O cookie `rc_rt` fica no cookie jar do `httpx` |
| Renovação | Antes do `exp`, quando faltarem menos de 20 s (o token dura 120 s), ou ao receber `401 token_expirado`/`token_invalido`. **Uma renovação por vez, protegida por lock**: reusar um `rc_rt` revoga a sessão |
| Fallback | Se a renovação devolver `401 sessao_invalida`, faz um novo login com `RC_LOGIN`/`RC_PASSWORD` |
| Rate limit | Limitador próprio com `RC_REQUESTS_PER_MINUTE=38`, compartilhado por todas as tarefas. Prioridade: **monitoramento > detalhe sob demanda > fila de histórico** (a carga inicial roda só na primeira subida). Os envios ficam espaçados em pelo menos 60/38 ≈ 1,6 s: sem isso, a fila de histórico gastava as 38 vagas em 15 s e o monitoramento e o sob demanda esperavam até 45 s. Um 429 pausa o limitador pelo `Retry-After`; nunca insistimos, porque cerca de 15 respostas 429 seguidas geram bloqueio de 300 s |
| Falhas intermitentes | Em 500, 502, 503, timeout ou erro de rede: até `RC_MAX_ATTEMPTS=3` tentativas, esperando 1 s e depois 2 s. O 502 vem em HTML: não tentar ler como JSON |
| Erros sem nova tentativa | `400 cliente_nao_suportado` ou `401 credenciais_invalidas`: erro de configuração, registrado no log. **Na subida**, o `lifespan` faz o login antes de aceitar requisições: erro de configuração aborta a subida e o container para (`restart: on-failure:3`). Se a API externa só estiver fora do ar, a nossa sobe mesmo assim, com um aviso no log. **Com a API rodando**, o cliente só repassa o erro, sem bloqueio próprio (as credenciais só mudam recriando o container), e o orquestrador decide quando travar (ver *Erro de configuração* na 1.3). `400 parametro_invalido`: bug nosso, apenas registra no log |
| Registro | **Cada tentativa** vira uma linha em `requisicoes_externas` (`rota`, `metodo`, `status`, `duracao_ms`, `sucesso`, `erro`, `tentativa`, `formato`) e uma linha no log do terminal. `sucesso` = status 2xx |
| Itens obrigatórios | Os da lista do enunciado: código, nota fiscal e pedido, destinatário (nome, cidade, UF), origem (cidade, UF), carga (peso, volumes, valores), situação (status, previsão, `entregue_em`), datas do portal e ocorrências (tipo, descrição, local, data e hora). **A chave tem que vir**; o valor pode ser nulo onde a coluna aceita nulo. Cada item aceita os nomes de `RC_CAMPO_<ITEM>` no `.env` (ver 1.6), e o `model_dump` devolve sempre o nosso nome: uma renomeação na API externa não muda o banco nem a nossa API. Se a resposta trouxer mais de um nome aceito, vale o primeiro da lista |
| Demais dados | `ultima_ocorrencia` é opcional: se não vier, fica nula. Chaves que o schema não conhece (como `canal_venda`, desde 06/12) são ignoradas. O resumo é gravado como chega |
| Mudança de formato | Toda resposta 2xx de listagem e de detalhe é comparada com o schema, e a diferença vai para a coluna `formato`: `{faltando, novos, variaveis}`. `faltando` são os itens que não vieram com nenhum nome aceito, `novos` são as chaves desconhecidas e `variaveis` traz, para cada obrigatório faltando, a variável do `.env` e o valor atual dela. No terminal, um aviso só quando o formato de uma rota muda. **Obrigatório faltando** (ou com tipo errado): `FormatError` (`formato_invalido`), nada é gravado e os cursores não andam. A correção é acrescentar o nome novo na variável e recriar o container (`docker compose up -d api`); os cursores recuperam o que ficou para trás |

### 1.3 Sincronização (`services/sync/`)

**Execução.** As três tarefas (carga inicial, monitoramento e fila de histórico) são `asyncio.Task` criadas no `lifespan`:
- rodam no mesmo event loop do uvicorn, sem threads nem processo separado;
- todo o trabalho é espera de rede e de banco (`httpx` e `asyncpg` são assíncronos), então uma tarefa esperando não trava as outras nem as requests do front;
- o estado compartilhado (limitador, lock da renovação, fila sob demanda e estado da sincronização) usa as primitivas do asyncio (`Lock`, `Queue` e `Event`), sem precisar de proteção entre threads;
- no desligamento, o `lifespan` cancela as tarefas.

Cuidado decorrente: nenhuma chamada bloqueante (I/O síncrono ou `time.sleep`) dentro das tarefas, porque ela pararia o event loop inteiro.

Os cursores ficam no banco (tabela `sincronizacao`), então reiniciar o container retoma de onde parou.

```
atualizado_em →   out/05 ─────────────────────────── T0 ──────────── agora
carga inicial:    ─────────────────────────────────►│ para aqui
monitoramento:                                      │◄── a cada 30s, a partir do último visto
```

**T0** é o momento da primeira subida, gravado no banco. A carga inicial cobre tudo antes de T0 e o monitoramento cobre tudo a partir de T0. Uma entrega atualizada enquanto a carga inicial ainda roda passa a ter `atualizado_em` posterior a T0, e o monitoramento a pega.

**Tamanho da página.** Pedimos `por_pagina=50`, mas desde 05/12/2026 a API externa devolve no máximo 20, sem aviso (a sondagem tinha medido 50). Por isso a última página é sempre a que tem `pagina >= total_paginas` na resposta, nunca a que vem com menos itens do que o pedido.

**Carga inicial** (`backfill.py`, das mais antigas até T0). Roda uma única vez e leva cerca de 3 min (cerca de 97 páginas de 20).
- Pede `GET /v2/entregas?ordenar=atualizado_em&por_pagina=50&atualizado_desde=<carga_inicial_cursor>` sempre na página 1. **Avança por cursor, não pelo número da página**: com paginação por número, uma entrega já lida que fosse atualizada iria para o fim da lista e empurraria uma entrega não lida para uma página já vista, e ela ficaria perdida.
- Grava as entregas da página e faz `carga_inicial_cursor = atualizado_em do último item`.
- O filtro inclui o próprio limite, então os itens da fronteira se repetem; o upsert absorve.
- Se o cursor não avançar (uma página inteira com o mesmo `atualizado_em`), pede a página 2 com o mesmo cursor, e assim por diante.
- Para quando a página vier vazia, quando for a última (`pagina >= total_paginas`) ou quando `carga_inicial_cursor >= T0`. Então marca `carga_inicial_concluida`.

**Monitoramento** (`monitor.py`, alterações a partir de T0). Roda a cada `SYNC_INTERVAL_SECONDS=30` ou quando chamado por `POST /api/sincronizacao`.
- Pede `GET /v2/entregas?ordenar=-atualizado_em&por_pagina=50&atualizado_desde=<monitoramento_cursor − SYNC_MARGIN_SECONDS>` e segue as páginas até a última (`pagina >= total_paginas`). Na primeira execução, `monitoramento_cursor = T0`.
- Grava as entregas. Só no fim de um ciclo completo faz `monitoramento_cursor = maior atualizado_em visto`; se o ciclo falhar no meio, o cursor não avança.
- No mesmo ciclo, faz `GET /v2/painel/resumo` e grava a cópia (`sincronizado_em` = horário do ciclo). O resumo roda depois que o cursor é salvo: se ele falhar, as entregas do ciclo continuam valendo.
- Datas enviadas sempre com offset (`-03:00`).

**Upsert de entregas**, usado pela carga inicial, pelo monitoramento e pela fila de histórico:
- Insere a entrega se ela não existe. Se existe, só atualiza quando o `atualizado_em` recebido é maior que o salvo.
- Grava a `ultima_ocorrencia` em `ocorrencias`, sem duplicar. Assim o detalhe já mostra algo antes do histórico completo.
- Devolve contadores (novas, atualizadas, sem mudança) para o log.
- **Uma transação curta por entrega.** Com uma transação por página, a carga inicial e o monitoramento gravando ao mesmo tempo travavam os mesmos endereços em ordens diferentes e entravam em deadlock. Como o upsert é idempotente, uma página interrompida é só relida.

**Fila de histórico** (`history.py`). Na primeira subida são cerca de 2.300 detalhes. **Medido em 06/12: cerca de 20 por minuto, ou seja, perto de 2 h.** As 38 vagas por minuto são divididas com o monitoramento, o resumo e as renovações (~4 por minuto), e cerca de 16% das tentativas de detalhe são 5xx, que gastam vaga e esperam 1 a 2 s antes de repetir. Depois disso, umas poucas chamadas por minuto.
- Pendente = `historico_em IS NULL OR historico_em < atualizado_em`.
- Ordem: os pendentes do mais recente para o mais antigo (`atualizado_em DESC`), lidos em lotes de 50. Um código sai do lote antes da busca: se ela falhar, ele volta num lote seguinte e não trava a fila.
- `GET /v2/entregas/{codigo}` → upsert da entrega → insere as ocorrências que faltam (`ON CONFLICT DO NOTHING`) → `historico_em = atualizado_em` **da própria linha** depois do upsert. Assim uma edição local mais nova que o detalhe não fica pendente para sempre.
- Um 404 também marca `historico_em`. Isso cobre entregas criadas pelo nosso CRUD, que não existem lá fora, e evita repetir a busca para sempre.
- Sem pendentes, a tarefa dorme 5 s.

**Sob demanda.** Se o histórico de uma entrega estiver pendente, `GET /api/entregas/{codigo_rastreio}` busca o detalhe numa chamada própria, com a prioridade `sob_demanda` no limitador (acima da fila de histórico), e espera até `SYNC_ON_DEMAND_WAIT_SECONDS=5`. Dois pedidos do mesmo código geram uma só chamada. Depois responde com o que estiver no banco, com ou sem o histórico; a busca continua em segundo plano.

**Erro de configuração com a API rodando** (`orchestrator.py`). Como as credenciais só mudam recriando o container, esse erro não se resolve sozinho:
- o primeiro `ConfigurationError` de qualquer tarefa pausa **todas** as tarefas por 60 s (`estado: pausada`). Erros que chegam durante a pausa não contam de novo, porque várias tarefas falham juntas;
- passada a pausa, as tarefas tentam de novo. Uma chamada bem-sucedida zera a contagem;
- no **3º erro seguido** (cerca de 2 min), a sincronização fica `travada`. As tarefas param, o log mostra um erro mandando corrigir o `.env` e subir a API de novo (`docker compose up -d api`) e `POST /api/sincronizacao` responde `503 sincronizacao_travada`;
- travada, a nossa API continua servindo o banco: listagem, painel e CRUD funcionam, e o detalhe responde sem esperar o histórico sob demanda;
- só sai desse estado subindo a API de novo.

**Estado** (`GET /api/sincronizacao`), no formato `{estado: "ativa" | "pausada" | "travada", erro: {erro, mensagem, desde} | null, carga_inicial: {cursor, concluida}, monitoramento: {cursor, ultimo_ciclo_em, novas, atualizadas, sem_mudanca}, historico: {pendentes, total}, formato: {<rota>: {faltando, novos, variaveis}}, sincronizado_em, erros_recentes}`. O `formato` traz o último formato diferente do esperado em cada rota, para corrigir o `.env` sem procurar no log. O `sincronizado_em` é o horário do último ciclo do monitoramento bem-sucedido.

Valores da coluna `tarefa` em `requisicoes_externas`: `carga_inicial`, `monitoramento`, `historico`, `sob_demanda`, `resumo` e `sessao`.

### 1.4 Endpoints da nossa API (prefixo `/api`)

- **Erros:** o formato é o mesmo da API externa, `{"erro": "<codigo>", "mensagem": "<texto em português>"}`, inclusive nos erros do próprio FastAPI:
  - parâmetro fora do contrato: `422 parametro_invalido`, com os nomes dos parâmetros na mensagem (ex.: `Parâmetros inválidos: pagina, por_pagina.`). O Swagger documenta o 422 com o `ErrorOut`;
  - rota inexistente: `404 rota_nao_encontrada`; método errado: `405 metodo_nao_permitido`; exceção não tratada: `500 erro_interno`, com o traceback só no log;
  - os erros de cada rota (`404 nao_encontrada`, `503 sincronizacao_travada`) sobem como `ApiError`.
- **Swagger:** em `/api/docs`, ou seja, `https://127.0.0.1/api/docs`, configurado com `docs_url` e `openapi_url` sob o prefixo `/api`. O CRUD é feito por ele.

| Método e rota | O que faz |
|---|---|
| `GET /entregas` | Lista a partir do banco, com paginação própria e os mesmos nomes de parâmetros da API externa: `busca`, `status`, `uf_destino`, `atualizado_desde`, `ordenar` (`-criado_em` é o padrão; também `criado_em`, `-atualizado_em` e `atualizado_em`), `pagina` e `por_pagina` (padrão 20, máximo 100). Resposta: `{itens, pagina, por_pagina, total, total_paginas, sincronizado_em}`. |
| `GET /entregas/{codigo_rastreio}` | Detalhe com `ocorrencias` (cada uma com `id`, para o DELETE), a partir do banco, buscando o histórico sob demanda. `historico_pendente: true` avisa o front que as ocorrências podem estar incompletas (passaram os 5 s sem o histórico). `404 nao_encontrada` se a entrega não existir. Toda entrega traz também `historico_em`. |
| `POST /entregas` | Cria a entrega só no nosso banco e responde `201` com o detalhe. Corpo (`DeliveryCreate`): todos os itens obrigatórios da 1.2, menos as datas do portal, que o servidor grava (`criado_em = atualizado_em = agora`). `entregue_em` é obrigatório com status `entregue` e vazio nos demais, como na API externa. Código e UFs vão para maiúsculas, a UF tem que ser uma das 27, e campo desconhecido dá 422. `409 ja_existe` se o código já existir. O `historico_em` fica vazio até a busca do histórico receber 404 lá fora. |
| `PUT /entregas/{codigo_rastreio}` | Substitui todos os campos (o mesmo corpo do POST, sem o código) e grava `atualizado_em = agora`. Assim a edição local vale até a API externa mandar algo mais novo. 404 se a entrega não existir. |
| `DELETE /entregas/{codigo_rastreio}` | Exclusão física, com as ocorrências (`204`). Se a entrega voltar a mudar lá fora, o monitoramento a recria. 404 se não existir. |
| `GET` e `POST /entregas/{codigo_rastreio}/ocorrencias`, `DELETE /entregas/{codigo_rastreio}/ocorrencias/{id}` | Ocorrências da entrega; 404 se a entrega não existir. O POST (`201`) exige `tipo` (um dos 12 conhecidos), `descricao`, `local` e `ocorrido_em` (sem fuso, vale Brasília), e dá `409 ja_existe` para o mesmo tipo no mesmo horário. Uma ocorrência nova não muda o status nem o `atualizado_em` da entrega: o status muda pelo PUT. |
| `GET /painel/resumo` | A cópia mais recente do resumo, como veio da API externa, com `sincronizado_em`. Se ainda não houver cópia, devolve tudo zerado e `sincronizado_em: null`. |
| `GET /sincronizacao` | Estado da sincronização (ver 1.3). |
| `POST /sincronizacao` | Dispara um ciclo do monitoramento na hora e devolve `202 {iniciado: true}`. Se já houver um rodando, devolve `202 {iniciado: false}` sem iniciar outro. Com a sincronização travada, devolve `503 sincronizacao_travada`, com a causa na `mensagem`. |
| `GET /requisicoes` | Log das chamadas à API externa, da mais recente para a mais antiga, com paginação (`pagina`, `por_pagina`): `{itens, pagina, por_pagina, total, total_paginas}`, cada item com o `formato` da resposta (ver 1.2). Filtros: `sucesso`, `tarefa`, `rota`, `status`, `desde` e `faltando` (`true`: só as respostas em que faltou algum item, para achar quando a API externa mudou). |
| `GET /metricas` | `{total, sucesso, falha, por_rota: [{rota, total, sucesso, falha}]}`, calculado por SQL sobre `requisicoes_externas`. |

Os filtros de `GET /entregas` seguem a API externa com duas diferenças:
- sem `status`, a resposta traz todos os status (o valor `todas` não existe);
- `busca` procura no código, na nota fiscal, no pedido, no nome do destinatário **e nas cidades de destino e de origem**, que a API externa não pesquisa.

### 1.5 Logs (`docker compose logs -f api`)

Os logs são em português.
- **Request recebida:** uma linha com método, rota, status colorido e duração.
- **Chamada externa:** uma linha recuada com método, endpoint, status, duração e número da tentativa. Avisos em amarelo para 429 e 5xx.
- **Resumo de cada ciclo:** `Monitoramento: +3 novas · 5 atualizadas · 12 sem mudança · histórico 820/1605`.
- **Mudança de formato:** um aviso quando o formato de uma rota muda, por exemplo `Formato da API externa mudou em GET /v2/entregas: faltando: itens[].destinatario.nome · novos: itens[].destinatario.cliente · edite RC_CAMPO_DESTINATARIO_NOME no .env (hoje: razao_social,nome)`.
- O token aparece mascarado e a senha nunca é registrada.

### 1.6 Variáveis do `.env` usadas pela API

| Variável | Padrão | Uso |
|---|---|---|
| `RC_BASE_URL`, `RC_LOGIN`, `RC_PASSWORD`, `RC_CLIENT` | (sem padrão) | Acesso à API externa |
| `RC_TIMEOUT_SECONDS` | 15 | Timeout por chamada |
| `RC_REQUESTS_PER_MINUTE` | 38 | Limitador próprio |
| `RC_MAX_ATTEMPTS` | 3 | Tentativas em 5xx, timeout e erro de rede |
| `SYNC_INTERVAL_SECONDS` | 30 | Intervalo do monitoramento |
| `SYNC_MARGIN_SECONDS` | 120 | Margem do `atualizado_desde` do monitoramento |
| `SYNC_ON_DEMAND_WAIT_SECONDS` | 5 | Espera do detalhe sob demanda |
| `RC_CAMPO_<ITEM>` | os nomes de hoje | Nomes aceitos para cada item obrigatório, separados por vírgula. São 24, de `RC_CAMPO_CODIGO_RASTREIO` a `RC_CAMPO_OCORRENCIA_OCORRIDO_EM`; os blocos `destinatario`, `origem` e `ocorrencias` também têm a sua. Hoje `RC_CAMPO_DESTINATARIO_NOME=razao_social,nome` e `RC_CAMPO_PREVISAO_ENTREGA=previsao,previsao_entrega` |
| `POSTGRES_*` | (seção 2.4) | Conexão com o banco |

### 1.7 Ordem de implementação

| Passo | Entrega | Como verificar |
|---|---|---|
| 1.7.1 | Esqueleto: Dockerfile com uv, dependências e configuração do Ruff e do Mypy no `pyproject.toml`, `config`, `logger`, `main` e o banco no compose | `docker compose up api` sobe e `/api/docs` abre |
| 1.7.2 | Models: tabelas e funções de acesso (depende da seção 2.0) | Tabelas criadas na subida |
| 1.7.3 | Cliente externo: sessão, limitador, tentativas e registro | Ficar mais de 10 min rodando: renovações sem `sessao_invalida`, nenhum 429 em `requisicoes_externas` |
| 1.7.4 | Carga inicial, monitoramento e cópia do resumo | `count(*)` de `entregas` igual ao `total` externo; o monitoramento pega as entregas novas em até 30 s; simulando `credenciais_invalidas`, as tarefas param no 3º erro seguido, com o erro no log |
| 1.7.5 | Fila de histórico e detalhe sob demanda | Pendentes chegando a 0 (cerca de 2 h na primeira subida); o detalhe aberto ganha o histórico em até 5 s |
| 1.7.6 | Controllers e schemas de leitura: entregas, resumo e sincronização | Filtros e paginação via `/api/docs` |
| 1.7.7 | CRUD de entregas e ocorrências | Edição local sobrevive aos ciclos do monitoramento; 404 do detalhe marca `historico_em` |
| 1.7.8 | `/requisicoes` e `/metricas` | Totais iguais à contagem de linhas de `requisicoes_externas` |

Sondagem da API externa: concluída ([relatório](relatorio-sondagem.md)).

---

## 2.0 Banco de dados (PostgreSQL 15)

Princípio: o nosso CRUD valida a entrada com rigor (Pydantic), e o banco aceita o que a sincronização trouxer. Assim, um campo inesperado da API externa não quebra a sincronização. Os tamanhos das colunas vêm do [perfil medido na sondagem](relatorio-sondagem.md#8-perfil-dos-campos-1605-entregas).

Tabelas e colunas em português, com os nomes da API externa. No código, as variáveis que representam as tabelas ficam em inglês (`deliveries = Table("entregas", …)`).

### 2.1 Stack e criação do esquema

- SQLAlchemy 2, só o Core: cada arquivo de `models/` define a `Table` e as funções de acesso a ela, com o driver `asyncpg`. **Sem ORM e sem Alembic.**
- No `lifespan` da API: `CREATE EXTENSION IF NOT EXISTS unaccent` e `metadata.create_all`, que cria só o que ainda não existe.
- Para mudar o esquema: `docker compose down -v` apaga o volume, e a próxima subida recria as tabelas. A sincronização refaz a carga sozinha.
- Imagem `postgres:15`, porque o PostGIS não tem uso aqui.

### 2.2 Tabelas

```sql
CREATE TABLE enderecos (
  id      serial PRIMARY KEY,
  nome    varchar(120),                    -- nulo nas origens (centros de distribuição)
  cidade  varchar(80) NOT NULL,
  uf      char(2)     NOT NULL,
  UNIQUE NULLS NOT DISTINCT (nome, cidade, uf)
);

CREATE TABLE entregas (
  codigo_rastreio  varchar(20) PRIMARY KEY,
  nota_fiscal      varchar(20),
  pedido_cliente   varchar(30),
  destinatario_id  int NOT NULL REFERENCES enderecos,
  origem_id        int NOT NULL REFERENCES enderecos,
  peso_kg          numeric(10,2),
  volumes          int,
  valor_mercadoria numeric(12,2),
  valor_frete      numeric(12,2),
  status           varchar(30) NOT NULL,
  previsao_entrega date,
  entregue_em      timestamptz,
  criado_em        timestamptz NOT NULL,
  atualizado_em    timestamptz NOT NULL,
  historico_em     timestamptz               -- atualizado_em do último detalhe sincronizado; NULL = histórico pendente
);
CREATE INDEX ON entregas (atualizado_em);
CREATE INDEX ON entregas (criado_em);
CREATE INDEX ON entregas (status);

CREATE TABLE ocorrencias (
  id              bigserial PRIMARY KEY,
  codigo_rastreio varchar(20) NOT NULL REFERENCES entregas ON DELETE CASCADE,
  tipo            varchar(40) NOT NULL,
  descricao       varchar(200),
  local           varchar(100),
  ocorrido_em     timestamptz NOT NULL,
  UNIQUE (codigo_rastreio, tipo, ocorrido_em)
);
CREATE INDEX ON ocorrencias (codigo_rastreio, ocorrido_em DESC);

CREATE TABLE resumos (                     -- linha única: a cópia mais recente do /v2/painel/resumo
  id              smallint PRIMARY KEY CHECK (id = 1),
  sincronizado_em timestamptz NOT NULL,
  dados           jsonb NOT NULL
);

CREATE TABLE requisicoes_externas (
  id          bigserial PRIMARY KEY,
  criado_em   timestamptz  NOT NULL DEFAULT now(),
  tarefa      varchar(20)  NOT NULL,       -- carga_inicial | monitoramento | historico | sob_demanda | resumo | sessao
  metodo      varchar(8)   NOT NULL,
  rota        varchar(100) NOT NULL,       -- sem o código, ex.: /v2/entregas/{codigo}
  url         varchar(500) NOT NULL,       -- caminho + query string
  status      smallint     NOT NULL,       -- 0 = timeout ou erro de rede
  sucesso     boolean      NOT NULL,       -- status 2xx
  tentativa   smallint     NOT NULL,
  duracao_ms  int          NOT NULL,
  erro        varchar(200),                -- campo "erro" da resposta ou nome da exceção
  formato     jsonb                        -- {faltando, novos, variaveis}; nulo se a resposta veio como o schema espera
);
CREATE INDEX ON requisicoes_externas (criado_em DESC);

CREATE TABLE sincronizacao (               -- linha única: cursores da carga inicial e do monitoramento (ver 1.3)
  id                            smallint PRIMARY KEY CHECK (id = 1),
  t0                            timestamptz NOT NULL,
  carga_inicial_cursor          timestamptz,
  carga_inicial_concluida       boolean NOT NULL DEFAULT false,
  monitoramento_cursor          timestamptz,
  monitoramento_ultimo_ciclo_em timestamptz
);
```

### 2.3 Regras de gravação e leitura

- **Decisão:** `status` e `tipo` são texto livre no banco, sem enum nem CHECK. Os valores conhecidos são validados só no CRUD.
- **Endereço.** `INSERT … ON CONFLICT (nome, cidade, uf) DO UPDATE SET cidade = EXCLUDED.cidade RETURNING id` devolve o id da linha que já existe. As linhas de endereço nunca são editadas nem apagadas, porque várias entregas podem usar a mesma.
- **Entrega.** O upsert é `INSERT … ON CONFLICT (codigo_rastreio) DO UPDATE SET … WHERE entregas.atualizado_em < EXCLUDED.atualizado_em`. O retorno indica o que aconteceu:
  - `RETURNING (xmax = 0) AS inserida` separa as entregas novas das atualizadas;
  - se nenhuma linha voltar, a entrega já estava em dia.
- **Ocorrência.** `INSERT … ON CONFLICT DO NOTHING`. A `ultima_ocorrencia` da listagem e o histórico do detalhe passam pelo mesmo caminho.
- **`ultima_ocorrencia` na leitura.** Calculada com `LEFT JOIN LATERAL (… ORDER BY ocorrido_em DESC LIMIT 1)`, sem coluna própria.
- **Exclusão.** Excluir uma entrega apaga as ocorrências dela (`CASCADE`); os endereços ficam.
- **Busca.** `unaccent(coluna) ILIKE unaccent('%termo%')` no código, na nota fiscal, no pedido, no nome do destinatário e nas cidades de destino e de origem. Não há índice trigram, porque são cerca de 2 mil entregas.
- **Formatos.** Datas em `timestamptz`, devolvidas pela API no fuso `-03:00`, como na API externa. Valores `numeric` saem como número no JSON.
- **Retenção.** `requisicoes_externas` nunca é limpa; no máximo, cerca de 55 mil linhas por dia.

### 2.4 Docker e `.env`

```yaml
db:
  image: postgres:15
  environment:
    - POSTGRES_USER=${POSTGRES_USER}
    - POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
    - POSTGRES_DB=${POSTGRES_DB}
  ports:
    - "${POSTGRES_HOST_PORT}:5432"
  volumes:
    - db-data:/var/lib/postgresql/data
  healthcheck:
    test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
    interval: 5s
    timeout: 3s
    retries: 5
```

- A API só sobe depois que o banco estiver saudável (`depends_on: db: condition: service_healthy`). Ela conecta em `postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@${POSTGRES_HOST}:5432/${POSTGRES_DB}`.
- Redes: `database` liga o `db` à `api`, e `rotacerta` liga a `api` ao `nginx`. O nginx não enxerga o banco.
- Até o passo 3.5.2, o serviço `api` também publica `127.0.0.1:8000`, para o Swagger abrir durante o desenvolvimento. Depois disso, a entrada é só pelo nginx.
- `restart: on-failure:3` na `api`: se a subida falhar (por exemplo, credenciais erradas no `.env`), o Docker tenta de novo no máximo 3 vezes e desiste. Ver a seção 1.2.
- Variáveis: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST=db` e `POSTGRES_HOST_PORT=5432`.
- Acesso por JDBC na entrevista: `jdbc:postgresql://localhost:${POSTGRES_HOST_PORT}/${POSTGRES_DB}`, com o usuário e a senha do `.env`.

### 2.5 Ordem de implementação

| Passo | Entrega | Como verificar |
|---|---|---|
| 2.5.1 | Serviço `db` no compose e variáveis no `.env` e no `.env.example` | `docker compose up db` fica saudável e a conexão JDBC abre |
| 2.5.2 | `models/` e criação das tabelas no lifespan | Tabelas e `unaccent` criadas na subida; subir de novo não altera nada |
| 2.5.3 | Funções de acesso nos models: upserts, listagem com filtros, resumo, requisições e cursores | Repetir o upsert não duplica nada; um dado mais antigo não sobrescreve um mais novo |

---

## 3.0 Front (`rotacerta-front/`)

### 3.1 Stack e estrutura

- Projeto criado com Vite (`npm create vite@latest front -- --template react-ts`, pasta depois renomeada para `rotacerta-front/`), em **TypeScript**: Vite 8, React 19, TypeScript 7 e o Oxlint do template.
- shadcn/ui (`npx shadcn@latest init -t vite -b radix -p nova`): Tailwind 4, Radix e o preset Nova, com ícones lucide, fonte Geist e cor base `neutral`. O `cn` das classes vem do pacote npm `cn`, mantido pelo shadcn, que exige **Node ≥ 22** (o Vite 8 também).
- Mais cinco libs: `axios`, `react-router` 7 (modo declarativo), `@tanstack/react-query`, `date-fns` (formatação em pt-BR) e `@date-fns/tz` (datas sempre no horário de Brasília). O toast é o `sonner`, instalado pelo shadcn.
- **Dados da API:**
  - `src/api/axios.ts`: instância do axios com o prefixo `/api` e timeout de 15 s. Filtros vazios ficam fora da query string, e todo erro vira `ApiError` com `{erro, mensagem}` (sem resposta: `sem_conexao`; timeout: `tempo_esgotado`);
  - as chamadas e os hooks ficam em dois arquivos: `delivery.hooks.ts` (`useDeliveriesQuery`, `useDeliveryQuery`) e `sync.hooks.ts` (`useSyncStateQuery`, `useRefreshSyncMutation`, `useExternalRequestsQuery`, `useMetricsQuery`). Os tipos ficam em `types.ts`, com nomes em inglês e campos iguais aos do JSON (`type Delivery = { codigo_rastreio: string; … }`);
  - React Query cuida do cache e do polling de 30 s, configurado no `QueryClient` do `App.tsx`. Ficou no lugar de hooks próprios porque o polling muda de intervalo (sincronização a cada 10 s, detalhe a cada 3 s com o histórico pendente), o cabeçalho divide uma única consulta entre dois componentes, a página anterior fica na tela enquanto a nova carrega e o Atualizar recarrega todas as consultas.
- **Erros:** cada query declara a mensagem em `meta.errorMessage`, e o `QueryCache.onError` do `App.tsx` mostra o toast uma vez por busca que falhou (no React Query 5, o `useQuery` não tem `onError`). A mutation do Atualizar usa o próprio `onError`. O toast mostra a `mensagem` da API, e o id é o código do `erro`: consultas que falham juntas, e de novo a cada polling, atualizam o mesmo toast. O `errorMessage` só aparece num erro que não veio da API. 4xx não é repetido; sem conexão e 5xx ganham mais uma tentativa.
- **Filtros:** um Context puro do React (`FiltersProvider` no `App`). Os filtros de Entregas e de Requisições persistem ao navegar entre as páginas; recarregar o navegador volta ao padrão. Os campos têm os nomes dos parâmetros da nossa API (`busca`, `uf_destino`…) e vão direto para a query string. Mudar um filtro volta para a página 1.

```
rotacerta-front/          # sem Dockerfile: o build roda no nginx/Dockerfile
├── package.json · vite.config.ts · tsconfig.json · components.json (shadcn) · .oxlintrc.json
└── src/
    ├── api/              # axios.ts (instância e ApiError), delivery.hooks.ts, sync.hooks.ts e types.ts
    ├── components/       # ui/ (gerados pelo shadcn) + componentes do domínio
    ├── context/          # filters.ts (Context, padrões e useFilters) e FiltersProvider.tsx
    ├── pages/            # DeliveriesPage, RequestsPage
    ├── lib/              # formatação (data, moeda, peso), rótulos dos status, utils
    ├── App.tsx           # QueryClient, providers, layout e rotas
    └── main.tsx
```

### 3.2 Docker, nginx e HTTPS

- **Imagem:** um único Dockerfile, em `nginx/`, com build em dois estágios. O `npm run build` roda no `node:22-alpine` e o resultado vai para o `nginx:alpine`. O contexto do build é `nginx/`, e o código do front entra pelo contexto nomeado `front` (`additional_contexts: front: ./rotacerta-front` no compose, lido com `COPY --from=front`). O Dockerfile copia só os arquivos do build, cada um nomeado, então a `cert/` não entra na imagem. O compose tem um único serviço para isso, o `nginx`.

```
nginx/
├── Dockerfile            # node:22-alpine (build do rotacerta-front/) → nginx:alpine + openssl
├── nginx.conf            # HTTPS na 443, entrega a SPA e repassa /api para api:8000
├── generate-cert.sh      # gera o certificado autoassinado na subida, se ele faltar
└── cert/                 # certificado autoassinado, montado em /etc/nginx/cert (fora do git)
```

- **nginx:**
  - escuta só na **443 com SSL** e HTTP/2, publicada como `443:443` (porta fixa, sem variável no `.env`);
  - `server_name 127.0.0.1 localhost`: o endereço principal é o IP, e `localhost` também funciona;
  - entrega a SPA, devolvendo o `index.html` para qualquer rota, sempre revalidado (`no-cache`). Os arquivos de `/assets/` têm hash no nome e ficam em cache por 1 ano. Gzip ligado;
  - repassa `/api/` para `http://api:8000`. O nome `api` é resolvido no DNS do Docker a cada requisição: o nginx sobe mesmo com a API fora do ar e acompanha o IP novo quando o container dela é recriado;
  - se a API não responder, o próprio nginx devolve `502 {"erro": "api_indisponivel", "mensagem": "A API do painel não está respondendo."}`, no formato da nossa API, e o front mostra a `mensagem` como qualquer outro erro. Os erros que a API devolve passam como vieram.
- **Certificado autoassinado** na pasta `nginx/cert/`, montada no nginx em `/etc/nginx/cert`:
  - se `nginx/cert/rotacerta.crt` e `nginx/cert/rotacerta.key` não existirem, o `generate-cert.sh` (em `/docker-entrypoint.d`, que roda antes do nginx) os gera com `openssl` (CN `127.0.0.1`, SAN `IP:127.0.0.1` e `DNS:localhost`, validade de 365 dias). Um certificado que já existe não é refeito: para gerar de novo, apagar os dois arquivos e rodar `docker compose restart nginx`. A imagem do nginx não traz o `openssl`, que é instalado com `apk`;
  - os arquivos ganham o dono da pasta. Se o Docker criar a `nginx/cert/`, tudo fica do root; criada antes pelo usuário (`mkdir nginx/cert`), dá para apagar sem sudo;
  - os arquivos ficam fora do git.
- **Acesso:** `https://127.0.0.1` para o front e `https://127.0.0.1/api/docs` para o Swagger (`https://localhost` também funciona). O navegador avisa sobre o certificado autoassinado.
- **Desenvolvimento local (opcional):** `npm run dev` com o proxy do Vite apontando `/api` para `https://127.0.0.1` (`secure: false`), usando a API que roda no Docker.

### 3.3 Páginas

As rotas do front também ficam em português (`/entregas`, `/requisicoes`); os textos da interface, idem. A raiz `/` e qualquer rota desconhecida levam a `/entregas`.

**Layout geral.**
- O cabeçalho tem a navegação (Entregas, Requisições).
- Também mostra o status da sincronização, vindo de `GET /api/sincronizacao`: "Dados de HH:mm" (ou "dd/MM HH:mm" se não for de hoje) e, enquanto a fila de histórico tiver pendentes, "Histórico X/Y" (X = entregas com o histórico em dia). Esse status é consultado a cada 10 s enquanto houver pendentes ou a sincronização estiver pausada, e a cada 30 s no resto do tempo.
- Com `estado: pausada`, mostra o aviso "Reconectando à API externa", em âmbar, ao lado do horário. Com `estado: travada`, mostra uma faixa vermelha (`Alert` do shadcn) logo abaixo do cabeçalho, na largura toda, com a `mensagem` do erro, o horário em que travou e a correção (`.env` e `docker compose up -d api`), e desabilita o botão Atualizar; os dados do banco continuam na tela.
- O botão **Atualizar** chama `POST /api/sincronizacao`, que só dispara o ciclo. O ícone gira até o `sincronizado_em` mudar (no máximo 20 s, consultando a cada 1 s), e então todas as queries são invalidadas. Vale também para `{iniciado: false}`, quando já havia um ciclo rodando.

**Sem página de Painel**, por decisão do usuário (08/12). A API continua copiando o resumo da RotaCerta e servindo `GET /api/painel/resumo`, que o front não usa.

**Entregas (`/entregas`).**
- Um card grande, que é só o contêiner ("Planilha de entregas"), com os filtros no topo, a tabela no meio e, no rodapé, a mesma paginação das Requisições ("Página X de Y · N entregas"). 20 linhas por página.
- **Tabela** com aparência de planilha (grade em todas as células e cabeçalho destacado). Colunas: código, nota fiscal, destinatário, destino (cidade/UF), status, previsão e atualização. Os demais campos ficam no detalhe.
- **Atualização** em texto relativo: "agora" (menos de 1 min), "há 6 min", "há 2 h", "há 3 dias". Vem do `formatDistanceToNowStrict` do date-fns, com o locale pt-BR e minutos e horas abreviados, calculado cada vez que a tabela é desenhada. A data completa aparece ao passar o mouse. Sem relógio próprio, por decisão do usuário (08/12): se o polling não trouxer nada novo, o texto só anda quando a tabela for desenhada de novo.
- **Filtros (no Context):**
  - busca, o único campo livre, aplicada com Enter (a API procura no código, na nota fiscal, no pedido, no destinatário e nas cidades, sem acento);
  - status e UF de destino em select;
  - ordenação em select: criação ou atualização, mais recentes ou mais antigas.

  "Limpar filtros" volta ao padrão. Sem "atualizado desde" na tela, por decisão do usuário; a API continua aceitando `atualizado_desde`.
- **Polling** a cada 30 s. Enquanto a página nova carrega, a anterior fica na tela, esmaecida.
- **Detalhe:** clicar numa linha (ou no código, pelo teclado) abre um painel lateral (`Sheet` do shadcn), que busca `GET /api/entregas/{codigo_rastreio}`.
  - Seções: identificação, destinatário e origem, carga, situação e datas.
  - Por último, a linha do tempo das ocorrências, da mais recente para a mais antiga.
  - Com `historico_pendente: true`, mostra o aviso "Histórico ainda sendo buscado na RotaCerta" e consulta o detalhe a cada 3 s até o histórico chegar.

**Requisições (`/requisicoes`).**
- `GET /api/metricas`: uma linha de quatro cards (total, sucesso, falha e taxa de falha) e, abaixo, o **Relatório por rotas**: a tabela por rota com os mesmos números, num `Collapsible` do shadcn que começa fechado.
- `GET /api/requisicoes`: o log fica num card grande, que é só o contêiner, com os filtros no topo e a paginação no rodapé ("Página X de Y · N requisições", com primeira, anterior, próxima e última). Dentro dele, **um card por tentativa, um por linha** (20 por página, da mais recente para a mais antiga), com as colunas alinhadas entre os cards (quando, status, chamada e duração) e todos os campos:
  - método e rota;
  - selo do status com ícone e texto: verde para 2xx, âmbar para 4xx, vermelho para 5xx e para 0 ("Sem resposta": timeout ou erro de rede);
  - tarefa, número da tentativa e id;
  - data com segundos e duração;
  - URL decodificada;
  - `erro`, quando houver;
  - `formato`, quando houver (faltando, novos e a variável do `.env` a editar).
- Filtros (no Context): sucesso, status HTTP (lista fixa com os que a sondagem mediu), rota (as de `/api/metricas`) e "só com item obrigatório faltando". "Limpar filtros" volta ao padrão. Sem filtro por tarefa nem por data na tela, por decisão do usuário; a API continua aceitando `tarefa` e `desde`.

**Sem telas de CRUD.** Criar, editar e excluir é pelo Swagger em `/api/docs`.

### 3.4 Convenções visuais

- Tema padrão do shadcn, **só claro**; os temas serão trocados depois.
- Formato pt-BR: datas `dd/MM/yyyy HH:mm`, sempre no horário de Brasília (como a API devolve), qualquer que seja o fuso do navegador; moeda `R$` e peso em `kg`.
- Rótulos de status iguais aos do portal: Aguardando coleta, Coletada, Em transferência, Saiu para entrega, Entregue, Com ocorrência, Devolvida, Cancelada.
- Erros da nossa API aparecem como notificação (toast do shadcn, `sonner`, sempre claro), com a `mensagem` da resposta. Com a API fora do ar, a mensagem é a do JSON que o nginx devolve (ver 3.2).
- Selo de status com as cores agrupadas pela situação, sempre com o rótulo escrito:
  - cinza: aguardando coleta e coletada;
  - azul: em transferência e saiu para entrega;
  - verde: entregue;
  - âmbar: com ocorrência;
  - vermelho: devolvida e cancelada.

### 3.5 Ordem de implementação

| Passo | Entrega | Como verificar |
|---|---|---|
| 3.5.1 | Projeto Vite + Tailwind + shadcn + libs, com layout e rotas | `npm run dev` mostra as 3 páginas vazias |
| 3.5.2 | Dockerfile, nginx, certificado e proxy do `/api`; tirar do compose a porta `127.0.0.1:8000` da API, publicada até aqui só para desenvolvimento | `https://127.0.0.1` abre o front e `/api/docs` abre o Swagger; só a 443 (e a 5432) publicadas |
| 3.5.3 | `src/api` (cliente e tipos), React Query e `FiltersContext` | As chamadas aparecem no log da API |
| 3.5.4 | Cabeçalho com status da sincronização e botão Atualizar | Na primeira subida, o progresso do histórico avança |
| 3.5.5 | Entregas: tabela, filtros, paginação e detalhe lateral | Os filtros sobrevivem à ida ao Painel e à volta |
| ~~3.5.6~~ | ~~Painel~~: removido por decisão do usuário (08/12) | — |
| 3.5.7 | Requisições | Os totais batem com os de `/api/metricas` |

---

## Ordem geral de execução

1. **Base:** `.env` e `.env.example` completos, `docker-compose.yml` com `db` e `api` (2.5.1 e 1.7.1).
2. **Banco:** tabelas e funções de acesso nos models (2.5.2 e 2.5.3).
3. **API:** cliente externo, sincronização e endpoints (1.7.3 a 1.7.8). Ao final, a primeira sincronização roda: cerca de 3 min para a carga inicial das entregas e cerca de 2 h para a fila de histórico (medido: ~20 detalhes por minuto).
4. **Front:** do 3.5.1 ao 3.5.7, com o nginx entrando no compose no 3.5.2 (serviço `nginx`, que também faz o build do front).
