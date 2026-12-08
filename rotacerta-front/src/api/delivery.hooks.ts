import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { api, POLLING_MS } from '@/api/axios'
import type { DeliveryDetail, DeliveryFilters, DeliveryPage } from '@/api/types'

const PENDING_HISTORY_POLLING_MS = 3_000

type DeliveryListParams = DeliveryFilters & { por_pagina: number }

const deliveryApi = {
	list: (params: DeliveryListParams, signal: AbortSignal) =>
		api
			.get<DeliveryPage>('/entregas', { params, signal })
			.then(({ data }) => data),
	detail: (codigo: string, signal: AbortSignal) =>
		api
			.get<DeliveryDetail>(`/entregas/${encodeURIComponent(codigo)}`, {
				signal,
			})
			.then(({ data }) => data),
}

const deliveryKeys = {
	all: ['deliveries'] as const,
	list: (params: DeliveryListParams) =>
		[...deliveryKeys.all, 'list', params] as const,
	detail: (codigo: string) => [...deliveryKeys.all, 'detail', codigo] as const,
}

export function useDeliveriesQuery(params: DeliveryListParams) {
	return useQuery({
		queryKey: deliveryKeys.list(params),
		queryFn: ({ signal }) => deliveryApi.list(params, signal),
		placeholderData: keepPreviousData,
		meta: { errorMessage: 'Erro ao carregar as entregas' },
	})
}

export function useDeliveryQuery(codigo: string, enabled: boolean) {
	return useQuery({
		queryKey: deliveryKeys.detail(codigo),
		queryFn: ({ signal }) => deliveryApi.detail(codigo, signal),
		enabled,

		refetchInterval: (current) =>
			current.state.data?.historico_pendente
				? PENDING_HISTORY_POLLING_MS
				: POLLING_MS,
		meta: { errorMessage: 'Erro ao carregar a entrega' },
	})
}
