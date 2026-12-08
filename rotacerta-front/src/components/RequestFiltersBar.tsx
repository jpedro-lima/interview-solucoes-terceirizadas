import type { RequestFilters } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { DEFAULT_REQUEST_FILTERS, useFilters } from '@/context/filters'

// O Select do Radix não aceita valor vazio: "todas" representa o filtro desligado (null).
const ALL = 'todas'

// Os status que a API externa devolve (medidos na sondagem); 0 = timeout ou erro de rede.
const STATUS_OPTIONS = [200, 400, 401, 404, 429, 500, 502, 503, 504, 0]

const FILTER_KEYS = Object.keys(DEFAULT_REQUEST_FILTERS).filter(
	(key) => key !== 'pagina',
) as (keyof RequestFilters)[]

export function RequestFiltersBar({ routes }: { routes: string[] }) {
	const { requestFilters: filters, updateRequestFilters: update } = useFilters()
	const active = FILTER_KEYS.some((key) => filters[key] !== DEFAULT_REQUEST_FILTERS[key])
	const routeOptions = filters.rota && !routes.includes(filters.rota) ? [...routes, filters.rota] : routes

	return (
		<div className='flex flex-wrap items-center gap-2'>
			<Select
				value={filters.sucesso === null ? ALL : String(filters.sucesso)}
				onValueChange={(value) => update({ sucesso: value === ALL ? null : value === 'true' })}
			>
				<SelectTrigger aria-label='Resultado' className='bg-background'>
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					<SelectItem value={ALL}>Sucesso e falha</SelectItem>
					<SelectItem value='true'>Só sucesso</SelectItem>
					<SelectItem value='false'>Só falha</SelectItem>
				</SelectContent>
			</Select>

			<Select
				value={filters.status === null ? ALL : String(filters.status)}
				onValueChange={(value) => update({ status: value === ALL ? null : Number(value) })}
			>
				<SelectTrigger aria-label='Status HTTP' className='bg-background'>
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					<SelectItem value={ALL}>Todos os status</SelectItem>
					{STATUS_OPTIONS.map((status) => (
						<SelectItem key={status} value={String(status)}>
							{status === 0 ? '0 (timeout ou erro de rede)' : status}
						</SelectItem>
					))}
				</SelectContent>
			</Select>

			<Select
				value={filters.rota ?? ALL}
				onValueChange={(value) => update({ rota: value === ALL ? null : value })}
			>
				<SelectTrigger aria-label='Rota' className='bg-background'>
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					<SelectItem value={ALL}>Todas as rotas</SelectItem>
					{routeOptions.map((route) => (
						<SelectItem key={route} value={route} className='font-mono'>
							{route}
						</SelectItem>
					))}
				</SelectContent>
			</Select>

			<div className='flex items-center gap-2'>
				<Checkbox
					id='requests-missing'
					checked={filters.faltando === true}
					onCheckedChange={(checked) => update({ faltando: checked === true ? true : null })}
				/>
				<Label htmlFor='requests-missing'>Só com item obrigatório faltando</Label>
			</div>

			<Button variant='ghost' disabled={!active} onClick={() => update(DEFAULT_REQUEST_FILTERS)}>
				Limpar filtros
			</Button>
		</div>
	)
}
