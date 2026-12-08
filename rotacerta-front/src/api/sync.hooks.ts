import {
	keepPreviousData,
	queryOptions,
	useMutation,
	useQuery,
	useQueryClient,
} from '@tanstack/react-query'
import { api, POLLING_MS, toastError } from '@/api/axios'
import type {
	ExternalRequest,
	Metrics,
	Page,
	RequestFilters,
	SyncState,
	SyncTrigger,
} from '@/api/types'

const FAST_POLLING_MS = 10_000
const REFRESH_WAIT_LIMIT_MS = 20_000
const REFRESH_WAIT_STEP_MS = 1_000

type RequestListParams = RequestFilters & { por_pagina: number }

const syncApi = {
	state: (signal: AbortSignal) =>
		api.get<SyncState>('/sincronizacao', { signal }).then(({ data }) => data),
	trigger: () =>
		api.post<SyncTrigger>('/sincronizacao').then(({ data }) => data),
	requests: (params: RequestListParams, signal: AbortSignal) =>
		api
			.get<Page<ExternalRequest>>('/requisicoes', { params, signal })
			.then(({ data }) => data),
	metrics: (signal: AbortSignal) =>
		api.get<Metrics>('/metricas', { signal }).then(({ data }) => data),
}

const syncKeys = {
	all: ['sync'] as const,
	state: () => [...syncKeys.all, 'state'] as const,
	requests: (params: RequestListParams) =>
		[...syncKeys.all, 'requests', params] as const,
	metrics: () => [...syncKeys.all, 'metrics'] as const,
}

const syncStateQuery = queryOptions({
	queryKey: syncKeys.state(),
	queryFn: ({ signal }) => syncApi.state(signal),

	refetchInterval: (query) => {
		const state = query.state.data
		const busy =
			state && (state.historico.pendentes > 0 || state.estado === 'pausada')
		return busy ? FAST_POLLING_MS : POLLING_MS
	},
	meta: { errorMessage: 'Erro ao carregar o estado da sincronização' },
})

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

export function useSyncStateQuery() {
	return useQuery(syncStateQuery)
}

export function useRefreshSyncMutation() {
	const queryClient = useQueryClient()

	return useMutation({
		mutationFn: async (syncedAt: string | null) => {
			await syncApi.trigger()
			const deadline = Date.now() + REFRESH_WAIT_LIMIT_MS
			while (Date.now() < deadline) {
				await sleep(REFRESH_WAIT_STEP_MS)
				const state = await queryClient.fetchQuery({
					...syncStateQuery,
					staleTime: 0,
				})
				if (state.sincronizado_em !== syncedAt) break
			}
		},
		onError: (error) => toastError(error, 'Erro ao atualizar os dados'),
		onSettled: () => queryClient.invalidateQueries(),
	})
}

export function useExternalRequestsQuery(params: RequestListParams) {
	return useQuery({
		queryKey: syncKeys.requests(params),
		queryFn: ({ signal }) => syncApi.requests(params, signal),
		placeholderData: keepPreviousData,
		meta: { errorMessage: 'Erro ao carregar as requisições' },
	})
}

export function useMetricsQuery() {
	return useQuery({
		queryKey: syncKeys.metrics(),
		queryFn: ({ signal }) => syncApi.metrics(signal),
		meta: { errorMessage: 'Erro ao carregar as métricas' },
	})
}
