import { tz } from '@date-fns/tz'
import {
	format,
	formatDistanceToNowStrict,
	parseISO,
	type FormatDistanceToken,
	type Locale,
} from 'date-fns'
import { ptBR } from 'date-fns/locale/pt-BR'

const brasilia = tz('America/Sao_Paulo')

export function formatDateTime(iso: string): string {
	return format(iso, 'dd/MM/yyyy HH:mm', { in: brasilia })
}

export function formatDateTimeSeconds(iso: string): string {
	return format(iso, 'dd/MM/yyyy HH:mm:ss', { in: brasilia })
}

export function formatRecentDateTime(iso: string): string {
	const day = (value: string | number) =>
		format(value, 'yyyy-MM-dd', { in: brasilia })
	return format(iso, day(iso) === day(Date.now()) ? 'HH:mm' : 'dd/MM HH:mm', {
		in: brasilia,
	})
}

const SHORT_UNITS: Partial<Record<FormatDistanceToken, string>> = {
	xMinutes: 'min',
	xHours: 'h',
}

const ptBRShort: Locale = {
	...ptBR,
	formatDistance: (token, count, options) => {
		const unit = SHORT_UNITS[token]
		if (!unit) return ptBR.formatDistance(token, count, options)
		const text = `${count} ${unit}`
		if (!options?.addSuffix) return text
		return options.comparison && options.comparison > 0
			? `em ${text}`
			: `há ${text}`
	},
}

export function formatTimeAgo(iso: string): string {
	if (Date.now() - new Date(iso).getTime() < 60_000) return 'agora'
	return formatDistanceToNowStrict(iso, { addSuffix: true, locale: ptBRShort })
}

export function formatDate(isoDate: string): string {
	return format(parseISO(isoDate), 'dd/MM/yyyy')
}

const numberFormat = new Intl.NumberFormat('pt-BR')

export function formatNumber(value: number): string {
	return numberFormat.format(value)
}

const currencyFormat = new Intl.NumberFormat('pt-BR', {
	style: 'currency',
	currency: 'BRL',
})

export function formatCurrency(value: number): string {
	return currencyFormat.format(value)
}

const weightFormat = new Intl.NumberFormat('pt-BR', {
	minimumFractionDigits: 2,
	maximumFractionDigits: 2,
})

export function formatWeight(kg: number): string {
	return `${weightFormat.format(kg)} kg`
}

const percentFormat = new Intl.NumberFormat('pt-BR', {
	style: 'percent',
	maximumFractionDigits: 1,
})

export function formatPercent(fraction: number): string {
	return percentFormat.format(fraction)
}
