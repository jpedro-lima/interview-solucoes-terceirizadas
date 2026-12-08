import { useMemo, useState, type ReactNode } from 'react'
import {
	DEFAULT_DELIVERY_FILTERS,
	DEFAULT_REQUEST_FILTERS,
	FiltersContext,
	type FiltersContextValue,
} from '@/context/filters'

export function FiltersProvider({ children }: { children: ReactNode }) {
	const [deliveryFilters, setDeliveryFilters] = useState(
		DEFAULT_DELIVERY_FILTERS,
	)
	const [requestFilters, setRequestFilters] = useState(DEFAULT_REQUEST_FILTERS)

	const value = useMemo<FiltersContextValue>(
		() => ({
			deliveryFilters,
			updateDeliveryFilters: (changes) =>
				setDeliveryFilters((current) => ({
					...current,
					pagina: 1,
					...changes,
				})),
			requestFilters,
			updateRequestFilters: (changes) =>
				setRequestFilters((current) => ({ ...current, pagina: 1, ...changes })),
		}),
		[deliveryFilters, requestFilters],
	)

	return <FiltersContext value={value}>{children}</FiltersContext>
}
