import type { DeliveryOrder, DeliveryStatus, SyncTask } from '@/api/types'

export const TASK_LABELS: Record<SyncTask, string> = {
	carga_inicial: 'Carga inicial',
	monitoramento: 'Monitoramento',
	historico: 'Histórico',
	sob_demanda: 'Sob demanda',
	resumo: 'Resumo',
	sessao: 'Sessão',
}

// Os mesmos rótulos do portal (relatorio-sondagem.md, seção 6).
export const STATUS_LABELS: Record<DeliveryStatus, string> = {
	aguardando_coleta: 'Aguardando coleta',
	coletada: 'Coletada',
	em_transferencia: 'Em transferência',
	em_rota_entrega: 'Saiu para entrega',
	entregue: 'Entregue',
	ocorrencia: 'Com ocorrência',
	devolvida: 'Devolvida',
	cancelada: 'Cancelada',
}

const OCCURRENCE_LABELS: Record<string, string> = {
	entrega_registrada: 'Entrega registrada',
	coleta_realizada: 'Coleta realizada',
	saida_filial: 'Saída da filial',
	saiu_para_entrega: 'Saiu para entrega',
	entrega_realizada: 'Entrega realizada',
	destinatario_ausente: 'Destinatário ausente',
	endereco_nao_localizado: 'Endereço não localizado',
	nova_tentativa: 'Nova tentativa',
	avaria: 'Avaria',
	atraso_transferencia: 'Atraso na transferência',
	devolucao: 'Devolução',
	cancelamento: 'Cancelamento',
}

// status e tipo chegam como a API externa manda: um valor novo aparece como veio, sem quebrar a tela.
export function statusLabel(status: string): string {
	return STATUS_LABELS[status as DeliveryStatus] ?? status
}

export function occurrenceLabel(tipo: string): string {
	return OCCURRENCE_LABELS[tipo] ?? tipo
}

export const ORDER_LABELS: Record<DeliveryOrder, string> = {
	'-criado_em': 'Criação: mais recentes',
	criado_em: 'Criação: mais antigas',
	'-atualizado_em': 'Atualização: mais recentes',
	atualizado_em: 'Atualização: mais antigas',
}

export const UFS = [
	'AC', 'AL', 'AM', 'AP', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MG', 'MS', 'MT', 'PA',
	'PB', 'PE', 'PI', 'PR', 'RJ', 'RN', 'RO', 'RR', 'RS', 'SC', 'SE', 'SP', 'TO',
]
