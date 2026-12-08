import axios, { AxiosError } from 'axios'
import { toast } from 'sonner'

export const POLLING_MS = 30_000

const TIMEOUT_MS = 15_000

type ParamValue = string | number | boolean | null | undefined

export class ApiError extends Error {
	readonly status: number
	readonly erro: string
	readonly mensagem: string

	constructor(status: number, erro: string, mensagem: string) {
		super(mensagem)
		this.name = 'ApiError'
		this.status = status
		this.erro = erro
		this.mensagem = mensagem
	}
}

function serializeParams(params: Record<string, ParamValue>): string {
	const search = new URLSearchParams()
	for (const [key, value] of Object.entries(params)) {
		if (value !== null && value !== undefined && value !== '')
			search.set(key, String(value))
	}
	return search.toString()
}

function toApiError(error: unknown): unknown {
	if (axios.isCancel(error) || !axios.isAxiosError(error)) return error
	if (error.code === AxiosError.ETIMEDOUT) {
		return new ApiError(
			0,
			'tempo_esgotado',
			'A API do painel demorou demais para responder.',
		)
	}
	const response = error.response
	if (!response)
		return new ApiError(0, 'sem_conexao', 'Sem conexão com o painel.')
	const body: unknown = response.data
	if (
		body &&
		typeof body === 'object' &&
		'erro' in body &&
		'mensagem' in body
	) {
		return new ApiError(
			response.status,
			String(body.erro),
			String(body.mensagem),
		)
	}
	return new ApiError(
		response.status,
		'erro_http',
		`A API do painel respondeu ${response.status}.`,
	)
}

export const api = axios.create({
	baseURL: '/api',
	timeout: TIMEOUT_MS,
	headers: { Accept: 'application/json' },
	paramsSerializer: { serialize: serializeParams },

	transitional: { clarifyTimeoutError: true },
})

api.interceptors.response.use(undefined, (error: unknown) =>
	Promise.reject(toApiError(error)),
)

export function toastError(error: Error | null, fallback: string) {
	if (!error) return
	if (error instanceof ApiError) {
		toast.error(error.mensagem, { id: error.erro })
		return
	}
	console.error(error)
	toast.error(fallback, { id: fallback })
}
