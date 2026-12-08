import type { Metrics } from '@/api/types'
import { Card, CardDescription, CardHeader } from '@/components/ui/card'
import { formatNumber, formatPercent } from '@/lib/format'

export function RequestMetrics({ metrics }: { metrics: Metrics }) {
	const tiles = [
		{ label: 'Total', value: formatNumber(metrics.total) },
		{ label: 'Sucesso', value: formatNumber(metrics.sucesso) },
		{ label: 'Falha', value: formatNumber(metrics.falha) },
		{ label: 'Taxa de falha', value: formatPercent(metrics.total ? metrics.falha / metrics.total : 0) },
	]

	return (
		<div className='grid grid-cols-2 gap-4 lg:grid-cols-4'>
			{tiles.map((tile) => (
				<Card key={tile.label} size='sm'>
					<CardHeader>
						<CardDescription>{tile.label}</CardDescription>
						<div className='text-2xl font-semibold tabular-nums'>{tile.value}</div>
					</CardHeader>
				</Card>
			))}
		</div>
	)
}
