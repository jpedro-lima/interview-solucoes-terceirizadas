import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { formatNumber } from '@/lib/format'

type PaginationProps = {
	page: number
	totalPages: number
	// O que vem depois de "Página X de Y · ", ex.: "8.268 requisições".
	summary: string
	onPageChange: (page: number) => void
}

export function Pagination({ page, totalPages, summary, onPageChange }: PaginationProps) {
	const last = Math.max(totalPages, 1)
	const buttons = [
		{ label: 'Primeira página', icon: ChevronsLeft, target: 1, disabled: page <= 1 },
		{ label: 'Página anterior', icon: ChevronLeft, target: page - 1, disabled: page <= 1 },
		{ label: 'Próxima página', icon: ChevronRight, target: page + 1, disabled: page >= last },
		{ label: 'Última página', icon: ChevronsRight, target: last, disabled: page >= last },
	]

	return (
		<div className='flex w-full items-center justify-between gap-4 text-sm'>
			<span className='text-muted-foreground'>
				Página {formatNumber(page)} de {formatNumber(last)} · {summary}
			</span>
			<div className='flex items-center gap-1'>
				{buttons.map(({ label, icon: Icon, target, disabled }) => (
					<Button
						key={label}
						variant='outline'
						size='icon'
						aria-label={label}
						title={label}
						disabled={disabled}
						onClick={() => onPageChange(target)}
					>
						<Icon />
					</Button>
				))}
			</div>
		</div>
	)
}
