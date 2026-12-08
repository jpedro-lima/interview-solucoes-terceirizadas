import { ChevronRight } from 'lucide-react'
import type { RouteMetrics } from '@/api/types'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import {
	Table,
	TableBody,
	TableCell,
	TableHead,
	TableHeader,
	TableRow,
} from '@/components/ui/table'
import { formatNumber, formatPercent } from '@/lib/format'

const failureRate = (falha: number, total: number) => formatPercent(total ? falha / total : 0)

// Começa fechado: o log é o assunto principal da página.
export function RouteReport({ routes }: { routes: RouteMetrics[] }) {
	return (
		<Collapsible asChild>
			<Card size='sm'>
				<CardHeader>
					<CollapsibleTrigger className='group/trigger flex items-center gap-2 text-left'>
						<ChevronRight className='size-4 shrink-0 text-muted-foreground transition-transform group-data-[state=open]/trigger:rotate-90' />
						<div className='space-y-1'>
							<CardTitle>Relatório por rotas</CardTitle>
							<CardDescription>
								Total, sucesso, falha e taxa de falha de cada uma das {routes.length} rotas chamadas.
							</CardDescription>
						</div>
					</CollapsibleTrigger>
				</CardHeader>
				<CollapsibleContent asChild>
					<CardContent>
						<Table>
							<TableHeader>
								<TableRow>
									<TableHead>Rota</TableHead>
									<TableHead className='text-right'>Total</TableHead>
									<TableHead className='text-right'>Sucesso</TableHead>
									<TableHead className='text-right'>Falha</TableHead>
									<TableHead className='text-right'>Taxa de falha</TableHead>
								</TableRow>
							</TableHeader>
							<TableBody>
								{routes.map((route) => (
									<TableRow key={route.rota}>
										<TableCell className='font-mono text-xs'>{route.rota}</TableCell>
										<TableCell className='text-right tabular-nums'>{formatNumber(route.total)}</TableCell>
										<TableCell className='text-right tabular-nums'>{formatNumber(route.sucesso)}</TableCell>
										<TableCell className='text-right tabular-nums'>{formatNumber(route.falha)}</TableCell>
										<TableCell className='text-right tabular-nums'>
											{failureRate(route.falha, route.total)}
										</TableCell>
									</TableRow>
								))}
							</TableBody>
						</Table>
					</CardContent>
				</CollapsibleContent>
			</Card>
		</Collapsible>
	)
}
