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
    "expira_em": "",
    "liberado": true (se eu colocar liberado true fora do período, a aplicação responde?)
}
```

request: POST `https://rotacerta.solucoesterceirizadas.com.br/api/_/auth/renovar`  
nota: request automatica para renovação do token

### Estado

request: GET `https://rotacerta.solucoesterceirizadas.com.br/api/_/conta/estado`

```json
{
	"nome_empresa": "",
	"login": "",
	"liberado": true,
	"fim_em": "",
	"envio_link": "",
	"encerrado": false,
	"prazo_envio_em": "",
	"perfil": ""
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
				"dia": "",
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
            "codigo_rastreio": "",
            "nota_fiscal": "",
            "pedido_cliente": "",
            "destinatario": {
                "nome": "",
                "cidade": "",
                "uf": ""
            },
            "origem": {
                "cidade": "",
                "uf": ""
            },
            "peso_kg": 400.34,
            "volumes": 13,
            "valor_mercadoria": 383.13,
            "valor_frete": 331.77,
            "status": "",
            "previsao_entrega": "",
            "entregue_em": null,
            "criado_em": "",
            "atualizado_em": "",
            "ultima_ocorrencia": {
                "tipo": "",
                "descricao": "",
                "local": "",
                "ocorrido_em": ""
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

request: GET `https://rotacerta.solucoesterceirizadas.com.br/api/_/v2/entregas/{codigo}`

```json
{
    "codigo_rastreio": "",
    "nota_fiscal": "",
    "pedido_cliente": "",
    "destinatario": {
        "nome": "",
        "cidade": "",
        "uf": ""
    },
    "origem": {
        "cidade": "",
        "uf": ""
    },
    "peso_kg": 643.41,
    "volumes": 13,
    "valor_mercadoria": 52827.32,
    "valor_frete": 2099.55,
    "status": "",
    "previsao_entrega": "",
    "entregue_em": "",
    "criado_em": "",
    "atualizado_em": "",
    "ultima_ocorrencia": {
        "tipo": "",
        "descricao": "",
        "local": "",
        "ocorrido_em": ""
    },
    "ocorrencias": [
        {
            "tipo": "",
            "descricao": "",
            "local": "",
            "ocorrido_em": ""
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
			"dia": "",
			"criadas": 22,
			"entregues": 17
		},
		{
			"dia": "",
			"criadas": 24,
			"entregues": 12
		},
		{
			"dia": "",
			"criadas": 11,
			"entregues": 19
		},
		{
			"dia": "",
			"criadas": 12,
			"entregues": 20
		},
		{
			"dia": "",
			"criadas": 20,
			"entregues": 21
		},
		{
			"dia": "",
			"criadas": 23,
			"entregues": 14
		},
		{
			"dia": "",
			"criadas": 20,
			"entregues": 10
		},
		{
			"dia": "",
			"criadas": 18,
			"entregues": 15
		},
		{
			"dia": "",
			"criadas": 13,
			"entregues": 19
		},
		{
			"dia": "",
			"criadas": 14,
			"entregues": 13
		},
		{
			"dia": "",
			"criadas": 14,
			"entregues": 19
		},
		{
			"dia": "",
			"criadas": 16,
			"entregues": 13
		},
		{
			"dia": "",
			"criadas": 25,
			"entregues": 27
		},
		{
			"dia": "",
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
