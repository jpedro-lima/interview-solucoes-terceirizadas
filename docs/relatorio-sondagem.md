# Relatório de sondagem da API RotaCerta

Script: [sondagem.sh](sondagem.sh). Duas execuções em 04/12/2026, às 18h52 e às 19h08 (horário de Brasília), somando cerca de 550 requisições.

```sh
bash docs/sondagem.sh                         # lê o .env da raiz
OUT_DIR=/tmp/sondagem bash docs/sondagem.sh   # guarda as respostas brutas nesse diretório
```

O script precisa de `bash`, `curl`, `jq` e `column`. Leva cerca de 5 minutos, porque respeita o rate limit.

## Resumo

| Tema | O que a API faz | O que o nosso cliente precisa fazer |
|---|---|---|
| Header obrigatório | Toda chamada exige `x-rc-client: portal-web/3.4.1`, inclusive login e renovação. Sem o header, ou com outro valor, a resposta é `400 cliente_nao_suportado`. | Enviar o header fixo, com o valor vindo do `.env`. |
| Access token | O JWT vale **120 s**, não 10 min como indicava a análise inicial. | Renovar antes de expirar, e também ao receber `401 token_expirado`. |
| Refresh | O cookie `rc_rt` vale 8 h e **muda a cada renovação**. Reusar um `rc_rt` antigo **revoga a sessão inteira**. | Fazer uma renovação por vez (lock). Se falhar, novo login com as credenciais. |
| Rate limit | **40 requisições a cada 60 s, em janela deslizante, contadas por conta ou IP.** Ignorar umas 15 respostas 429 seguidas causa **bloqueio de 300 s**. | Usar um limitador próprio abaixo de 40/min e sempre respeitar o `Retry-After`. |
| Falhas intermitentes | De 5% a 14% das respostas são 500, 502 ou 503 aleatórios. **Todas** passaram na primeira nova tentativa. | Tentar de novo, com espera crescente, em qualquer 5xx. |
| Latência | Cerca de 5% das respostas levam de 6 a 9 s. | Timeout de pelo menos 15 s. |
| Paginação | `por_pagina` vai até **50**; valores acima são reduzidos para 50 sem aviso. Uma página além do fim devolve 200 com lista vazia. **Atualização em 05/12/2026:** o máximo caiu para **20** (pedidos de 21, 30 ou 50 voltam com `por_pagina: 20`; de 8 a 20 são respeitados), em todas as ordenações. | Pedir o máximo, mas detectar a última página por `pagina >= total_paginas`, nunca pela quantidade de itens. |
| Completude | A listagem sem filtro traz **todas** as entregas, inclusive as finalizadas. | Basta percorrer as páginas. |
| Histórico | As ocorrências só vêm no detalhe (`/v2/entregas/{codigo}`). | Fazer 1 chamada por entrega. A carga inicial leva cerca de 45 min (ver [Impacto no plano](#10-impacto-no-plano)). |

## 1. Autenticação

- **Login.** `POST /api/_/auth/sessao` com o corpo `{"login", "senha"}` devolve `{"access_token", "expira_em", "liberado"}` e o cookie `Set-Cookie: rc_rt=…; HttpOnly; Max-Age=28800; Path=/api/_/auth; SameSite=lax; Secure`.
- **Conteúdo do JWT.** Traz `sub` (id da conta), `jti`, `iat`, `iat_ms`, `exp` e `typ: "access"`. Sempre `exp − iat = 120 s`, e o `expira_em` do corpo marca a mesma hora.
- **Renovação.** `POST /api/_/auth/renovar` precisa só do cookie `rc_rt` e do `x-rc-client`; dispensa `Authorization` e corpo. Devolve um novo access token e um **novo** `rc_rt`. O access token anterior continua válido até o próprio `exp`.
- **Reuso do refresh.** Reenviar um `rc_rt` já usado devolve `401 sessao_invalida`. A partir daí, o `rc_rt` mais recente também deixa de funcionar. O front oficial faz uma única renovação por vez (todas as chamadas compartilham a mesma promise), e o nosso cliente deve fazer o mesmo.
- **Várias sessões.** Um login novo não invalida as sessões anteriores, então a conta aceita mais de uma sessão ativa.

### Formato de erro

O corpo de erro é sempre `{"erro": "<codigo>", "mensagem": "<texto>"}`, com duas exceções no fim da tabela.

| Situação | Status | `erro` |
|---|---|---|
| `x-rc-client` ausente ou diferente | 400 | `cliente_nao_suportado` |
| Parâmetro inválido | 400 | `parametro_invalido` |
| Senha errada | 401 | `credenciais_invalidas` |
| Sem token, token malformado ou com assinatura adulterada | 401 | `token_invalido` |
| Token vencido | 401 | `token_expirado` |
| Renovação sem cookie ou com sessão revogada | 401 | `sessao_invalida` |
| Entrega inexistente | 404 | `nao_encontrado` |
| Rate limit | 429 | `limite_excedido` |
| Falha intermitente | 500 / 503 | `erro_interno` / `servico_indisponivel` |
| Falha intermitente do proxy | 502 | HTML do nginx, **não é JSON** |
| Rota inexistente | 404 | `{"detail": "Not Found"}` (formato padrão do FastAPI) |

## 2. Rate limit

- Toda resposta traz os headers `X-Ratelimit-Limit: 40`, `X-Ratelimit-Remaining` e `X-Ratelimit-Reset`. Este último indica os segundos até a janela esvaziar por completo.
- **Janela deslizante:** com a janela recém-esvaziada, exatamente 40 requisições passaram antes do primeiro 429.
- **Contagem por conta ou IP, não por sessão:** um token obtido durante o bloqueio também recebeu 429.
- O `Retry-After` do 429 normal é de 1 a 2 s e está correto: a cada ~1,5 s uma vaga é liberada. Na primeira execução, a varredura seguiu o `Retry-After` e passou de 429 para 200 sem punição.
- **Punição:** na primeira execução, o script enviou 15 requisições seguidas ignorando o 429. A 15ª recebeu `Retry-After: 300`, com o valor diminuindo a cada nova resposta (300 → 295 → 290…).
- Respostas 400 contam na cota. As 5xx parecem não contar: 48 requisições passaram (8 delas com 5xx) antes do primeiro 429.

## 3. Instabilidade proposital

| Execução | Requisições | 5xx | Requisições acima de 6 s |
|---|---|---|---|
| 1ª | 346 | 16 (4,6%) | 3 |
| 2ª | 200 | 28 (14%) | 8 |

- Os códigos foram 500 (`erro_interno`), 503 (`servico_indisponivel`) e 502 (página HTML do nginx).
- Todos os 5xx são aleatórios. Os que pareciam ligados a um parâmetro na 1ª execução (`ordenar=criado_em`, `atualizado_desde` só com a data, busca em minúsculas) passaram na 2ª. Nenhuma requisição precisou de uma terceira tentativa.
- A latência normal fica entre 50 e 100 ms, com picos aleatórios de 6 a 9 s.

## 4. Listagem `GET /v2/entregas`

- **Envelope:** `{itens, pagina, por_pagina, total, total_paginas}`.
- **Item:** `codigo_rastreio`, `nota_fiscal`, `pedido_cliente`, `destinatario{nome, cidade, uf}`, `origem{cidade, uf}`, `peso_kg`, `volumes`, `valor_mercadoria`, `valor_frete`, `status`, `previsao_entrega`, `entregue_em`, `criado_em`, `atualizado_em`, `ultima_ocorrencia{tipo, descricao, local, ocorrido_em}`. O item **não** traz `ocorrencias`; os parâmetros `incluir`, `expand` e `include` são ignorados.
- **Atualização em 06/12/2026, entre 10:57 e 11:05, sem aviso:** `destinatario.nome` passou a se chamar `destinatario.razao_social`, `previsao_entrega` passou a se chamar `previsao` e apareceu o campo `canal_venda` (ex.: `"marketplace"`), na listagem e no detalhe. Os conteúdos são os mesmos; os demais campos e as ocorrências não mudaram. Tratado com os nomes aceitos em `RC_CAMPO_*` (ver o plano, seção 1.2).

| Parâmetro | Comportamento |
|---|---|
| `pagina` | Padrão 1. Menor que 1 → 400. Além da última página → 200 com `itens: []`. |
| `por_pagina` | Padrão 20, mínimo 1, **máximo 50**; acima de 50 é reduzido sem aviso. |
| `ordenar` | Padrão `-criado_em`. Aceita `-criado_em`, `criado_em`, `-atualizado_em` e `atualizado_em`; qualquer outro valor → 400. Ao contrário do que diz a análise inicial, `criado_em` existe e funciona. |
| `status` | Os 8 valores exatos, em minúsculas. **`todas`, valores em maiúsculas ou desconhecidos devolvem 200 com `total: 0`, sem erro.** Para listar todas, o parâmetro deve ser omitido. |
| `uf_destino` | Não diferencia maiúsculas de minúsculas (`sp` = `SP`). Lista separada por vírgula → 0 resultados. |
| `atualizado_desde` | ISO 8601 e **inclusivo** (traz as entregas com `atualizado_em` maior ou igual). Data/hora sem fuso é lida como horário de Brasília. Também aceita `-03:00` e `Z`, e só a data vale como 00:00 de Brasília. Epoch ou texto livre → 400. |
| `busca` | Procura no código (inclusive parcial e em minúsculas), na nota fiscal, no pedido do cliente e no nome do destinatário. **Não procura em cidades** (destino e origem dão 0), embora a análise inicial dissesse que sim. |

- A soma dos totais dos 8 status é igual ao total sem filtro (1.605 = 1.605): **a listagem inclui as entregas finalizadas.**
- A entrega mais antiga foi criada em `2026-10-05T01:08:32-03:00`. Novas entregas surgem a cada poucos minutos (1.597 → 1.605 em 15 min), e cerca de 146 entregas são atualizadas a cada 3 h.
- **Observado em 05/12/2026:** uma entrega pode demorar a aparecer na listagem. Uma criada com `criado_em` 16:29:15 não veio numa consulta das 16:29:43 que cobria esse horário, e só apareceu na das 16:30:13. A margem de `SYNC_MARGIN_SECONDS` do monitoramento cobre esse atraso.

## 5. Detalhe `GET /v2/entregas/{codigo}`

- Traz os mesmos campos do item da listagem **mais `ocorrencias`**, que é o histórico completo:
  - em ordem crescente de `ocorrido_em`;
  - sem duplicadas;
  - com a última sempre igual à `ultima_ocorrencia`.
- O código diferencia maiúsculas de minúsculas: `rcxuswrr4qa2` → 404.
- Número de ocorrências por status na amostra: aguardando_coleta 1, coletada 2, em_transferencia 3, em_rota_entrega 4–5, entregue 5, devolvida 5, cancelada 2, ocorrencia 4.
- **O status anda para trás.** Uma entrega em `ocorrencia` na 1ª execução estava em `em_rota_entrega` na 2ª, depois de uma ocorrência `nova_tentativa`. O histórico só cresce, e o status atual é sempre o da última ocorrência.
- Foram vistos 11 tipos de ocorrência. **Atualização em 06/12/2026:** a sincronização completa trouxe um 12º, `endereco_nao_localizado` (62 ocorrências).
- Os 11 da sondagem:

| `tipo` | `descricao` |
|---|---|
| `entrega_registrada` | Entrega registrada no sistema da transportadora |
| `coleta_realizada` | Coleta realizada no remetente |
| `saida_filial` | Objeto em transferência para a unidade de destino |
| `saiu_para_entrega` | Objeto saiu para entrega ao destinatário |
| `entrega_realizada` | Entrega realizada com sucesso |
| `destinatario_ausente` | (visto apenas como `ultima_ocorrencia`) |
| `nova_tentativa` | Nova tentativa de entrega agendada |
| `avaria` | Avaria identificada na carga durante a transferência |
| `atraso_transferencia` | Atraso na transferência entre unidades |
| `devolucao` | Objeto devolvido ao remetente |
| `cancelamento` | Entrega cancelada a pedido do embarcador |

## 6. Resumo `GET /v2/painel/resumo`

- As chaves são `por_status`, `entregues_hoje`, `por_dia` (14 dias, com `criadas` e `entregues`), `indicadores` (`pontualidade`, `em_transito`, `atrasadas`, `tempo_medio_dias`) e `por_uf`.
- A soma de `por_status` é igual ao total da listagem.
- A soma de `por_uf` é igual a `indicadores.em_transito` (55 = 55), ou seja, **`por_uf` conta só as entregas em trânsito**. Os números indicam que "em trânsito" = coletada + em_transferencia + em_rota_entrega + ocorrencia.

## 7. Varredura completa

| | 1ª execução | 2ª execução |
|---|---|---|
| Páginas (50 por página) | 32 | 33 |
| Entregas lidas / códigos únicos | 1.599 / 1.599 | 1.605 / 1.605 |
| Duplicadas / faltantes | 0 / 0 | 0 / 0 |
| 5xx com nova tentativa / páginas perdidas | 5 / 0 | 6 / 0 |
| Duração | 58 s | 74 s (inclui uma pausa de 60 s pelo rate limit) |

- Ordenar por `-criado_em` mantém a varredura estável: uma entrega criada no meio dela apenas empurra as outras para baixo.
- A contagem por status da varredura bate com o resumo, com diferenças de ±2 nos status em movimento, causadas por atualizações entre as duas leituras.

## 8. Perfil dos campos (1.605 entregas)

| Campo | Tipo | Nulos | Distintos | Tamanho / faixa |
|---|---|---|---|---|
| `codigo_rastreio` | string | 0 | todos | sempre 12 |
| `nota_fiscal` | string | 0 | ~todos | 5–6 |
| `pedido_cliente` | string | 0 | ~todos | sempre 10 (`PED-` + 6 dígitos) |
| `destinatario.nome` | string | 0 | >999 | 12–42 |
| `destinatario.cidade` | string | 0 | 65 | 5–20 |
| `destinatario.uf` | string | 0 | 27 | 2 |
| `origem.cidade` / `origem.uf` | string | 0 | 8 / 6 | 6–14 / 2 |
| `peso_kg` | number | 0 | | 0,68 .. 799,86 |
| `volumes` | integer | 0 | 30 | 1 .. 30 |
| `valor_mercadoria` | number | 0 | | 82,93 .. 59.988,61 |
| `valor_frete` | number | 0 | | 37,91 .. 2.398,10 |
| `status` | string | 0 | 8 | 8–17 |
| `previsao_entrega` | date | 0 | 66 | 2026-10-07 .. 2026-12-11 |
| `entregue_em` | datetime | **231** | | nulo em todo status diferente de `entregue` |
| `criado_em`, `atualizado_em` | datetime | 0 | | ISO com `-03:00` |
| `ultima_ocorrencia.local` | string | 0 | 73 | 8–25 |
| `ultima_ocorrencia.descricao` | string | 0 | | 29–52 |

- As origens são 8 centros de distribuição: Belo Horizonte/MG, Campinas/SP, Contagem/MG, Curitiba/PR, Goiânia/GO, Guarulhos/SP, Joinville/SC e Recife/PE.
- Os destinos cobrem as 27 UFs.

## 9. Front oficial (bundle em `/assets/index-*.js`)

- É uma SPA em React feita com Vite (não Next). Usa React Query e Tailwind, e guarda o token no `sessionStorage`.
- Endpoints citados: `/auth/sessao`, `/auth/renovar`, `/auth/sair`, `/conta/estado`, `/conta/perfil`, `/v2/entregas`, `/v2/entregas/{codigo}` e `/v2/painel/resumo`. Não existem `/v1`, `/openapi.json` nem `/v2/entregas/{codigo}/ocorrencias`.
- `/conta/perfil` e `/perfil/{x}` são questionários da plataforma do teste, fora do nosso escopo.
- O polling do painel roda a cada **30 s** (`refetchInterval: 3e4`): `resumo` e `entregas?ordenar=-atualizado_em&por_pagina=8`.
- A tela de entregas usa `por_pagina: 20`, e a URL dela usa os parâmetros `uf` e `desde`, que o front converte em `uf_destino` e `atualizado_desde`.
- Rótulos dos status:

| `status` | Rótulo |
|---|---|
| `aguardando_coleta` | Aguardando coleta |
| `coletada` | Coletada |
| `em_transferencia` | Em transferência |
| `em_rota_entrega` | Saiu para entrega |
| `entregue` | Entregue |
| `ocorrencia` | Com ocorrência |
| `devolvida` | Devolvida |
| `cancelada` | Cancelada |

## 10. Impacto no plano

1. **Cliente HTTP.**
   - Usar o header `x-rc-client`, timeout de 15 s e tentar de novo em 5xx, até 3 vezes, com espera crescente.
   - Em 429, aguardar o `Retry-After` antes de tentar de novo.
   - Manter um limitador próprio, configurável no `.env`, abaixo de 40 req/min, deixando folga para quem usar o portal oficial com a mesma conta.
2. **Sessão.**
   - Guardar o token em memória e renovar quando faltarem menos de ~20 s para o `exp`, ou ao receber `token_expirado`.
   - A renovação passa por um lock, para que só uma aconteça por vez.
   - Se a renovação der `sessao_invalida`, fazer novo login com as credenciais do `.env`.
3. **Carga inicial da listagem.** São 33 páginas de 50; respeitando o limite, leva cerca de 1 min.
4. **Carga inicial do histórico.** Exige cerca de 1.600 chamadas de detalhe. A 35 req/min, isso dá **≈ 45 min** só na primeira subida. O volume do Postgres evita repetir a carga a cada `up`. **Medido em 06/12/2026:** com a base em ~2.300 entregas, a fila andou ~20 detalhes por minuto (as vagas são divididas com o monitoramento e o resumo, e ~16% das tentativas de detalhe são 5xx), então a primeira carga leva perto de 2 h.
5. **Sincronização incremental.**
   - Consultar `atualizado_desde=<último atualizado_em menos uma margem>&ordenar=-atualizado_em&por_pagina=50`, enviando o valor sempre com `-03:00`.
   - O filtro é inclusivo e o upsert pela regra do maior `atualizado_em` absorve as repetições.
   - O ritmo atual é de cerca de 1 atualização e 0,5 entrega nova por minuto, o que custa poucas chamadas de detalhe por ciclo.
6. **Nossos filtros.**
   - `status` sem o valor `todas`, e `uf` em maiúsculas.
   - Se quisermos, a nossa busca pode incluir cidades, que a API externa não pesquisa.
7. **Banco.**
   - `codigo_rastreio`: `varchar(20)`, com folga sobre os 12 observados.
   - Valores em `numeric(12,2)`; `peso_kg` em `numeric(10,2)`.
   - `entregue_em` aceita nulo.
   - Datas em `timestamptz`; `previsao_entrega` em `date`.
   - Status e tipos de ocorrência como texto, com os valores conhecidos validados na API.
