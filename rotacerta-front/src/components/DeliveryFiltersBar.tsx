import { Search } from 'lucide-react'
import type { DeliveryFilters, DeliveryOrder, DeliveryStatus } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { DEFAULT_DELIVERY_FILTERS, useFilters } from '@/context/filters'
import { ORDER_LABELS, STATUS_LABELS, UFS } from '@/lib/labels'

// O Select do Radix não aceita valor vazio: "todas" representa o filtro desligado (null).
const ALL = 'todas'

const FILTER_KEYS = Object.keys(DEFAULT_DELIVERY_FILTERS).filter(
	(key) => key !== 'pagina',
) as (keyof DeliveryFilters)[]

export function DeliveryFiltersBar() {
	const { deliveryFilters: filters, updateDeliveryFilters: update } = useFilters()
	const active = FILTER_KEYS.some((key) => filters[key] !== DEFAULT_DELIVERY_FILTERS[key])

	return (
		<div className='flex flex-wrap items-center gap-2'>
			{/* A busca só vale no Enter. A key recria o campo quando a busca muda por fora (Limpar filtros). */}
			<form
				key={filters.busca}
				className='relative'
				onSubmit={(event) => {
					event.preventDefault()
					const busca = new FormData(event.currentTarget).get('busca')
					update({ busca: String(busca ?? '').trim() })
				}}
			>
				<Search className='pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground' />
				<Input
					name='busca'
					defaultValue={filters.busca}
					aria-label='Busca'
					title='Código, nota fiscal, pedido, destinatário ou cidade. Enter para buscar.'
					placeholder='Buscar e tecle Enter'
					className='w-72 bg-background pl-8'
				/>
			</form>

			<Select
				value={filters.status ?? ALL}
				onValueChange={(value) =>
					update({ status: value === ALL ? null : (value as DeliveryStatus) })
				}
			>
				<SelectTrigger aria-label='Status' className='bg-background'>
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					<SelectItem value={ALL}>Todos os status</SelectItem>
					{Object.entries(STATUS_LABELS).map(([status, label]) => (
						<SelectItem key={status} value={status}>
							{label}
						</SelectItem>
					))}
				</SelectContent>
			</Select>

			<Select
				value={filters.uf_destino ?? ALL}
				onValueChange={(value) => update({ uf_destino: value === ALL ? null : value })}
			>
				<SelectTrigger aria-label='UF de destino' className='bg-background'>
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					<SelectItem value={ALL}>Todas as UFs</SelectItem>
					{UFS.map((uf) => (
						<SelectItem key={uf} value={uf}>
							{uf}
						</SelectItem>
					))}
				</SelectContent>
			</Select>

			<Select
				value={filters.ordenar}
				onValueChange={(value) => update({ ordenar: value as DeliveryOrder })}
			>
				<SelectTrigger aria-label='Ordenação' className='bg-background'>
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					{Object.entries(ORDER_LABELS).map(([order, label]) => (
						<SelectItem key={order} value={order}>
							{label}
						</SelectItem>
					))}
				</SelectContent>
			</Select>

			<Button variant='ghost' disabled={!active} onClick={() => update(DEFAULT_DELIVERY_FILTERS)}>
				Limpar filtros
			</Button>
		</div>
	)
}
