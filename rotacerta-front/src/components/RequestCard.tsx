import { CircleCheck, CircleX, TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import type { ExternalRequest } from '@/api/types'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent } from '@/components/ui/card'
import { formatDateTimeSeconds, formatNumber } from '@/lib/format'
import { TASK_LABELS } from '@/lib/labels'
import { cn } from '@/lib/utils'

// Verde para 2xx, âmbar para 4xx, vermelho para 5xx e para 0 (timeout ou erro de rede).
// O selo sempre traz ícone e texto: a cor não carrega o significado sozinha.
function statusTone(status: number) {
	if (status >= 200 && status < 300) {
		return { icon: CircleCheck, className: 'border-green-200 bg-green-50 text-green-800' }
	}
	if (status >= 400 && status < 500) {
		return { icon: TriangleAlert, className: 'border-amber-200 bg-amber-50 text-amber-800' }
	}
	return { icon: CircleX, className: 'border-red-200 bg-red-50 text-red-800' }
}

// A URL é gravada codificada (%3A no fuso das datas); decodificada fica legível.
function readableUrl(url: string) {
	try {
		return decodeURIComponent(url)
	} catch {
		return url
	}
}

function Field({ label, children }: { label: string; children: ReactNode }) {
	return (
		<>
			<dt className='text-muted-foreground'>{label}</dt>
			<dd className='min-w-0 font-mono wrap-break-word'>{children}</dd>
		</>
	)
}

// Uma linha por tentativa, com colunas alinhadas entre os cards (quando, status, chamada e
// duração); em telas estreitas, as colunas empilham.
export function RequestCard({ request }: { request: ExternalRequest }) {
	const tone = statusTone(request.status)
	const formato = request.formato
	const variables = Object.entries(formato?.variaveis ?? {})
	const hasDetails =
		request.erro !== null ||
		(formato?.faltando.length ?? 0) > 0 ||
		(formato?.novos.length ?? 0) > 0 ||
		variables.length > 0

	return (
		<Card size='sm'>
			<CardContent className='grid gap-x-4 gap-y-1.5 text-xs md:grid-cols-[9.5rem_10.5rem_minmax(0,1fr)_4.5rem] md:items-start'>
				<time dateTime={request.criado_em} className='text-muted-foreground tabular-nums md:pt-0.5'>
					{formatDateTimeSeconds(request.criado_em)}
				</time>
				<div>
					<Badge variant='outline' className={cn(tone.className)}>
						<tone.icon />
						{request.status === 0 ? 'Sem resposta' : request.status} · {request.sucesso ? 'Sucesso' : 'Falha'}
					</Badge>
				</div>
				<div className='min-w-0 space-y-1'>
					<p className='font-mono text-sm'>
						<span className='font-semibold'>{request.metodo}</span> {request.rota}
						<span className='ml-3 font-sans text-xs text-muted-foreground'>
							{TASK_LABELS[request.tarefa]} · {request.tentativa}ª tentativa · #{request.id}
						</span>
					</p>
					<p className='font-mono break-all text-muted-foreground'>{readableUrl(request.url)}</p>
					{hasDetails && (
						<dl className='grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 pt-1'>
							{request.erro && (
								<Field label='Erro'>
									<span className='text-destructive'>{request.erro}</span>
								</Field>
							)}
							{formato && formato.faltando.length > 0 && (
								<Field label='Faltando'>
									<span className='text-destructive'>{formato.faltando.join(', ')}</span>
								</Field>
							)}
							{formato && formato.novos.length > 0 && <Field label='Novos'>{formato.novos.join(', ')}</Field>}
							{variables.length > 0 && (
								<Field label='Editar no .env'>
									{variables.map(([name, value]) => (
										<div key={name}>
											{name}={value}
										</div>
									))}
								</Field>
							)}
						</dl>
					)}
				</div>
				<span className='text-muted-foreground tabular-nums md:pt-0.5 md:text-right'>
					{formatNumber(request.duracao_ms)} ms
				</span>
			</CardContent>
		</Card>
	)
}
