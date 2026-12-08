import { createContext, use } from 'react'
import type { DeliveryFilters, RequestFilters } from '@/api/types'

export const DEFAULT_DELIVERY_FILTERS: DeliveryFilters = {
	busca: '',
	status: null,
	uf_destino: null,
	ordenar: '-criado_em',
	pagina: 1,
}

export const DEFAULT_REQUEST_FILTERS: RequestFilters = {
	sucesso: null,
	status: null,
	rota: null,
	faltando: null,
	pagina: 1,
}

export type FiltersContextValue = {
	deliveryFilters: DeliveryFilters
	updateDeliveryFilters: (changes: Partial<DeliveryFilters>) => void
	requestFilters: RequestFilters
	updateRequestFilters: (changes: Partial<RequestFilters>) => void
}

export const FiltersContext = createContext<FiltersContextValue | null>(null)

export function useFilters(): FiltersContextValue {
	const value = use(FiltersContext)
	if (!value)
		throw new Error('useFilters precisa estar dentro do FiltersProvider.')
	return value
}
