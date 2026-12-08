import { useState } from 'react'
import { useDeliveriesQuery } from '@/api/delivery.hooks'
import type { Delivery } from '@/api/types'
import { DeliveriesTable } from '@/components/DeliveriesTable'
import { DeliveryDetailSheet } from '@/components/DeliveryDetailSheet'
import { DeliveryFiltersBar } from '@/components/DeliveryFiltersBar'
import { PageHeader } from '@/components/PageHeader'
import { Pagination } from '@/components/Pagination'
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

const PAGE_SIZE = 20

export function DeliveriesPage() {
	const { deliveryFilters, updateDeliveryFilters } = useFilters()
	const deliveries = useDeliveriesQuery({ ...deliveryFilters, por_pagina: PAGE_SIZE })
	const [selected, setSelected] = useState<Delivery | null>(null)
	const [detailOpen, setDetailOpen] = useState(false)
	const page = deliveries.data

	return (
		<div className='space-y-6'>
			<PageHeader
				title='Entregas'
				description='Consulta das entregas, com filtros, paginação e o histórico de cada uma.'
			/>

			<Card className='bg-muted/40'>
				<CardHeader className='border-b'>
					<CardTitle>Planilha de entregas</CardTitle>
					<CardDescription>
						Clique numa linha para ver o detalhe e a linha do tempo das ocorrências.
					</CardDescription>
				</CardHeader>
				<CardContent className='space-y-4'>
					<DeliveryFiltersBar />
					{page && page.itens.length === 0 && (
						<p className='py-12 text-center text-sm text-muted-foreground'>
							Nenhuma entrega com esses filtros.
						</p>
					)}
					{page && page.itens.length > 0 && (
						<DeliveriesTable
							deliveries={page.itens}
							dimmed={deliveries.isPlaceholderData}
							onSelect={(delivery) => {
								setSelected(delivery)
								setDetailOpen(true)
							}}
						/>
					)}
				</CardContent>
				{page && (
					<CardFooter className='border-t'>
						<Pagination
							page={deliveryFilters.pagina}
							totalPages={page.total_paginas}
							summary={`${formatNumber(page.total)} entregas`}
							onPageChange={(pagina) => updateDeliveryFilters({ pagina })}
						/>
					</CardFooter>
				)}
			</Card>

			<DeliveryDetailSheet delivery={selected} open={detailOpen} onOpenChange={setDetailOpen} />
		</div>
	)
}
