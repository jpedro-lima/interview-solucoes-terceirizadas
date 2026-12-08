export type DeliveryStatus =
	| 'aguardando_coleta'
	| 'coletada'
	| 'em_transferencia'
	| 'em_rota_entrega'
	| 'entregue'
	| 'ocorrencia'
	| 'devolvida'
	| 'cancelada'

export type DeliveryOrder =
	| '-criado_em'
	| 'criado_em'
	| '-atualizado_em'
	| 'atualizado_em'

export type SyncTask =
	| 'carga_inicial'
	| 'monitoramento'
	| 'historico'
	| 'sob_demanda'
	| 'resumo'
	| 'sessao'

export type Page<T> = {
	itens: T[]
	pagina: number
	por_pagina: number
	total: number
	total_paginas: number
}

// --- Entregas ---

export type Recipient = {
	nome: string | null
	cidade: string
	uf: string
}

export type Origin = {
	cidade: string
	uf: string
}

export type LatestOccurrence = {
	tipo: string
	descricao: string | null
	local: string | null
	ocorrido_em: string
}

export type Occurrence = LatestOccurrence & {
	id: number
}

// status e tipo são gravados como chegam da API externa: um valor novo lá fora não pode quebrar a tela.
export type Delivery = {
	codigo_rastreio: string
	nota_fiscal: string | null
	pedido_cliente: string | null
	destinatario: Recipient
	origem: Origin
	peso_kg: number | null
	volumes: number | null
	valor_mercadoria: number | null
	valor_frete: number | null
	status: string
	previsao_entrega: string | null
	entregue_em: string | null
	criado_em: string
	atualizado_em: string
	historico_em: string | null
	ultima_ocorrencia: LatestOccurrence | null
}

export type DeliveryDetail = Delivery & {
	historico_pendente: boolean
	ocorrencias: Occurrence[]
}

export type DeliveryPage = Page<Delivery> & {
	sincronizado_em: string | null
}

// Os filtros que o front usa (a API também aceita atualizado_desde).
export type DeliveryFilters = {
	busca: string
	status: DeliveryStatus | null
	uf_destino: string | null
	ordenar: DeliveryOrder
	pagina: number
}

// --- Sincronização ---

export type FormatReport = {
	faltando: string[]
	novos: string[]
	variaveis: Record<string, string>
}

export type SyncState = {
	estado: 'ativa' | 'pausada' | 'travada'
	erro: { erro: string | null; mensagem: string; desde: string | null } | null
	carga_inicial: { cursor: string | null; concluida: boolean }
	monitoramento: {
		cursor: string | null
		ultimo_ciclo_em: string | null
		novas: number | null
		atualizadas: number | null
		sem_mudanca: number | null
	}
	historico: { pendentes: number; total: number }
	formato: Record<string, FormatReport>
	sincronizado_em: string | null
	erros_recentes: { tarefa: SyncTask; mensagem: string; em: string }[]
}

export type SyncTrigger = {
	iniciado: boolean
}

// --- Requisições à API externa ---

export type ExternalRequest = {
	id: number
	criado_em: string
	tarefa: SyncTask
	metodo: string
	rota: string
	url: string
	status: number
	sucesso: boolean
	tentativa: number
	duracao_ms: number
	erro: string | null
	formato: FormatReport | null
}

// Os filtros que o front usa (a API também aceita tarefa e desde).
// rota e status são comparados por igualdade; faltando = true traz só as respostas
// em que faltou algum item obrigatório.
export type RequestFilters = {
	sucesso: boolean | null
	status: number | null
	rota: string | null
	faltando: boolean | null
	pagina: number
}

export type RouteMetrics = {
	rota: string
	total: number
	sucesso: number
	falha: number
}

export type Metrics = {
	total: number
	sucesso: number
	falha: number
	por_rota: RouteMetrics[]
}
