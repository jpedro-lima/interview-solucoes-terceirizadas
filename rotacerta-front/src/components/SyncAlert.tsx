import { OctagonAlert } from 'lucide-react'
import { useSyncStateQuery } from '@/api/sync.hooks'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { formatRecentDateTime } from '@/lib/format'

export function SyncAlert() {
	const { data } = useSyncStateQuery()
	if (data?.estado !== 'travada') return null

	const since = data.erro?.desde

	return (
		<div className='border-t border-destructive/20 bg-destructive/10'>
			<div className='mx-auto max-w-7xl px-4'>
				<Alert variant='destructive' className='border-0 bg-transparent px-0'>
					<OctagonAlert />
					<AlertTitle>
						Sincronização travada{since && ` desde ${formatRecentDateTime(since)}`}
					</AlertTitle>
					<AlertDescription className='[&_p:not(:last-child)]:mb-1'>
						<p>{data.erro?.mensagem}</p>
						<p>
							Corrija o .env e suba a API de novo (docker compose up -d api). Até lá, a tela mostra
							os últimos dados gravados.
						</p>
					</AlertDescription>
				</Alert>
			</div>
		</div>
	)
}
