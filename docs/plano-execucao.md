# Plano de execução: RotaCerta

Painel de consulta das entregas da **Atacadista Vasconcelos Ltda.** A nossa API varre a API do portal RotaCerta, grava tudo num banco próprio e serve o front. O front conhece apenas a nossa API.

Referências: [analise-rotacerta.md](analise-rotacerta.md) (análise do portal), [relatorio-sondagem.md](relatorio-sondagem.md) (comportamento medido da API externa) e [sondagem.sh](sondagem.sh) (script da sondagem).

## Visão geral

```
rotacerta/
├── api/                  # FastAPI (seção 1.0)
├── front/                # React + Vite + shadcn/ui (seção 3.0)
├── docs/                 # análise, sondagem, relatório e este plano
├── docker-compose.yml    # api, db (postgis/postgis:15-3.3) e front
├── .env                  # fora do git
└── .env-example
```

| Decisão | Motivo |
|---|---|
| Tudo roda em Docker | Quem avaliar pode não ter Node nem Python instalados |
| Uma única empresa, com as credenciais da RotaCerta no `.env` | O painel é só de consulta: não há tela de login e a nossa API não tem autenticação própria |
| O front lê apenas o nosso banco | Se a API externa falhar, o front continua funcionando com os últimos dados. Os únicos erros que o front vê são os nossos |
| Cada entrega aparece uma única vez, e a atualização mais recente prevalece | O upsert usa `codigo_rastreio` e só sobrescreve quando o `atualizado_em` recebido é maior que o salvo |
| Indicadores vêm do `/v2/painel/resumo` externo | A cada ciclo gravamos uma cópia do resumo e servimos a mais recente. Não calculamos indicadores por SQL |

---

## 1.0 API (`api/`)

### 1.1 Stack e estrutura

Python 3.12, `fastapi`, `uvicorn`, `httpx`, `sqlalchemy` 2 (o Core serve de query builder) com `asyncpg`, `pydantic-settings` e `rich`. O uvicorn roda com **um único worker**, para que só exista um conjunto de tarefas de sincronização.

```
api/
├── Dockerfile
├── requirements.txt
└── app/
    ├── main.py              # app, lifespan (sobe e para a sincronização), CORS, middleware de log, routers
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

O formato de erro é o mesmo da API externa: `{"erro": "<codigo>", "mensagem": "<texto>"}`. A documentação interativa fica em `/docs`.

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
| `GET /requisicoes` | Log das chamadas à API externa, da mais recente para a mais antiga, com paginação. Filtros: `sucesso`, `endpoint`, `status`, `desde`. |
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
| `CORS_ORIGENS` | `http://localhost:5173` | Origens liberadas para o front |
| `POSTGRES_*` | (seção 2.0) | Conexão com o banco |

### 1.7 Ordem de implementação

| Passo | Entrega | Como verificar |
|---|---|---|
| 1.7.1 | Esqueleto: Dockerfile, requirements, `config`, `logger`, `main` e o banco no compose | `docker compose up api` sobe e `/docs` abre |
| 1.7.2 | Tabelas e repositórios (depende da seção 2.0) | Tabelas criadas na subida |
| 1.7.3 | Cliente externo: sessão, limitador, tentativas e registro | Ficar mais de 10 min rodando: renovações sem `sessao_invalida`, nenhum 429 em `requisicoes_externas` |
| 1.7.4 | Ponteiros A e B e cópia do resumo | `count(entregas)` igual ao `total` externo; B pega as entregas novas em até 30 s |
| 1.7.5 | Fila de histórico e detalhe sob demanda | Pendentes chegando a 0 em cerca de 45 min; o detalhe aberto ganha o histórico em até 5 s |
| 1.7.6 | Endpoints de leitura: entregas, resumo e sincronização | Filtros e paginação via `/docs` |
| 1.7.7 | CRUD de entregas e ocorrências | Edição local sobrevive aos ciclos de B; 404 do detalhe marca `historico_em` |
| 1.7.8 | `/requisicoes` e `/metricas` | Totais iguais à contagem de linhas da tabela |

Sondagem da API externa: concluída ([relatório](relatorio-sondagem.md)).

---

## 2.0 Banco de dados

*A definir na próxima etapa.* Pontos em aberto:
- ORM ou só o Core;
- migrações (Alembic ou `create_all`/SQL de init);
- tabelas `entregas`, `enderecos` (com `nome` aceitando nulo) e `ocorrencias`, e a chave que evita ocorrências duplicadas;
- cópia do resumo (JSONB ou tabelas normalizadas);
- `requisicoes_externas` e cursores da sincronização;
- índices para a busca e os filtros;
- serviço `db` no compose com as variáveis do `.env`.

Tipos medidos para os campos: [relatório, seção 8](relatorio-sondagem.md#8-perfil-dos-campos-1605-entregas).

## 3.0 Front (`front/`)

*A definir na etapa seguinte.* Pontos em aberto:
- páginas: sem login, ficam a home e as entregas; falta decidir sobre telas de CRUD e do log de requisições;
- componentes shadcn/ui;
- filtros com select e calendário, sendo a busca o único campo livre;
- polling de 30 s (resumo + 8 entregas atualizadas recentemente) e botão de atualizar;
- como o front é servido no Docker (servidor de desenvolvimento do Vite ou build com nginx) e o acesso à API (proxy ou CORS).
