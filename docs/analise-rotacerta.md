## Aqui irei consolidar todas as minhas impressões analisando o painel modelo do teste prático

### Notas

- SSL, já no login o app retornou o html do servidor.
- Autenticação via authorization: Bearer token, token de refresh via cookie
- Ao atualizar as informações a cada 30s, é executado a request em entregas
- Ao clicar na linha da tabela "Atualizados recentemente", abre um drawer com as informações de entregas/{id}
- A API usada é interna ao SSL, não ficou claro qual API devo usar para meus testes e o que será usado na avaliação técnica
  - Vou supor que é a mesma api interna do Next.
- Sou a empresa Atacadista Vasconcelos Ltda. e a plataforma tem como propósito acompanhar minhas entregas.
- Há filtros no painel grafico de estados. Ao clicar sou direcionado para a página "Entregas" com o filtro de Estados aplicado.
- Os filtros funcionam por QueryString, e mantém o estado indo de página em página.
- Não há nenhuma menção à minha empresa nas requisições, deve ser feito via token JWT, ou requisição extra no banco.
- Há guards de rota, para me direcionar à tela inicial quando estou logado
- As atualizações da aplicação a cada 30s é via polling, não via webhook
- As requisições cURL falham sem o header "x-rc-client: portal-web/3.4.1" :

### Correções

- Aparentemente o site é um SPA do react com Vite, não um SSL como imaginava

---

### Sessão

request: POST `https://rotacerta.solucoesterceirizadas.com.br/api/_/auth/sessao`  
payload: `{login: "", senha: ""}`

```json
{
    "access_token": "",
    "expira_em": "2026-12-04T12:19:36-03:00",
    "liberado": true (se eu colocar liberado true fora do período, a aplicação responde?)
}
```

request: POST `https://rotacerta.solucoesterceirizadas.com.br/api/_/auth/renovar`  
nota: request automatica para renovação do token

### Estado

request: GET `https://rotacerta.solucoesterceirizadas.com.br/api/_/conta/estado`

```json
{
	"nome_empresa": "Atacadista Vasconcelos Ltda.",
	"login": "",
	"liberado": true,
	"fim_em": "2026-12-08T07:00:00-03:00",
	"envio_link": "",
	"encerrado": false,
	"prazo_envio_em": "2026-12-08T11:00:00-03:00",
	"perfil": "respondido"
}
```

### Filtros

request: POST `https://rotacerta.solucoesterceirizadas.com.br/api/_/v2/entregas?pagina=1&por_pagina=20&busca=RC6&ordenar=-criado_em`  
paramns:

- "busca (código, nota fiscal, destinatário e destino)",
- "status (todas, aguardando_coleta, coletada, em_transferencia, em_rota_entrega ["saiu para entrega", safados], entregue, ocorrencia, devolvida, cancelada)
- "uf_destino (todas UF caixa alta)"
- "atualizado_desde (2026-12-07T16:24 [data.toISOString?])
- "ordenar (-criado_em ["mais recente primeiro"], -atualizado_em ["Atualizados recentemente"], atualizado_em ["atualizados há tempos], criado_em [NÃO EXISTE])

### Resumo

request: GET `https://rotacerta.solucoesterceirizadas.com.br/api/_/v2/painel/resumo`

```json
"por_status": {
        "aguardando_coleta": 13,
        "cancelada": 59,
        "coletada": 12,
        "devolvida": 86,
        "em_rota_entrega": 14,
        "em_transferencia": 6,
        "entregue": 1187,
        "ocorrencia": 3
    },
    "entregues_hoje": 138,
    "por_dia": [
			{
				"dia": "2026-11-21",
					"criadas": 22,
					"entregues": 17
			},
			...
		],
		"indicadores": {
        "pontualidade": 0.886,
        "em_transito": 35,
        "atrasadas": 0,
        "tempo_medio_dias": 2.3
    },
		"por_uf": {
        "CE": 1,
        "DF": 2,
        "GO": 3,
        "MG": 2,
        "MS": 2,
        "PB": 1,
        "PE": 1,
        "PR": 5,
        "RJ": 2,
        "RO": 1,
        "RR": 2,
        "RS": 1,
        "SC": 3,
        "SP": 9
    }
```

### Entregas

request: GET `https://rotacerta.solucoesterceirizadas.com.br/api/_/v2/entregas?ordenar=-atualizado_em&por_pagina=8`
QueryString:`ordernar=-atualizado_em` `por_pagina=8`

```json
 "itens": [
        {
            "codigo_rastreio": "RC0MTE67HP0J",
            "nota_fiscal": "895113",
            "pedido_cliente": "PED-902479",
            "destinatario": {
                "nome": "Mercado Garcia ME",
                "cidade": "Maringá",
                "uf": "PR"
            },
            "origem": {
                "cidade": "Contagem",
                "uf": "MG"
            },
            "peso_kg": 400.34,
            "volumes": 13,
            "valor_mercadoria": 383.13,
            "valor_frete": 331.77,
            "status": "em_transferencia",
            "previsao_entrega": "2026-12-09",
            "entregue_em": null,
            "criado_em": "2026-12-04T11:37:04-03:00",
            "atualizado_em": "2026-12-04T12:25:31-03:00",
            "ultima_ocorrencia": {
                "tipo": "saida_filial",
                "descricao": "Objeto em transferência para a unidade de destino",
                "local": "Unidade Contagem/MG",
                "ocorrido_em": "2026-12-04T12:25:31-03:00"
            }
        },
				...
 ],
  "pagina": 1,
  "por_pagina": 8,
  "total": 1391,
  "total_paginas": 174
```

### Entregas/{id}

request: GET `https://rotacerta.solucoesterceirizadas.com.br/api/_/v2/entregas/RC3GW4JLM3CA`

```json
{
    "codigo_rastreio": "RC3GW4JLM3CA",
    "nota_fiscal": "933569",
    "pedido_cliente": "PED-150077",
    "destinatario": {
        "nome": "Casa Melo EIRELI",
        "cidade": "Londrina",
        "uf": "PR"
    },
    "origem": {
        "cidade": "Belo Horizonte",
        "uf": "MG"
    },
    "peso_kg": 643.41,
    "volumes": 13,
    "valor_mercadoria": 52827.32,
    "valor_frete": 2099.55,
    "status": "entregue",
    "previsao_entrega": "2026-12-06",
    "entregue_em": "2026-12-04T12:30:46-03:00",
    "criado_em": "2026-12-04T11:02:40-03:00",
    "atualizado_em": "2026-12-04T12:30:46-03:00",
    "ultima_ocorrencia": {
        "tipo": "entrega_realizada",
        "descricao": "Entrega realizada com sucesso",
        "local": "Londrina/PR",
        "ocorrido_em": "2026-12-04T12:30:46-03:00"
    },
    "ocorrencias": [
        {
            "tipo": "entrega_registrada",
            "descricao": "Entrega registrada no sistema da transportadora",
            "local": "Unidade Belo Horizonte/MG",
            "ocorrido_em": "2026-12-04T11:02:40-03:00"
        },
				...
		]
}
```

--

### Teste de acesso externo à API

```sh
curl -sS "https://rotacerta.solucoesterceirizadas.com.br/api/_/v2/painel/resumo" \
-H "accept: application/json" \
-H "authorization: $TOKEN_ROTACERTA" \
-H "x-rc-client: portal-web/3.4.1" | jq .
```

```json
{
	"por_status": {
		"em_transferencia": 14,
		"cancelada": 61,
		"entregue": 1250,
		"ocorrencia": 3,
		"aguardando_coleta": 14,
		"devolvida": 91,
		"coletada": 11,
		"em_rota_entrega": 6
	},
	"entregues_hoje": 201,
	"por_dia": [
		{
			"dia": "2026-11-21",
			"criadas": 22,
			"entregues": 17
		},
		{
			"dia": "2026-11-22",
			"criadas": 24,
			"entregues": 12
		},
		{
			"dia": "2026-11-23",
			"criadas": 11,
			"entregues": 19
		},
		{
			"dia": "2026-11-24",
			"criadas": 12,
			"entregues": 20
		},
		{
			"dia": "2026-11-25",
			"criadas": 20,
			"entregues": 21
		},
		{
			"dia": "2026-11-26",
			"criadas": 23,
			"entregues": 14
		},
		{
			"dia": "2026-11-27",
			"criadas": 20,
			"entregues": 10
		},
		{
			"dia": "2026-11-28",
			"criadas": 18,
			"entregues": 15
		},
		{
			"dia": "2026-11-29",
			"criadas": 13,
			"entregues": 19
		},
		{
			"dia": "2026-11-30",
			"criadas": 14,
			"entregues": 13
		},
		{
			"dia": "2026-12-01",
			"criadas": 14,
			"entregues": 19
		},
		{
			"dia": "2026-12-02",
			"criadas": 16,
			"entregues": 13
		},
		{
			"dia": "2026-12-03",
			"criadas": 25,
			"entregues": 27
		},
		{
			"dia": "2026-12-04",
			"criadas": 238,
			"entregues": 201
		}
	],
	"indicadores": {
		"pontualidade": 0.895,
		"em_transito": 34,
		"atrasadas": 0,
		"tempo_medio_dias": 2.1
	},
	"por_uf": {
		"BA": 3,
		"CE": 1,
		"GO": 1,
		"MA": 3,
		"MG": 2,
		"MS": 1,
		"MT": 1,
		"PA": 2,
		"PB": 1,
		"PE": 1,
		"PR": 3,
		"RJ": 4,
		"RN": 2,
		"RR": 1,
		"RS": 1,
		"SC": 2,
		"SP": 5
	}
}
```
