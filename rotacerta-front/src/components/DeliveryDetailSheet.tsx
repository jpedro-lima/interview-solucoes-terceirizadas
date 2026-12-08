import { LoaderCircle } from 'lucide-react'
import type { ReactNode } from 'react'
import { useDeliveryQuery } from '@/api/delivery.hooks'
import type { Delivery, Occurrence } from '@/api/types'
import { StatusBadge } from '@/components/StatusBadge'
import {
	Sheet,
	SheetContent,
	SheetDescription,
	SheetHeader,
	SheetTitle,
} from '@/components/ui/sheet'
import {
	formatCurrency,
	formatDate,
	formatDateTime,
	formatNumber,
	formatWeight,
} from '@/lib/format'
import { occurrenceLabel } from '@/lib/labels'
import { cn } from '@/lib/utils'

const EMPTY = '—'

function Section({ title, children }: { title: string; children: ReactNode }) {
	return (
		<section className='space-y-2'>
			<h3 className='text-xs font-medium tracking-wide text-muted-foreground uppercase'>{title}</h3>
			<dl className='grid grid-cols-[9rem_minmax(0,1fr)] gap-x-3 gap-y-1.5'>{children}</dl>
		</section>
	)
}

function Field({ label, children }: { label: string; children: ReactNode }) {
	return (
		<>
			<dt className='text-muted-foreground'>{label}</dt>
			<dd className='break-words'>{children}</dd>
		</>
	)
}

function Timeline({ occurrences }: { occurrences: Occurrence[] }) {
	if (occurrences.length === 0) {
		return <p className='text-muted-foreground'>Nenhuma ocorrência registrada.</p>
	}
	const sorted = [...occurrences].sort((a, b) => b.ocorrido_em.localeCompare(a.ocorrido_em))
	return (
		<ol className='space-y-4 border-l pl-5'>
			{sorted.map((occurrence, index) => (
				<li key={occurrence.id} className='relative'>
					<span
						className={cn(
							'absolute top-1 -left-[25px] size-2.5 rounded-full ring-4 ring-popover',
							index === 0 ? 'bg-foreground' : 'bg-muted-foreground/40',
						)}
					/>
					<div className='font-medium'>{occurrenceLabel(occurrence.tipo)}</div>
					<div className='text-xs text-muted-foreground'>
						{formatDateTime(occurrence.ocorrido_em)}
						{occurrence.local && ` · ${occurrence.local}`}
					</div>
					{occurrence.descricao && <p className='mt-1'>{occurrence.descricao}</p>}
				</li>
			))}
		</ol>
	)
}

// Abre na hora com os dados da linha clicada; o detalhe (com as ocorrências) chega em seguida.
// A entrega continua selecionada depois de fechar, para o conteúdo não sumir durante a animação.
export function DeliveryDetailSheet({
	delivery: selected,
	open,
	onOpenChange,
}: {
	delivery: Delivery | null
	open: boolean
	onOpenChange: (open: boolean) => void
}) {
	const detail = useDeliveryQuery(selected?.codigo_rastreio ?? '', open && selected !== null)
	const delivery = detail.data ?? selected

	return (
		<Sheet open={open} onOpenChange={onOpenChange}>
			<SheetContent className='w-full overflow-y-auto data-[side=right]:sm:max-w-xl'>
				{delivery && (
					<>
						<SheetHeader className='border-b'>
							<div className='flex items-center gap-3'>
								<SheetTitle className='font-mono text-base'>{delivery.codigo_rastreio}</SheetTitle>
								<StatusBadge status={delivery.status} />
							</div>
							<SheetDescription>
								{delivery.destinatario.nome ?? 'Destinatário sem nome'} ·{' '}
								{delivery.destinatario.cidade}/{delivery.destinatario.uf}
							</SheetDescription>
						</SheetHeader>

						<div className='space-y-6 px-4 pb-6'>
							<Section title='Identificação'>
								<Field label='Nota fiscal'>{delivery.nota_fiscal ?? EMPTY}</Field>
								<Field label='Pedido'>{delivery.pedido_cliente ?? EMPTY}</Field>
							</Section>

							<Section title='Destinatário e origem'>
								<Field label='Destinatário'>{delivery.destinatario.nome ?? EMPTY}</Field>
								<Field label='Destino'>
									{delivery.destinatario.cidade}/{delivery.destinatario.uf}
								</Field>
								<Field label='Origem'>
									{delivery.origem.cidade}/{delivery.origem.uf}
								</Field>
							</Section>

							<Section title='Carga'>
								<Field label='Peso'>
									{delivery.peso_kg === null ? EMPTY : formatWeight(delivery.peso_kg)}
								</Field>
								<Field label='Volumes'>
									{delivery.volumes === null ? EMPTY : formatNumber(delivery.volumes)}
								</Field>
								<Field label='Valor da mercadoria'>
									{delivery.valor_mercadoria === null ? EMPTY : formatCurrency(delivery.valor_mercadoria)}
								</Field>
								<Field label='Frete'>
									{delivery.valor_frete === null ? EMPTY : formatCurrency(delivery.valor_frete)}
								</Field>
							</Section>

							<Section title='Situação e datas'>
								<Field label='Status'>
									<StatusBadge status={delivery.status} />
								</Field>
								<Field label='Previsão'>
									{delivery.previsao_entrega ? formatDate(delivery.previsao_entrega) : EMPTY}
								</Field>
								<Field label='Entregue em'>
									{delivery.entregue_em ? formatDateTime(delivery.entregue_em) : EMPTY}
								</Field>
								<Field label='Criado em'>{formatDateTime(delivery.criado_em)}</Field>
								<Field label='Atualizado em'>{formatDateTime(delivery.atualizado_em)}</Field>
							</Section>

							<section className='space-y-3'>
								<h3 className='text-xs font-medium tracking-wide text-muted-foreground uppercase'>
									Ocorrências
								</h3>
								{detail.data?.historico_pendente && (
									<p className='flex items-center gap-2 rounded-md bg-muted px-3 py-2 text-xs'>
										<LoaderCircle className='size-4 animate-spin' />
										Histórico ainda sendo buscado na RotaCerta; a lista se completa sozinha.
									</p>
								)}
								{detail.data ? (
									<Timeline occurrences={detail.data.ocorrencias} />
								) : (
									<p className='flex items-center gap-2 text-muted-foreground'>
										<LoaderCircle className='size-4 animate-spin' />
										Carregando o histórico…
									</p>
								)}
							</section>
						</div>
					</>
				)}
			</SheetContent>
		</Sheet>
	)
}
