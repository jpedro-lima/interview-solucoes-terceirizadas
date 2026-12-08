import { RefreshCw } from 'lucide-react'
import { useRefreshSyncMutation, useSyncStateQuery } from '@/api/sync.hooks'
import { Button } from '@/components/ui/button'
import { formatNumber, formatRecentDateTime } from '@/lib/format'
import { cn } from '@/lib/utils'

export function SyncStatus() {
	const { data } = useSyncStateQuery()
	const refresh = useRefreshSyncMutation()

	const history = data?.historico

	return (
		<div className='flex items-center gap-4 text-sm'>
			{data?.estado === 'pausada' && (
				<span className='font-medium text-amber-600'>Reconectando à API externa</span>
			)}
			{data?.sincronizado_em && (
				<span className='text-muted-foreground'>
					Dados de {formatRecentDateTime(data.sincronizado_em)}
				</span>
			)}
			{history && history.pendentes > 0 && (
				<span className='text-muted-foreground'>
					Histórico {formatNumber(history.total - history.pendentes)}/{formatNumber(history.total)}
				</span>
			)}
			<Button
				variant='outline'
				disabled={data?.estado === 'travada'}
				aria-busy={refresh.isPending}
				onClick={() => {
					if (!refresh.isPending) refresh.mutate(data?.sincronizado_em ?? null)
				}}
			>
				<RefreshCw className={cn(refresh.isPending && 'animate-spin')} />
				Atualizar
			</Button>
		</div>
	)
}
