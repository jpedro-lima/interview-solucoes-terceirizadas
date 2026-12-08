import type { Delivery } from '@/api/types'
import { StatusBadge } from '@/components/StatusBadge'
import {
	Table,
	TableBody,
	TableCell,
	TableHead,
	TableHeader,
	TableRow,
} from '@/components/ui/table'
import { formatDate, formatDateTime, formatTimeAgo } from '@/lib/format'
import { cn } from '@/lib/utils'

const EMPTY = '—'

export function DeliveriesTable({
	deliveries,
	dimmed,
	onSelect,
}: {
	deliveries: Delivery[]
	dimmed: boolean
	onSelect: (delivery: Delivery) => void
}) {
	return (
		<div
			className={cn('rounded-lg border bg-background', dimmed && 'opacity-60')}>
			{/* Aparência de planilha: grade em todas as células e cabeçalho destacado. */}
			<Table className='[&_td]:border-r [&_td:last-child]:border-r-0 [&_th]:border-r [&_th]:bg-muted [&_th:last-child]:border-r-0'>
				<TableHeader>
					<TableRow className='hover:bg-transparent'>
						<TableHead>Código</TableHead>
						<TableHead>Nota fiscal</TableHead>
						<TableHead>Destinatário</TableHead>
						<TableHead>Destino</TableHead>
						<TableHead>Status</TableHead>
						<TableHead>Previsão</TableHead>
						<TableHead>Atualização</TableHead>
					</TableRow>
				</TableHeader>
				<TableBody>
					{deliveries.map((delivery) => (
						<TableRow
							key={delivery.codigo_rastreio}
							className='cursor-pointer hover:bg-muted'
							onClick={() => onSelect(delivery)}>
							<TableCell>
								{/* Botão para o detalhe abrir também pelo teclado; o clique sobe até a linha. */}
								<button
									type='button'
									className='font-mono font-medium hover:underline'>
									{delivery.codigo_rastreio}
								</button>
							</TableCell>
							<TableCell>{delivery.nota_fiscal ?? EMPTY}</TableCell>
							<TableCell
								className='max-w-72 truncate'
								title={delivery.destinatario.nome ?? undefined}>
								{delivery.destinatario.nome ?? EMPTY}
							</TableCell>
							<TableCell>
								{delivery.destinatario.cidade}/{delivery.destinatario.uf}
							</TableCell>
							<TableCell>
								<StatusBadge status={delivery.status} />
							</TableCell>
							<TableCell>
								{delivery.previsao_entrega
									? formatDate(delivery.previsao_entrega)
									: EMPTY}
							</TableCell>
							<TableCell className='text-muted-foreground'>
								<time
									dateTime={delivery.atualizado_em}
									title={formatDateTime(delivery.atualizado_em)}>
									{formatTimeAgo(delivery.atualizado_em)}
								</time>
							</TableCell>
						</TableRow>
					))}
				</TableBody>
			</Table>
		</div>
	)
}
