import { useExternalRequestsQuery, useMetricsQuery } from '@/api/sync.hooks'
import { PageHeader } from '@/components/PageHeader'
import { Pagination } from '@/components/Pagination'
import { RequestCard } from '@/components/RequestCard'
import { RequestFiltersBar } from '@/components/RequestFiltersBar'
import { RequestMetrics } from '@/components/RequestMetrics'
import { RouteReport } from '@/components/RouteReport'
import {
	Card,
	CardContent,
	CardDescription,
	CardFooter,
	CardHeader,
	CardTitle,
} from '@/components/ui/card'
import { useFilters } from '@/context/filters'
import { formatNumber } from '@/lib/format'
import { cn } from '@/lib/utils'

const PAGE_SIZE = 20

export function RequestsPage() {
	const { requestFilters, updateRequestFilters } = useFilters()
	const metrics = useMetricsQuery()
	const requests = useExternalRequestsQuery({ ...requestFilters, por_pagina: PAGE_SIZE })
	const page = requests.data

	return (
		<div className='space-y-6'>
			<PageHeader
				title='Requisições'
				description='Chamadas feitas à API da RotaCerta: métricas por rota e o log de cada tentativa.'
			/>

			{metrics.data && (
				<>
					<RequestMetrics metrics={metrics.data} />
					<RouteReport routes={metrics.data.por_rota} />
				</>
			)}

			<Card className='bg-muted/40'>
				<CardHeader className='border-b'>
					<CardTitle>Log de requisições</CardTitle>
					<CardDescription>
						Cada tentativa de chamada à API externa, da mais recente para a mais antiga.
					</CardDescription>
				</CardHeader>
				<CardContent className='space-y-4'>
					<RequestFiltersBar routes={metrics.data?.por_rota.map((route) => route.rota) ?? []} />
					{page && page.itens.length === 0 && (
						<p className='py-12 text-center text-sm text-muted-foreground'>
							Nenhuma requisição com esses filtros.
						</p>
					)}
					{page && page.itens.length > 0 && (
						<div
							className={cn(
								'space-y-2',
								requests.isPlaceholderData && 'opacity-60',
							)}
						>
							{page.itens.map((request) => (
								<RequestCard key={request.id} request={request} />
							))}
						</div>
					)}
				</CardContent>
				{page && (
					<CardFooter className='border-t'>
						<Pagination
							page={requestFilters.pagina}
							totalPages={page.total_paginas}
							summary={`${formatNumber(page.total)} requisições`}
							onPageChange={(pagina) => updateRequestFilters({ pagina })}
						/>
					</CardFooter>
				)}
			</Card>
		</div>
	)
}
