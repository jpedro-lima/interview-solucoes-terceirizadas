import { Badge } from '@/components/ui/badge'
import { statusLabel } from '@/lib/labels'
import { cn } from '@/lib/utils'

// Cores por grupo, sempre com o rótulo escrito: a cor não carrega o significado sozinha.
const TONES = {
	neutral: 'border-zinc-200 bg-zinc-100 text-zinc-700',
	moving: 'border-blue-200 bg-blue-50 text-blue-800',
	done: 'border-green-200 bg-green-50 text-green-800',
	warning: 'border-amber-200 bg-amber-50 text-amber-800',
	stopped: 'border-red-200 bg-red-50 text-red-800',
}

const STATUS_TONES: Record<string, keyof typeof TONES> = {
	aguardando_coleta: 'neutral',
	coletada: 'neutral',
	em_transferencia: 'moving',
	em_rota_entrega: 'moving',
	entregue: 'done',
	ocorrencia: 'warning',
	devolvida: 'stopped',
	cancelada: 'stopped',
}

export function StatusBadge({ status }: { status: string }) {
	return (
		<Badge variant='outline' className={cn(TONES[STATUS_TONES[status] ?? 'neutral'])}>
			{statusLabel(status)}
		</Badge>
	)
}
