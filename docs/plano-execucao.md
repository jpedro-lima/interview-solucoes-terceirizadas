# Plano de execução: RotaCerta

Painel de consulta das entregas da **Atacadista Vasconcelos Ltda.** A nossa API varre a API do portal RotaCerta, grava tudo num banco próprio e serve o front. O front conhece apenas a nossa API.

Referências: [analise-rotacerta.md](analise-rotacerta.md) (análise do portal), [relatorio-sondagem.md](relatorio-sondagem.md) (comportamento medido da API externa) e [sondagem.sh](sondagem.sh) (script da sondagem).

## Visão geral

```
rotacerta/
├── api/                  # FastAPI (seção 1.0)
├── front/                # React + Vite + shadcn/ui (seção 3.0)
├── docs/                 # análise, sondagem, relatório e este plano
├── cert/                 # certificado autoassinado do nginx, gerado na subida (fora do git)
├── docker-compose.yml    # api, db (postgres:15) e front (nginx)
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
| Acesso só por HTTPS, na porta 443 | O nginx serve o front e repassa `/api` para a API, então tudo fica na mesma origem e dispensa CORS. A API não expõe porta. O banco expõe a 5432 só para o acesso por JDBC |

---

## 1.0 API (`api/`)

### 1.1 Stack e estrutura

Python 3.12, `fastapi`, `uvicorn`, `httpx`, `sqlalchemy` 2 (o Core serve de query builder) com `asyncpg`, `pydantic-settings` e `rich`. O uvicorn roda com **um único worker**, para que só exista um conjunto de tarefas de sincronização.

```
api/
├── Dockerfile
├── requirements.txt
└── app/
    ├── main.py              # app, lifespan (sobe e para a sincronização), middleware de log, routers
    ├── config.py            # Settings lidas do .env
    ├── logger.py            # rich: log por request recebida e por chamada externa
    ├── database.py          # engine async e sessão
    ├── clients/
    │   └── rotacerta.py     # único ponto que fala com a API externa (ver 1.2)
    ├── sync/
    │   ├── orquestrador.py  # sobe e derruba as tarefas e guarda o estado exposto em /api/sincronizacao
    │   ├── ponteiros.py     # ponteiro A (antigos → T0) e ponteiro B (recentes, a cada 30s)
    │   ├── historico.py     # fila de histórico (detalhes) com prioridade sob demanda
    │   └── resumo.py        # cópia do /v2/painel/resumo a cada ciclo de B
    ├── repositories/        # SQL de entregas, ocorrências, resumo, requisições externas e cursores
    ├── routers/             # entregas (CRUD), painel, sincronizacao, requisicoes, metricas
    ├── schemas/             # Pydantic: contrato externo e respostas da nossa API
    └── models/              # tabelas (seção 2.0)
```

Camadas: `routers` → `repositories` para leitura e CRUD. `sync` → `clients` + `repositories` para a sincronização.

### 1.2 Cliente da API externa (`clients/rotacerta.py`)

Implementa o que a sondagem mediu (ver [relatório](relatorio-sondagem.md#10-impacto-no-plano)).

| Aspecto | Regra |
|---|---|
| Headers | `x-rc-client: ${RC_CLIENT}` e `accept: application/json` em todas as chamadas, inclusive login e renovação |
| Timeout | `RC_TIMEOUT_SEGUNDOS=15`. Cerca de 5% das respostas levam de 6 a 9 s |
| Sessão | Login na primeira chamada e token guardado em memória. O cookie `rc_rt` fica no cookie jar do `httpx` |
| Renovação | Antes do `exp`, quando faltarem menos de 20 s (o token dura 120 s), ou ao receber `401 token_expirado`/`token_invalido`. **Uma renovação por vez, protegida por lock**: reusar um `rc_rt` revoga a sessão |
| Fallback | Se a renovação devolver `401 sessao_invalida`, faz um novo login com `RC_LOGIN`/`RC_SENHA` |
| Rate limit | Limitador próprio com `RC_REQ_POR_MINUTO=38`, compartilhado por todas as tarefas. Prioridade: **ponteiro B > detalhe sob demanda > fila de histórico** (o ponteiro A roda só na primeira subida). Um 429 pausa o limitador pelo `Retry-After`; nunca insistimos, porque cerca de 15 respostas 429 seguidas geram bloqueio de 300 s |
| Falhas intermitentes | Em 500, 502, 503, timeout ou erro de rede: até `RC_TENTATIVAS=3` tentativas, esperando 1 s e depois 2 s. O 502 vem em HTML: não tentar ler como JSON |
| Erros sem nova tentativa | `400 cliente_nao_suportado` ou `401 credenciais_invalidas`: erro de configuração. Registra no log e as tarefas aguardam 60 s antes de tentar de novo. `400 parametro_invalido`: bug nosso, apenas registra no log |
| Registro | **Cada tentativa** vira uma linha em `requisicoes_externas` (endpoint, método, status, duração, sucesso, erro, tentativa) e uma linha no log do terminal. Sucesso = status 2xx |

### 1.3 Sincronização (`sync/`)

As tarefas são asyncio criadas no `lifespan`. Os cursores ficam no banco, então reiniciar o container retoma de onde parou.

```
atualizado_em →   out/05 ─────────────────────────── T0 ──────────── agora
A (antigos):      ─────────────────────────────────►│ para aqui
B (recentes):                                       │◄── a cada 30s, a partir do último visto
```

**T0** é o momento da primeira subida, gravado no banco. A cobre tudo antes de T0 e B cobre tudo a partir de T0. Uma entrega atualizada enquanto A ainda roda passa a ter `atualizado_em` posterior a T0, e B a pega.

**Ponteiro A (antigos → T0).** Roda uma única vez e leva cerca de 1 min (33 páginas).
- Pede `GET /v2/entregas?ordenar=atualizado_em&por_pagina=50&atualizado_desde=<cursor_a>` sempre na página 1. **Avança por cursor, não pelo número da página**: com paginação por número, uma entrega já lida que fosse atualizada iria para o fim da lista e empurraria uma entrega não lida para uma página já vista, e ela ficaria perdida.
- Grava as entregas da página e faz `cursor_a = atualizado_em do último item`.
- O filtro inclui o próprio limite, então os itens da fronteira se repetem; o upsert absorve.
- Se o cursor não avançar (mais de 50 entregas no mesmo segundo), pede a página 2 com o mesmo cursor, e assim por diante.
- Para quando a página vier vazia ou quando `cursor_a >= T0`. Então marca `ponteiro_a_concluido`.

**Ponteiro B (recentes).** Roda a cada `SYNC_INTERVALO_SEGUNDOS=30` ou quando chamado por `POST /api/sincronizacao`.
- Pede `GET /v2/entregas?ordenar=-atualizado_em&por_pagina=50&atualizado_desde=<cursor_b − SYNC_MARGEM_SEGUNDOS>` e segue as páginas até vir uma com menos de 50 itens. Na primeira execução, `cursor_b = T0`.
- Grava as entregas. Só no fim de um ciclo completo faz `cursor_b = maior atualizado_em visto`; se o ciclo falhar no meio, o cursor não avança.
- No mesmo ciclo, faz `GET /v2/painel/resumo` e grava a cópia (`sincronizado_em` = horário do ciclo).
- Datas enviadas sempre com offset (`-03:00`).

**Upsert de entregas**, usado por A, B e pela fila de histórico:
- Insere a entrega se ela não existe. Se existe, só atualiza quando o `atualizado_em` recebido é maior que o salvo.
- Grava `ultima_ocorrencia` na tabela de ocorrências, sem duplicar. Assim o detalhe já mostra algo antes do histórico completo.
- Devolve contadores (novas, atualizadas, sem mudança) para o log.

**Fila de histórico** (`historico.py`). Na carga inicial são cerca de 1.600 detalhes, aproximadamente 45 min a 38 req/min. Depois disso, umas poucas chamadas por minuto.
- Pendente = `historico_em IS NULL OR historico_em < atualizado_em`.
- Ordem: primeiro os códigos pedidos sob demanda (fila em memória), depois os pendentes do mais recente para o mais antigo (`atualizado_em DESC`).
- `GET /v2/entregas/{codigo}` → upsert da entrega → insere as ocorrências que faltam (`ON CONFLICT DO NOTHING`) → `historico_em = atualizado_em` do detalhe.
- Um 404 também marca `historico_em`. Isso cobre entregas criadas pelo nosso CRUD, que não existem lá fora, e evita repetir a busca para sempre.
- Sem pendentes, a tarefa dorme 5 s.

**Sob demanda.** Se o histórico de uma entrega estiver pendente, `GET /api/entregas/{codigo}` a coloca na frente da fila e espera até `SYNC_ESPERA_SOB_DEMANDA_SEGUNDOS=5`. Depois responde com o que estiver no banco, com ou sem o histórico.

**Estado** (`GET /api/sincronizacao`):
- ponteiro A: cursor e se terminou;
- ponteiro B: último ciclo, cursor e contadores;
- fila de histórico: pendentes / total;
- `sincronizado_em`: último ciclo de B bem-sucedido;
- últimos erros.

### 1.4 Endpoints da nossa API (prefixo `/api`)

O formato de erro é o mesmo da API externa: `{"erro": "<codigo>", "mensagem": "<texto>"}`. A documentação interativa (Swagger) fica em `/api/docs`, ou seja, `https://localhost/api/docs`, configurada com `docs_url` e `openapi_url` sob o prefixo `/api`. O CRUD é feito por ela.

| Método e rota | O que faz |
|---|---|
| `GET /entregas` | Lista a partir do banco, com paginação própria e os mesmos nomes de parâmetros: `busca`, `status`, `uf_destino`, `atualizado_desde`, `ordenar`, `pagina`, `por_pagina` (padrão 20, máximo 100). A resposta segue o envelope `{itens, pagina, por_pagina, total, total_paginas, sincronizado_em}`. |
| `GET /entregas/{codigo}` | Detalhe com `ocorrencias`, a partir do banco, buscando o histórico sob demanda. 404 se a entrega não existir. |
| `POST /entregas` | Cria a entrega só no nosso banco. 409 se o código já existir. |
| `PUT /entregas/{codigo}` | Atualiza e grava `atualizado_em = agora`. Assim a edição local vale até a API externa mandar algo mais novo. |
| `DELETE /entregas/{codigo}` | Exclusão física. Se a entrega voltar a mudar lá fora, o ponteiro B a recria. |
| `GET` e `POST /entregas/{codigo}/ocorrencias`, `DELETE /entregas/{codigo}/ocorrencias/{id}` | Ocorrências da entrega. |
| `GET /painel/resumo` | A cópia mais recente do resumo, com `sincronizado_em`. Se ainda não houver cópia, devolve tudo zerado e `sincronizado_em: null`. |
| `GET /sincronizacao` | Estado da sincronização (ver 1.3). |
| `POST /sincronizacao` | Dispara um ciclo do ponteiro B na hora. Se já houver um rodando, devolve 202 sem iniciar outro. |
| `GET /requisicoes` | Log das chamadas à API externa, da mais recente para a mais antiga, com paginação. Filtros: `sucesso`, `tarefa`, `rota`, `status`, `desde`. |
| `GET /metricas` | `{total, sucesso, falha}` no geral e por endpoint, calculados por SQL sobre `requisicoes_externas`. |

Os filtros de `GET /entregas` seguem a API externa com duas diferenças:
- sem `status`, a resposta traz todos os status (o valor `todas` não existe);
- `busca` procura no código, na nota fiscal, no pedido, no nome do destinatário **e nas cidades de destino e de origem**, que a API externa não pesquisa.

### 1.5 Logs (`docker compose logs -f api`)

- **Request recebida:** uma linha com método, rota, status colorido e duração.
- **Chamada externa:** uma linha recuada com método, endpoint, status, duração e número da tentativa. Avisos em amarelo para 429 e 5xx.
- **Resumo de cada ciclo:** `B: +3 novas · 5 atualizadas · 12 sem mudança · histórico 820/1605`.
- O token aparece mascarado e a senha nunca é registrada.

### 1.6 Variáveis do `.env` usadas pela API

| Variável | Padrão | Uso |
|---|---|---|
| `RC_BASE_URL`, `RC_LOGIN`, `RC_SENHA`, `RC_CLIENT` | (sem padrão) | Acesso à API externa |
| `RC_TIMEOUT_SEGUNDOS` | 15 | Timeout por chamada |
| `RC_REQ_POR_MINUTO` | 38 | Limitador próprio |
| `RC_TENTATIVAS` | 3 | Tentativas em 5xx, timeout e erro de rede |
| `SYNC_INTERVALO_SEGUNDOS` | 30 | Intervalo do ponteiro B |
| `SYNC_MARGEM_SEGUNDOS` | 120 | Margem do `atualizado_desde` do ponteiro B |
| `SYNC_ESPERA_SOB_DEMANDA_SEGUNDOS` | 5 | Espera do detalhe sob demanda |
| `POSTGRES_*` | (seção 2.4) | Conexão com o banco |

### 1.7 Ordem de implementação

| Passo | Entrega | Como verificar |
|---|---|---|
| 1.7.1 | Esqueleto: Dockerfile, requirements, `config`, `logger`, `main` e o banco no compose | `docker compose up api` sobe e `/api/docs` abre |
| 1.7.2 | Tabelas e repositórios (depende da seção 2.0) | Tabelas criadas na subida |
| 1.7.3 | Cliente externo: sessão, limitador, tentativas e registro | Ficar mais de 10 min rodando: renovações sem `sessao_invalida`, nenhum 429 em `requisicoes_externas` |
| 1.7.4 | Ponteiros A e B e cópia do resumo | `count(entregas)` igual ao `total` externo; B pega as entregas novas em até 30 s |
| 1.7.5 | Fila de histórico e detalhe sob demanda | Pendentes chegando a 0 em cerca de 45 min; o detalhe aberto ganha o histórico em até 5 s |
| 1.7.6 | Endpoints de leitura: entregas, resumo e sincronização | Filtros e paginação via `/docs` |
| 1.7.7 | CRUD de entregas e ocorrências | Edição local sobrevive aos ciclos de B; 404 do detalhe marca `historico_em` |
| 1.7.8 | `/requisicoes` e `/metricas` | Totais iguais à contagem de linhas da tabela |

Sondagem da API externa: concluída ([relatório](relatorio-sondagem.md)).

---

## 2.0 Banco de dados (PostgreSQL 15)

Princípio: o nosso CRUD valida a entrada com rigor (Pydantic), e o banco aceita o que a sincronização trouxer. Assim, um campo inesperado da API externa não quebra a sincronização. Os tamanhos das colunas vêm do [perfil medido na sondagem](relatorio-sondagem.md#8-perfil-dos-campos-1605-entregas).

### 2.1 Stack e criação do esquema

- SQLAlchemy 2, só o Core: tabelas definidas como `Table` em `app/models/`, com o driver `asyncpg`. **Sem ORM e sem Alembic.**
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
  criado_em   timestamptz NOT NULL DEFAULT now(),
  tarefa      varchar(20)  NOT NULL,       -- ponteiro_a | ponteiro_b | historico | sob_demanda | resumo | sessao
  metodo      varchar(8)   NOT NULL,
  rota        varchar(100) NOT NULL,       -- sem o código, ex.: /v2/entregas/{codigo}
  url         varchar(500) NOT NULL,       -- caminho + query string
  status      smallint     NOT NULL,       -- 0 = timeout ou erro de rede
  sucesso     boolean      NOT NULL,       -- status 2xx
  tentativa   smallint     NOT NULL,
  duracao_ms  int          NOT NULL,
  erro        varchar(200)                 -- campo "erro" da resposta ou nome da exceção
);
CREATE INDEX ON requisicoes_externas (criado_em DESC);

CREATE TABLE sincronizacao (               -- linha única: cursores dos ponteiros (ver 1.3)
  id                smallint PRIMARY KEY CHECK (id = 1),
  t0                timestamptz NOT NULL,
  cursor_a          timestamptz,
  a_concluido       boolean NOT NULL DEFAULT false,
  cursor_b          timestamptz,
  ultimo_ciclo_b_em timestamptz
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
    - "${POSTGRES_PORTA_HOST}:5432"
  volumes:
    - db-data:/var/lib/postgresql/data
  healthcheck:
    test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
    interval: 5s
    timeout: 3s
    retries: 5
```

- A API só sobe depois que o banco estiver saudável (`depends_on: db: condition: service_healthy`). Ela conecta em `postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@${POSTGRES_HOST}:5432/${POSTGRES_DB}`.
- Variáveis: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST=db` e `POSTGRES_PORTA_HOST=5432`.
- Acesso por JDBC na entrevista: `jdbc:postgresql://localhost:${POSTGRES_PORTA_HOST}/${POSTGRES_DB}`, com o usuário e a senha do `.env`.

### 2.5 Ordem de implementação

| Passo | Entrega | Como verificar |
|---|---|---|
| 2.5.1 | Serviço `db` no compose e variáveis no `.env` e no `.env.example` | `docker compose up db` fica saudável e a conexão JDBC abre |
| 2.5.2 | `app/models/` e criação das tabelas no lifespan | Tabelas e `unaccent` criadas na subida; subir de novo não altera nada |
| 2.5.3 | Repositórios: upserts, listagem com filtros, resumo, requisições e cursores | Repetir o upsert não duplica nada; um dado mais antigo não sobrescreve um mais novo |

## 3.0 Front (`front/`)

### 3.1 Stack e estrutura

- Projeto criado com Vite (`npm create vite@latest front -- --template react-ts`), em **TypeScript**.
- shadcn/ui (Tailwind, Radix, ícones lucide) e mais quatro libs: `react-router`, `@tanstack/react-query`, `recharts` (base dos gráficos do shadcn) e `date-fns` (formatação em pt-BR).
- **Dados da API:** React Query cuida do cache e do polling de 30 s.
- **Filtros:** um Context puro do React (`FiltrosProvider` no `App`). Os filtros de Entregas e de Requisições persistem ao navegar entre as páginas; recarregar o navegador volta ao padrão.

```
front/
├── Dockerfile            # node:20-alpine (build) → nginx:alpine
├── nginx.conf            # HTTPS na 443, entrega a SPA e repassa /api para api:8000
├── package.json · vite.config.ts · tsconfig.json · components.json (shadcn)
└── src/
    ├── api/              # cliente fetch, uma função por recurso, tipos das respostas
    ├── components/       # ui/ (gerados pelo shadcn) + componentes do domínio
    ├── context/          # FiltrosContext
    ├── pages/            # PainelPage, EntregasPage, RequisicoesPage
    ├── lib/              # formatação (data, moeda, peso), rótulos dos status, utils
    ├── App.tsx           # providers, layout e rotas
    └── main.tsx
```

### 3.2 Docker, nginx e HTTPS

- **Imagem:** build em dois estágios; o `npm run build` roda com Node e o resultado vai para o nginx.
- **nginx:**
  - escuta só na **443 com SSL**, publicada como `${FRONT_PORTA_HOST:-443}:443`;
  - entrega a SPA, devolvendo o `index.html` para qualquer rota;
  - repassa `/api/` para `http://api:8000`.
- **Certificado autoassinado** na pasta `cert/` da raiz, montada no nginx:
  - se `cert/rotacerta.crt` e `cert/rotacerta.key` não existirem, o container os gera na subida com `openssl` (CN e SAN `localhost`, validade de 365 dias);
  - os arquivos ficam fora do git.
- **Acesso:** `https://localhost` para o front e `https://localhost/api/docs` para o Swagger. O navegador avisa sobre o certificado autoassinado.
- **Desenvolvimento local (opcional):** `npm run dev` com o proxy do Vite apontando `/api` para `https://localhost` (`secure: false`), usando a API que roda no Docker.

### 3.3 Páginas

**Layout geral.**
- O cabeçalho tem a navegação (Painel, Entregas, Requisições).
- Também mostra o status da sincronização, vindo de `GET /api/sincronizacao`: "Dados de HH:mm" e, durante a carga inicial, "Histórico X/Y".
- O botão **Atualizar** chama `POST /api/sincronizacao` e invalida as queries.

**Painel (`/`).** Polling a cada 30 s de `GET /api/painel/resumo` e de `GET /api/entregas?ordenar=-atualizado_em&por_pagina=8`. Blocos:
- indicadores: entregues hoje, pontualidade, em trânsito, atrasadas e tempo médio;
- entregas por status; clicar num status preenche o filtro e abre Entregas;
- criadas × entregues nos últimos 14 dias;
- em trânsito por UF;
- "Atualizadas recentemente" (8 linhas), que abre o drawer de detalhe ao clicar.

**Tipo de gráfico, cores e posicionamento de cada bloco serão definidos durante a execução.**

**Entregas (`/entregas`).**
- **Tabela:** 20 linhas por página. Colunas: código, nota fiscal, destinatário, destino, status, previsão e atualizado em.
- **Filtros (no Context):** busca, o único campo livre, aplicada com Enter; status e UF em select; "atualizado desde" num calendário (incluir ou não a hora fica para a execução); ordenação em select.
- **Atualização:** paginação e polling a cada 30 s.
- **Detalhe:** clicar numa linha abre um drawer que busca `GET /api/entregas/{codigo}` e mostra todos os campos e a linha do tempo das ocorrências.

**Requisições (`/requisicoes`).**
- `GET /api/metricas`: cards com total, sucesso, falha e % de falha, e uma tabela por endpoint.
- `GET /api/requisicoes`: o log paginado, com filtros por sucesso, tarefa e status (no Context).

**Sem telas de CRUD.** Criar, editar e excluir é pelo Swagger em `/api/docs`.

### 3.4 Convenções visuais

- Tema padrão do shadcn, **só claro**; os temas serão trocados depois.
- Formato pt-BR: datas `dd/MM/yyyy HH:mm`, moeda `R$` e peso em `kg`.
- Rótulos de status iguais aos do portal: Aguardando coleta, Coletada, Em transferência, Saiu para entrega, Entregue, Com ocorrência, Devolvida, Cancelada.
- Erros da nossa API aparecem como notificação (toast do shadcn, `sonner`).
- Os componentes do domínio (selo de status, drawer, linha do tempo, filtros, paginação, cards e gráficos) terão os detalhes definidos durante a execução.

### 3.5 Ordem de implementação

| Passo | Entrega | Como verificar |
|---|---|---|
| 3.5.1 | Projeto Vite + Tailwind + shadcn + libs, com layout e rotas | `npm run dev` mostra as 3 páginas vazias |
| 3.5.2 | Dockerfile, nginx, certificado e proxy do `/api` | `https://localhost` abre o front e `/api/docs` abre o Swagger; só a 443 (e a 5432) publicadas |
| 3.5.3 | `src/api` (cliente e tipos), React Query e `FiltrosContext` | As chamadas aparecem no log da API |
| 3.5.4 | Cabeçalho com status da sincronização e botão Atualizar | Durante a carga inicial, o progresso do histórico avança |
| 3.5.5 | Entregas: tabela, filtros, paginação e drawer | Os filtros sobrevivem à ida ao Painel e à volta |
| 3.5.6 | Painel | Clicar num status abre Entregas já filtrada |
| 3.5.7 | Requisições | Os totais batem com os de `/api/metricas` |

---

## Ordem geral de execução

1. **Base:** `.env` e `.env.example` completos, `docker-compose.yml` com `db` e `api` (2.5.1 e 1.7.1).
2. **Banco:** tabelas e repositórios (2.5.2 e 2.5.3).
3. **API:** cliente externo, sincronização e endpoints (1.7.3 a 1.7.8). Ao final, a carga inicial roda: cerca de 1 min para as entregas e cerca de 45 min para o histórico.
4. **Front:** do 3.5.1 ao 3.5.7, com o `front` (nginx) entrando no compose no 3.5.2.
