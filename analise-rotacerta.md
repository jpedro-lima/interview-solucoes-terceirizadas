## Aqui irei consolidar todas as minhas impressões analisando o painel modelo do teste prático

### Notas

- SSL, já no login o app retornou o html do servidor. (Next? Django?)
- Autenticação via authorization: Bearer token
- Ao atualizar as informações a cada 30s, é executado a request em entregas
- Ao clicar na linha da tabela "Atualizados recentemente", abre um drawer com as informações de entregas/{id}
- A API usada é interna ao SSL, não ficou claro qual API devo usar para meus testes e o que será usado na avaliação técnica
- Sou a empresa Atacadista Vasconcelos Ltda. e a plataforma tem como propósito acompanhar minhas entregas.
- Há filtros no painel grafico de estados. Ao clicar sou direcionao ao Entregas com o filtro aplicado

---

### Sessão:

request: POST `https://rotacerta.solucoesterceirizadas.com.br/api/_/auth/sessao`  
payload: `{login: "", senha: ""}`

```
{
    "access_token": "",
    "expira_em": "2026-12-04T12:19:36-03:00",
    "liberado": true (se eu colocar liberado true fora do período, a aplicação responde?)
}
```

### Resumo

request: GET `https://rotacerta.solucoesterceirizadas.com.br/api/_/v2/painel/resumo`

```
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

request: `here`
payload:`here`

```

```

### Entregas

request: GET `https://rotacerta.solucoesterceirizadas.com.br/api/_/v2/entregas?ordenar=-atualizado_em&por_pagina=8`
QueryString:`ordernar=-atualizado_em` `por_pagina=8`

```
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

```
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
