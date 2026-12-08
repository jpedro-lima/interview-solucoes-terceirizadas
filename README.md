# RotaCerta

Painel de consulta das entregas da **Atacadista Vasconcelos Ltda.** A API copia continuamente as entregas do portal RotaCerta para um PostgreSQL próprio, e o front mostra esse banco. O front nunca fala com a API externa: se ela cair, o painel continua funcionando com os últimos dados.

```
rotacerta/
├── rotacerta-console/   # API (FastAPI)
├── rotacerta-front/     # front (React + Vite)
├── nginx/               # imagem que faz o build do front e serve tudo em HTTPS
├── docs/                # análise do portal, sondagem da API externa e plano de execução
└── docker-compose.yml   # serviços db, api e nginx
```

## Como baixar e executar

Requisitos: **Docker com Docker Compose 2.17 ou mais novo**, e as portas 443 e 5432 livres. Não é preciso ter Node nem Python instalados.

```bash
git clone <url-do-repositório> rotacerta
cd rotacerta
cp .env.example .env          # preencha RC_LOGIN, RC_PASSWORD e POSTGRES_PASSWORD
mkdir -p nginx/cert           # opcional: assim o certificado gerado fica com o seu usuário
docker compose up -d --build
```

| Endereço                                     | O quê                                                                                               |
| -------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| `https://127.0.0.1`                          | Painel                                                                                              |
| `https://127.0.0.1/api/docs`                 | Swagger da API. Criar, editar e excluir entregas é feito por aqui                                   |
| `jdbc:postgresql://localhost:5432/rotacerta` | Banco, com o usuário e a senha do `.env` (porta e nome vêm de `POSTGRES_HOST_PORT` e `POSTGRES_DB`) |

- O certificado é autoassinado e gerado na primeira subida, então o navegador mostra um aviso. `https://localhost` também funciona.
- Na primeira subida, as entregas chegam em cerca de **3 min**, e o histórico de ocorrências de todas elas em cerca de **2 h**, por causa do limite de requisições por minuto da RotaCerta. O painel já pode ser usado nesse meio-tempo.
- Se as credenciais do `.env` estiverem erradas, a API não sobe: o erro aparece no log e o Docker desiste depois de 3 tentativas. Depois de corrigir o `.env`, rode `docker compose up -d api`.

Comandos úteis:

```bash
docker compose logs -f api    # requests recebidas, chamadas à RotaCerta e resumo de cada ciclo
docker compose up -d api      # recria a API depois de mudar o .env
docker compose down           # para tudo e mantém o banco
docker compose down -v        # para tudo e apaga o banco; a próxima subida refaz a carga
```

## API (`rotacerta-console/`)

### Tecnologias

- Python 3.13, com as dependências gerenciadas pelo **uv**.
- **FastAPI**, rodando no uvicorn com um único worker.
- **SQLAlchemy 2** (só o Core, sem ORM) com **asyncpg**, sobre **PostgreSQL 15**.
- **httpx** para chamar a RotaCerta, **pydantic-settings** para ler o `.env` e **rich** para o log.
- Ruff e Mypy (strict) para a qualidade do código.

O código segue a arquitetura em camadas: `controllers/` (rotas HTTP), `schemas/` (contrato JSON), `models/` (tabelas e SQL) e `services/` (cliente da RotaCerta e sincronização).

### Como funciona

Ao subir, a API cria as tabelas que faltam, faz login na RotaCerta e inicia as tarefas de sincronização. As tarefas são `asyncio.Task` no mesmo processo do uvicorn. Como tudo é espera de rede ou de banco, uma tarefa não trava as outras nem as requests do front. Os cursores ficam no banco, então reiniciar o container retoma de onde parou.

| Tarefa            | O que faz                                                                                                                                                                         | Ritmo                      |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------- |
| Carga inicial     | Roda só na primeira subida. Lê todas as entregas atualizadas antes desse momento, das mais antigas para as mais novas, avançando por cursor de `atualizado_em`                    | ~3 min, uma vez            |
| Monitoramento     | A cada 30 s, busca o que mudou desde o último ciclo (com 120 s de margem) e grava uma cópia do resumo do painel da RotaCerta. O botão Atualizar do front dispara um ciclo na hora | entrega nova em até ~1 min |
| Fila de histórico | Busca o detalhe, com todas as ocorrências, de cada entrega com o histórico desatualizado, da mais recente para a mais antiga                                                      | ~20 por minuto             |
| Sob demanda       | Ao abrir uma entrega com o histórico pendente, o detalhe dela passa na frente da fila. A API espera até 5 s e responde com o que tiver                                            | ~1,3 s                     |

Regras comuns:

- Cada entrega aparece uma única vez no banco (chave `codigo_rastreio`) e só é sobrescrita por dados com `atualizado_em` mais novo.
- Um único cliente fala com a RotaCerta. Ele renova o token antes de expirar, uma renovação por vez, e respeita um limitador próprio de 38 requisições por minuto, com prioridade para o monitoramento, depois o sob demanda e por último a fila de histórico. Em 5xx, timeout ou erro de rede, faz até 3 tentativas; num 429, pausa pelo `Retry-After`.
- Cada tentativa vira uma linha em `requisicoes_externas`, que alimenta a página de Requisições.
- Se a RotaCerta renomear um campo obrigatório, nada é gravado, e o aviso aparece no log e em `/api/sincronizacao`. A correção é acrescentar o nome novo na variável `RC_CAMPO_<ITEM>` do `.env` e rodar `docker compose up -d api`.
- Se as credenciais forem recusadas com a API já rodando, as tarefas pausam por 60 s. No 3º erro seguido, a sincronização trava até a API ser recriada, mas o painel continua servindo o banco.

### Endpoints (prefixo `/api`)

| Rota                                                                                | O quê                                                                                        |
| ----------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `GET /entregas`                                                                     | Lista com busca, filtros (`status`, `uf_destino`, `atualizado_desde`), ordenação e paginação |
| `GET /entregas/{codigo_rastreio}`                                                   | Detalhe com as ocorrências                                                                   |
| `POST`, `PUT` e `DELETE` em `/entregas` e `/entregas/{codigo_rastreio}/ocorrencias` | CRUD de entregas e ocorrências, só no nosso banco                                            |
| `GET /painel/resumo`                                                                | Última cópia do resumo da RotaCerta                                                          |
| `GET` e `POST /sincronizacao`                                                       | Estado da sincronização; o POST dispara um ciclo do monitoramento                            |
| `GET /requisicoes` e `GET /metricas`                                                | Log das chamadas à RotaCerta e totais por rota                                               |

Todo erro sai no formato `{"erro": "<codigo>", "mensagem": "<texto em português>"}`.

## Front (`rotacerta-front/`)

### Tecnologias

- **React 19**, **TypeScript** e **Vite 8**.
- **shadcn/ui** (Radix) com **Tailwind CSS 4** e ícones lucide.
- **React Router 7** para as rotas e **TanStack Query 5** para o cache e o polling.
- **axios** para as chamadas, **date-fns** com `@date-fns/tz` para as datas, sempre no horário de Brasília, e **sonner** para os avisos de erro.
- Oxlint como linter.

O front não tem container próprio: o build roda dentro da imagem do nginx (`nginx/Dockerfile`), que serve o front em HTTPS e repassa `/api` para a API. Front e API ficam na mesma origem, sem CORS.

### Páginas

- **Cabeçalho** (em todas as páginas): navegação, horário dos dados ("Dados de HH:mm"), progresso do histórico enquanto houver pendentes ("Histórico X/Y") e o botão **Atualizar**. Mostra um aviso em âmbar quando a sincronização está pausada e uma faixa vermelha quando ela trava.
- **Entregas** (`/entregas`): tabela em estilo planilha, 20 por página, com busca (código, nota fiscal, pedido, destinatário e cidades, sem acento), filtros de status e UF, e ordenação. Clicar numa linha abre o detalhe num painel lateral, com a carga, as datas e a linha do tempo das ocorrências.
- **Requisições** (`/requisicoes`): totais das chamadas à RotaCerta (total, sucesso, falha e taxa de falha), o relatório por rota e o log de cada tentativa, com filtros de sucesso, status HTTP, rota e "só com item obrigatório faltando".

A raiz `/` e qualquer rota desconhecida levam a `/entregas`. Os filtros são mantidos ao trocar de página.

### Polling

O TanStack Query recarrega as consultas sozinho, e o intervalo muda conforme o estado:

| Consulta                            | Intervalo                                                                                                                         |
| ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Entregas, Requisições e métricas    | 30 s                                                                                                                              |
| Estado da sincronização (cabeçalho) | 10 s enquanto houver histórico pendente ou a sincronização estiver pausada; 30 s no resto do tempo                                |
| Detalhe da entrega aberta           | 3 s enquanto o histórico estiver pendente; 30 s depois                                                                            |
| Botão Atualizar                     | Dispara o ciclo e consulta o estado a cada 1 s até o `sincronizado_em` mudar (no máximo 20 s). Então recarrega todas as consultas |

Enquanto uma página nova carrega, a anterior fica na tela. Os erros aparecem num toast com a mensagem da API, e consultas que falham juntas atualizam o mesmo toast.

## Documentação

- [docs/plano-execucao.md](docs/plano-execucao.md): plano completo, com as decisões e o motivo de cada uma.
- [docs/relatorio-sondagem.md](docs/relatorio-sondagem.md): comportamento medido da API da RotaCerta.
- [docs/analise-rotacerta.md](docs/analise-rotacerta.md): análise do portal.

## Como foi analisado o portal demonstrativo

1. **Exploração manual.** Naveguei pelo portal e fui anotando as minhas impressões em [docs/analise-rotacerta.md](docs/analise-rotacerta.md).
2. **Console do navegador.** Usei o console do navegador (Network), para entender o que cada componente da aplicação pedia à API e o que ela devolvia.
3. **Testes com cURL.** Fiz testes rápidos para entender o acesso à API: autenticação, CORS e headers obrigatórios.
4. **Script de sondagem.** Depois de confirmar que tinha visto todas as rotas do portal, pedi à IA um script para medir os limites da API: itens por página, requisições por minuto, tempo de espera depois de uma falha, duração do token e renovação do token. O script é o [docs/sondagem.sh](docs/sondagem.sh).
5. **Relatório da sondagem.** Pedi à IA que rodasse o script e registrasse os resultados em [docs/relatorio-sondagem.md](docs/relatorio-sondagem.md).
6. **Requisitos.** Com os limites medidos, levantei o que eu precisava da API fornecida e o que teria de construir para resolver o desafio.
7. **Tecnologias e arquitetura.** Escolhi, entre as tecnologias que conheço, as que melhor atendiam a esses requisitos, e projetei a arquitetura em [docs/plano-execucao.md](docs/plano-execucao.md).
